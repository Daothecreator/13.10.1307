#!/usr/bin/env python3
"""
IEC 62541-6 OPC UA Binary Protocol (4840/TCP) Parser, Live Extractor & PCAP Reassembler.

Primary Specification References:
  - OPC Foundation / IEC 62541-6 (OPC UA Part 6: Mappings - UA Binary & UA TCP)
  - IANA Service Name and Transport Protocol Port Number Registry (opcua-tcp, 4840/TCP):
    https://www.iana.org/assignments/service-names-port-numbers/service-names-port-numbers.xhtml
  - PostgreSQL / SQLite3 WAL & WORM Append-Only Ledger Semantics:
    https://www.postgresql.org/docs/

Capabilities:
  1. Full IEC 62541-6 UA-TCP framing parser & encoder (HEL, ACK, ERR, RHE, OPN, CLO, MSG)
     with multi-chunk ('C' -> 'F') reassembly.
  2. Complete UA Binary built-in type decoder/encoder (Boolean..Double, String, DateTime
     FILETIME 100ns UTC, Guid, ByteString, XmlElement, NodeId, ExpandedNodeId, StatusCode,
     QualifiedName, LocalizedText, ExtensionObject, DataValue, Variant scalars & arrays).
  3. Service payload decoders for OpenSecureChannel, GetEndpoints, CreateSession,
     ActivateSession, CloseSession, Browse, Read, and Publish (DataChangeNotification).
  4. Pure-Python libpcap parser & directional TCP 4840 stream reassembler (Ethernet,
     Linux SLL, Raw IPv4, BSD Loopback).
  5. Live OPC UA 4840/TCP binary client extractor (HEL/ACK -> OPN -> GetEndpoints ->
     CreateSession -> ActivateSession -> Read -> CloseSession -> CLO).
  6. SQLite3 WAL persistence with foreign keys, check constraints, indexes, and a
     WORM SHA-256 hash-chained causal_ledger protected by BEFORE UPDATE/DELETE triggers.
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
import datetime
import hashlib
import json
import pathlib
import socket
import sqlite3
import struct
import sys
import threading
import uuid
from typing import Any, Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Constants (IEC 62541-6 & IEC 62541-4)
# ---------------------------------------------------------------------------

OPCUA_DEFAULT_PORT = 4840
SECURITY_POLICY_NONE = "http://opcfoundation.org/UA/SecurityPolicy#None"
FILETIME_EPOCH_DIFF_100NS = 116444736000000000  # 1601-01-01 to 1970-01-01 in 100ns ticks

BUILTIN_TYPE_NAMES: Dict[int, str] = {
    0: "Null",
    1: "Boolean",
    2: "SByte",
    3: "Byte",
    4: "Int16",
    5: "UInt16",
    6: "Int32",
    7: "UInt32",
    8: "Int64",
    9: "UInt64",
    10: "Float",
    11: "Double",
    12: "String",
    13: "DateTime",
    14: "Guid",
    15: "ByteString",
    16: "XmlElement",
    17: "NodeId",
    18: "ExpandedNodeId",
    19: "StatusCode",
    20: "QualifiedName",
    21: "LocalizedText",
    22: "ExtensionObject",
    23: "DataValue",
    24: "Variant",
    25: "DiagnosticInfo",
}

SERVICE_NODE_IDS: Dict[str, str] = {
    "ns=0;i=397": "ServiceFault",
    "ns=0;i=428": "GetEndpointsRequest",
    "ns=0;i=431": "GetEndpointsResponse",
    "ns=0;i=446": "OpenSecureChannelRequest",
    "ns=0;i=449": "OpenSecureChannelResponse",
    "ns=0;i=452": "CloseSecureChannelRequest",
    "ns=0;i=455": "CloseSecureChannelResponse",
    "ns=0;i=461": "CreateSessionRequest",
    "ns=0;i=464": "CreateSessionResponse",
    "ns=0;i=467": "ActivateSessionRequest",
    "ns=0;i=470": "ActivateSessionResponse",
    "ns=0;i=473": "CloseSessionRequest",
    "ns=0;i=476": "CloseSessionResponse",
    "ns=0;i=527": "BrowseRequest",
    "ns=0;i=530": "BrowseResponse",
    "ns=0;i=631": "ReadRequest",
    "ns=0;i=634": "ReadResponse",
    "ns=0;i=673": "WriteRequest",
    "ns=0;i=676": "WriteResponse",
    "ns=0;i=751": "CreateMonitoredItemsRequest",
    "ns=0;i=754": "CreateMonitoredItemsResponse",
    "ns=0;i=787": "CreateSubscriptionRequest",
    "ns=0;i=790": "CreateSubscriptionResponse",
    "ns=0;i=811": "DataChangeNotification",
    "ns=0;i=826": "PublishRequest",
    "ns=0;i=829": "PublishResponse",
}

STATUS_CODE_NAMES: Dict[int, str] = {
    0x00000000: "Good",
    0x40000000: "Uncertain",
    0x80000000: "Bad",
    0x80010000: "BadUnexpectedError",
    0x80020000: "BadInternalError",
    0x800A0000: "BadTimeout",
    0x800B0000: "BadServiceUnsupported",
    0x80120000: "BadSecurityChecksFailed",
    0x801F0000: "BadUserAccessDenied",
    0x80250000: "BadSessionIdInvalid",
    0x80270000: "BadSessionNotActivated",
    0x80340000: "BadNodeIdUnknown",
    0x80350000: "BadAttributeIdInvalid",
    0x803A0000: "BadNotReadable",
    0x80540000: "BadSecurityPolicyRejected",
    0x80810000: "BadTcpMessageTooLarge",
    0x80820000: "BadTcpNotEnoughResources",
    0x80830000: "BadTcpInternalError",
    0x80840000: "BadTcpEndpointUrlInvalid",
}

SECURITY_MODE_NAMES: Dict[int, str] = {
    0: "Invalid",
    1: "None",
    2: "Sign",
    3: "SignAndEncrypt",
}


class OpcUaParseError(ValueError):
    """Raised when an IEC 62541-6 binary structure or frame is malformed or truncated."""


# ---------------------------------------------------------------------------
# Time & Hash Utilities
# ---------------------------------------------------------------------------

def utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def filetime_to_iso(ticks_100ns: int) -> Optional[str]:
    """Convert OPC UA DateTime (100-ns ticks since 1601-01-01 UTC) to ISO-8601."""
    if ticks_100ns <= 0:
        return None
    if ticks_100ns >= 0x7FFFFFFFFFFFFFFF:
        return "9999-12-31T23:59:59.999999+00:00"
    unix_100ns = ticks_100ns - FILETIME_EPOCH_DIFF_100NS
    seconds, rem_100ns = divmod(unix_100ns, 10_000_000)
    microseconds = rem_100ns // 10
    dt = datetime.datetime.fromtimestamp(seconds, tz=datetime.timezone.utc).replace(
        microsecond=microseconds
    )
    return dt.isoformat()


def iso_to_filetime(dt: Optional[datetime.datetime] = None) -> int:
    """Convert UTC datetime to OPC UA FILETIME 100-ns ticks since 1601-01-01."""
    if dt is None:
        dt = datetime.datetime.now(datetime.timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    epoch = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
    delta = dt - epoch
    total_us = (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
    return FILETIME_EPOCH_DIFF_100NS + total_us * 10


def status_code_name(code: int) -> str:
    if code in STATUS_CODE_NAMES:
        return STATUS_CODE_NAMES[code]
    severity = code & 0xC0000000
    if severity == 0x00000000:
        return f"Good(0x{code:08X})"
    if severity == 0x40000000:
        return f"Uncertain(0x{code:08X})"
    return f"Bad(0x{code:08X})"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# IEC 62541-6 Binary Reader & Writer
# ---------------------------------------------------------------------------

class BinaryReader:
    """Bounds-checked little-endian IEC 62541-6 binary decoder."""

    def __init__(self, data: bytes, offset: int = 0) -> None:
        self._data = memoryview(data)
        self._pos = offset
        self._len = len(data)

    @property
    def pos(self) -> int:
        return self._pos

    @property
    def remaining(self) -> int:
        return self._len - self._pos

    def read_bytes(self, n: int) -> bytes:
        if n < 0 or self._pos + n > self._len:
            raise OpcUaParseError(
                f"Buffer underflow at offset {self._pos}: requested {n} bytes, remaining {self.remaining}"
            )
        out = self._data[self._pos : self._pos + n].tobytes()
        self._pos += n
        return out

    def unpack(self, fmt: str) -> Tuple[Any, ...]:
        size = struct.calcsize(fmt)
        return struct.unpack(fmt, self.read_bytes(size))

    def read_bool(self) -> bool:
        return self.unpack("<B")[0] != 0

    def read_sbyte(self) -> int:
        return self.unpack("<b")[0]

    def read_byte(self) -> int:
        return self.unpack("<B")[0]

    def read_int16(self) -> int:
        return self.unpack("<h")[0]

    def read_uint16(self) -> int:
        return self.unpack("<H")[0]

    def read_int32(self) -> int:
        return self.unpack("<i")[0]

    def read_uint32(self) -> int:
        return self.unpack("<I")[0]

    def read_int64(self) -> int:
        return self.unpack("<q")[0]

    def read_uint64(self) -> int:
        return self.unpack("<Q")[0]

    def read_float(self) -> float:
        return self.unpack("<f")[0]

    def read_double(self) -> float:
        return self.unpack("<d")[0]

    def read_bytestring(self) -> Optional[bytes]:
        length = self.read_int32()
        if length < 0:
            return None
        return self.read_bytes(length)

    def read_string(self) -> Optional[str]:
        raw = self.read_bytestring()
        if raw is None:
            return None
        return raw.decode("utf-8", errors="replace")

    def read_datetime(self) -> Optional[str]:
        return filetime_to_iso(self.read_int64())

    def read_guid(self) -> str:
        raw = self.read_bytes(16)
        return str(uuid.UUID(bytes_le=raw))

    def read_node_id(self) -> str:
        mask = self.read_byte()
        encoding = mask & 0x3F
        if encoding == 0x00:
            ident = self.read_byte()
            node_str = f"ns=0;i={ident}"
        elif encoding == 0x01:
            ns = self.read_byte()
            ident = self.read_uint16()
            node_str = f"ns={ns};i={ident}"
        elif encoding == 0x02:
            ns = self.read_uint16()
            ident = self.read_uint32()
            node_str = f"ns={ns};i={ident}"
        elif encoding == 0x03:
            ns = self.read_uint16()
            ident_s = self.read_string() or ""
            node_str = f"ns={ns};s={ident_s}"
        elif encoding == 0x04:
            ns = self.read_uint16()
            ident_g = self.read_guid()
            node_str = f"ns={ns};g={ident_g}"
        elif encoding == 0x05:
            ns = self.read_uint16()
            ident_b = self.read_bytestring() or b""
            node_str = f"ns={ns};b={base64.b64encode(ident_b).decode('ascii')}"
        else:
            raise OpcUaParseError(f"Unsupported NodeId encoding mask: 0x{mask:02X}")

        if mask & 0x80:
            _ns_uri = self.read_string()
        if mask & 0x40:
            _srv_idx = self.read_uint32()
        return node_str

    def read_qualified_name(self) -> Dict[str, Any]:
        ns = self.read_uint16()
        name = self.read_string()
        return {"namespace_index": ns, "name": name}

    def read_localized_text(self) -> Dict[str, Optional[str]]:
        mask = self.read_byte()
        locale = self.read_string() if (mask & 0x01) else None
        text = self.read_string() if (mask & 0x02) else None
        return {"locale": locale, "text": text}

    def read_extension_object(self) -> Dict[str, Any]:
        type_id = self.read_node_id()
        encoding = self.read_byte()
        if encoding == 0x00:
            body: Any = None
            body_bytes = b""
        elif encoding == 0x01:
            body_bytes = self.read_bytestring() or b""
            body = base64.b64encode(body_bytes).decode("ascii")
        elif encoding == 0x02:
            xml_text = self.read_string()
            body_bytes = (xml_text or "").encode("utf-8")
            body = xml_text
        else:
            raise OpcUaParseError(f"Unsupported ExtensionObject encoding: 0x{encoding:02X}")

        result: Dict[str, Any] = {
            "type_id": type_id,
            "type_name": SERVICE_NODE_IDS.get(type_id, type_id),
            "encoding": encoding,
        }
        if type_id == "ns=0;i=811" and encoding == 0x01 and body_bytes:
            result["decoded"] = decode_data_change_notification(BinaryReader(body_bytes))
        else:
            result["body"] = body
        return result

    def read_diagnostic_info(self) -> Dict[str, Any]:
        mask = self.read_byte()
        info: Dict[str, Any] = {}
        if mask & 0x01:
            info["symbolic_id"] = self.read_int32()
        if mask & 0x02:
            info["namespace_uri"] = self.read_int32()
        if mask & 0x04:
            info["localized_text"] = self.read_int32()
        if mask & 0x08:
            info["locale"] = self.read_int32()
        if mask & 0x10:
            info["additional_info"] = self.read_string()
        if mask & 0x20:
            info["inner_status_code"] = f"0x{self.read_uint32():08X}"
        if mask & 0x40:
            info["inner_diagnostic_info"] = self.read_diagnostic_info()
        return info

    def _read_builtin_scalar(self, type_id: int) -> Any:
        if type_id == 0:
            return None
        if type_id == 1:
            return self.read_bool()
        if type_id == 2:
            return self.read_sbyte()
        if type_id == 3:
            return self.read_byte()
        if type_id == 4:
            return self.read_int16()
        if type_id == 5:
            return self.read_uint16()
        if type_id == 6:
            return self.read_int32()
        if type_id == 7:
            return self.read_uint32()
        if type_id == 8:
            return self.read_int64()
        if type_id == 9:
            return self.read_uint64()
        if type_id == 10:
            return self.read_float()
        if type_id == 11:
            return self.read_double()
        if type_id == 12:
            return self.read_string()
        if type_id == 13:
            return self.read_datetime()
        if type_id == 14:
            return self.read_guid()
        if type_id == 15:
            raw = self.read_bytestring()
            return base64.b64encode(raw).decode("ascii") if raw is not None else None
        if type_id == 16:
            return self.read_string()
        if type_id in (17, 18):
            return self.read_node_id()
        if type_id == 19:
            code = self.read_uint32()
            return {"code": f"0x{code:08X}", "name": status_code_name(code)}
        if type_id == 20:
            return self.read_qualified_name()
        if type_id == 21:
            return self.read_localized_text()
        if type_id == 22:
            return self.read_extension_object()
        if type_id == 23:
            return self.read_data_value()
        if type_id == 24:
            return self.read_variant()
        if type_id == 25:
            return self.read_diagnostic_info()
        raise OpcUaParseError(f"Unsupported Variant built-in type id: {type_id}")

    def read_variant(self) -> Dict[str, Any]:
        mask = self.read_byte()
        type_id = mask & 0x3F
        is_array = bool(mask & 0x80)
        has_dims = bool(mask & 0x40)
        type_name = BUILTIN_TYPE_NAMES.get(type_id, f"Type_{type_id}")

        if is_array:
            length = self.read_int32()
            if length < 0:
                value: Any = None
            else:
                value = [self._read_builtin_scalar(type_id) for _ in range(length)]
            dims = None
            if has_dims:
                dim_len = self.read_int32()
                dims = [self.read_int32() for _ in range(max(0, dim_len))]
            return {
                "type_id": type_id,
                "type_name": f"{type_name}[]",
                "value": value,
                "dimensions": dims,
            }
        return {
            "type_id": type_id,
            "type_name": type_name,
            "value": self._read_builtin_scalar(type_id),
        }

    def read_data_value(self) -> Dict[str, Any]:
        mask = self.read_byte()
        variant = self.read_variant() if (mask & 0x01) else None
        status_int = self.read_uint32() if (mask & 0x02) else 0x00000000
        source_ts = self.read_datetime() if (mask & 0x04) else None
        server_ts = self.read_datetime() if (mask & 0x08) else None
        source_ps = self.read_uint16() if (mask & 0x10) else None
        server_ps = self.read_uint16() if (mask & 0x20) else None
        return {
            "variant": variant,
            "status_code": status_int,
            "status_hex": f"0x{status_int:08X}",
            "status_name": status_code_name(status_int),
            "source_timestamp_utc": source_ts,
            "server_timestamp_utc": server_ts,
            "source_picoseconds": source_ps,
            "server_picoseconds": server_ps,
        }


class BinaryWriter:
    """Little-endian IEC 62541-6 binary encoder."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def to_bytes(self) -> bytes:
        return bytes(self._buf)

    def write_raw(self, data: bytes) -> None:
        self._buf.extend(data)

    def write_bool(self, val: bool) -> None:
        self._buf.extend(struct.pack("<B", 1 if val else 0))

    def write_byte(self, val: int) -> None:
        self._buf.extend(struct.pack("<B", val))

    def write_int16(self, val: int) -> None:
        self._buf.extend(struct.pack("<h", val))

    def write_uint16(self, val: int) -> None:
        self._buf.extend(struct.pack("<H", val))

    def write_int32(self, val: int) -> None:
        self._buf.extend(struct.pack("<i", val))

    def write_uint32(self, val: int) -> None:
        self._buf.extend(struct.pack("<I", val))

    def write_int64(self, val: int) -> None:
        self._buf.extend(struct.pack("<q", val))

    def write_uint64(self, val: int) -> None:
        self._buf.extend(struct.pack("<Q", val))

    def write_float(self, val: float) -> None:
        self._buf.extend(struct.pack("<f", val))

    def write_double(self, val: float) -> None:
        self._buf.extend(struct.pack("<d", val))

    def write_bytestring(self, val: Optional[bytes]) -> None:
        if val is None:
            self.write_int32(-1)
        else:
            self.write_int32(len(val))
            self._buf.extend(val)

    def write_string(self, val: Optional[str]) -> None:
        if val is None:
            self.write_int32(-1)
        else:
            self.write_bytestring(val.encode("utf-8"))

    def write_datetime(self, dt: Optional[datetime.datetime] = None) -> None:
        self.write_int64(iso_to_filetime(dt))

    def write_node_id(self, node_id: str) -> None:
        ns = 0
        id_type = "i"
        id_val = "0"
        for part in node_id.split(";"):
            if part.startswith("ns="):
                ns = int(part[3:])
            elif part.startswith(("i=", "s=", "g=", "b=")):
                id_type = part[0]
                id_val = part[2:]
        if id_type == "i":
            num = int(id_val)
            if ns == 0 and 0 <= num <= 255:
                self.write_byte(0x00)
                self.write_byte(num)
            elif 0 <= ns <= 255 and 0 <= num <= 65535:
                self.write_byte(0x01)
                self.write_byte(ns)
                self.write_uint16(num)
            else:
                self.write_byte(0x02)
                self.write_uint16(ns)
                self.write_uint32(num)
        elif id_type == "s":
            self.write_byte(0x03)
            self.write_uint16(ns)
            self.write_string(id_val)
        elif id_type == "g":
            self.write_byte(0x04)
            self.write_uint16(ns)
            self.write_raw(uuid.UUID(id_val).bytes_le)
        elif id_type == "b":
            self.write_byte(0x05)
            self.write_uint16(ns)
            self.write_bytestring(base64.b64decode(id_val))
        else:
            raise OpcUaParseError(f"Invalid NodeId syntax: {node_id}")

    def write_qualified_name(self, ns: int, name: Optional[str]) -> None:
        self.write_uint16(ns)
        self.write_string(name)

    def write_localized_text(self, locale: Optional[str], text: Optional[str]) -> None:
        mask = (0x01 if locale is not None else 0) | (0x02 if text is not None else 0)
        self.write_byte(mask)
        if locale is not None:
            self.write_string(locale)
        if text is not None:
            self.write_string(text)

    def write_variant(self, type_id: int, value: Any, is_array: bool = False) -> None:
        mask = (type_id & 0x3F) | (0x80 if is_array else 0x00)
        self.write_byte(mask)
        if is_array:
            self.write_int32(len(value))
            for item in value:
                self._write_scalar(type_id, item)
        else:
            self._write_scalar(type_id, value)

    def _write_scalar(self, type_id: int, val: Any) -> None:
        if type_id == 1:
            self.write_bool(bool(val))
        elif type_id == 6:
            self.write_int32(int(val))
        elif type_id == 7:
            self.write_uint32(int(val))
        elif type_id == 10:
            self.write_float(float(val))
        elif type_id == 11:
            self.write_double(float(val))
        elif type_id == 12:
            self.write_string(str(val))
        elif type_id == 13:
            self.write_datetime(val if isinstance(val, datetime.datetime) else None)
        else:
            raise OpcUaParseError(f"Encoder scalar type not configured: {type_id}")

    def write_data_value(
        self,
        type_id: int,
        value: Any,
        *,
        is_array: bool = False,
        status_code: int = 0,
        source_ts: Optional[datetime.datetime] = None,
        server_ts: Optional[datetime.datetime] = None,
    ) -> None:
        mask = 0x01
        if status_code != 0:
            mask |= 0x02
        if source_ts is not None:
            mask |= 0x04
        if server_ts is not None:
            mask |= 0x08
        self.write_byte(mask)
        self.write_variant(type_id, value, is_array=is_array)
        if status_code != 0:
            self.write_uint32(status_code)
        if source_ts is not None:
            self.write_datetime(source_ts)
        if server_ts is not None:
            self.write_datetime(server_ts)


# ---------------------------------------------------------------------------
# Service Payload Decoders (IEC 62541-4 / Part 6)
# ---------------------------------------------------------------------------

def decode_request_header(r: BinaryReader) -> Dict[str, Any]:
    auth_token = r.read_node_id()
    timestamp = r.read_datetime()
    request_handle = r.read_uint32()
    return_diagnostics = r.read_uint32()
    audit_entry_id = r.read_string()
    timeout_hint = r.read_uint32()
    additional_header = r.read_extension_object()
    return {
        "authentication_token": auth_token,
        "timestamp_utc": timestamp,
        "request_handle": request_handle,
        "return_diagnostics": return_diagnostics,
        "audit_entry_id": audit_entry_id,
        "timeout_hint_ms": timeout_hint,
        "additional_header": additional_header,
    }


def decode_response_header(r: BinaryReader) -> Dict[str, Any]:
    timestamp = r.read_datetime()
    request_handle = r.read_uint32()
    service_result = r.read_uint32()
    service_diag = r.read_diagnostic_info()
    str_len = r.read_int32()
    string_table = [r.read_string() for _ in range(max(0, str_len))]
    additional_header = r.read_extension_object()
    return {
        "timestamp_utc": timestamp,
        "request_handle": request_handle,
        "service_result_hex": f"0x{service_result:08X}",
        "service_result_name": status_code_name(service_result),
        "service_diagnostics": service_diag,
        "string_table": string_table,
        "additional_header": additional_header,
    }


def decode_application_description(r: BinaryReader) -> Dict[str, Any]:
    app_uri = r.read_string()
    prod_uri = r.read_string()
    app_name = r.read_localized_text()
    app_type = r.read_int32()
    gw_uri = r.read_string()
    disc_prof_uri = r.read_string()
    disc_len = r.read_int32()
    disc_urls = [r.read_string() for _ in range(max(0, disc_len))]
    return {
        "application_uri": app_uri,
        "product_uri": prod_uri,
        "application_name": app_name,
        "application_type": app_type,
        "gateway_server_uri": gw_uri,
        "discovery_profile_uri": disc_prof_uri,
        "discovery_urls": disc_urls,
    }


def decode_endpoint_description(r: BinaryReader) -> Dict[str, Any]:
    endpoint_url = r.read_string()
    server = decode_application_description(r)
    server_cert = r.read_bytestring()
    sec_mode = r.read_int32()
    sec_policy_uri = r.read_string()
    tok_len = r.read_int32()
    user_tokens = []
    for _ in range(max(0, tok_len)):
        user_tokens.append({
            "policy_id": r.read_string(),
            "token_type": r.read_int32(),
            "issued_token_type": r.read_string(),
            "issuer_endpoint_url": r.read_string(),
            "security_policy_uri": r.read_string(),
        })
    transport_profile_uri = r.read_string()
    security_level = r.read_byte()
    return {
        "endpoint_url": endpoint_url,
        "server": server,
        "server_certificate_sha256": sha256_hex(server_cert) if server_cert else None,
        "security_mode": SECURITY_MODE_NAMES.get(sec_mode, str(sec_mode)),
        "security_policy_uri": sec_policy_uri,
        "user_identity_tokens": user_tokens,
        "transport_profile_uri": transport_profile_uri,
        "security_level": security_level,
    }


def decode_data_change_notification(r: BinaryReader) -> Dict[str, Any]:
    mi_len = r.read_int32()
    monitored_items = []
    for _ in range(max(0, mi_len)):
        client_handle = r.read_uint32()
        dv = r.read_data_value()
        monitored_items.append({
            "client_handle": client_handle,
            "data_value": dv,
        })
    diag_len = r.read_int32()
    diagnostics = [r.read_diagnostic_info() for _ in range(max(0, diag_len))]
    return {
        "monitored_items": monitored_items,
        "diagnostic_infos": diagnostics,
    }


def decode_service_body(data: bytes) -> Tuple[str, str, Dict[str, Any]]:
    """Decode an IEC 62541-6 service payload starting at its encoding NodeId."""
    r = BinaryReader(data)
    service_node_id = r.read_node_id()
    service_name = SERVICE_NODE_IDS.get(service_node_id, f"UnknownService({service_node_id})")
    payload: Dict[str, Any] = {}

    if service_node_id == "ns=0;i=446":  # OpenSecureChannelRequest
        payload["request_header"] = decode_request_header(r)
        payload["client_protocol_version"] = r.read_uint32()
        payload["request_type"] = r.read_int32()
        payload["security_mode"] = SECURITY_MODE_NAMES.get(r.read_int32(), "Unknown")
        nonce = r.read_bytestring()
        payload["client_nonce_len"] = len(nonce) if nonce is not None else 0
        payload["requested_lifetime_ms"] = r.read_uint32()

    elif service_node_id == "ns=0;i=449":  # OpenSecureChannelResponse
        payload["response_header"] = decode_response_header(r)
        payload["server_protocol_version"] = r.read_uint32()
        payload["security_token"] = {
            "channel_id": r.read_uint32(),
            "token_id": r.read_uint32(),
            "created_at_utc": r.read_datetime(),
            "revised_lifetime_ms": r.read_uint32(),
        }
        nonce = r.read_bytestring()
        payload["server_nonce_len"] = len(nonce) if nonce is not None else 0

    elif service_node_id == "ns=0;i=428":  # GetEndpointsRequest
        payload["request_header"] = decode_request_header(r)
        payload["endpoint_url"] = r.read_string()
        loc_len = r.read_int32()
        payload["locale_ids"] = [r.read_string() for _ in range(max(0, loc_len))]
        prof_len = r.read_int32()
        payload["profile_uris"] = [r.read_string() for _ in range(max(0, prof_len))]

    elif service_node_id == "ns=0;i=431":  # GetEndpointsResponse
        payload["response_header"] = decode_response_header(r)
        ep_len = r.read_int32()
        payload["endpoints"] = [decode_endpoint_description(r) for _ in range(max(0, ep_len))]

    elif service_node_id == "ns=0;i=461":  # CreateSessionRequest
        payload["request_header"] = decode_request_header(r)
        payload["client_description"] = decode_application_description(r)
        payload["server_uri"] = r.read_string()
        payload["endpoint_url"] = r.read_string()
        payload["session_name"] = r.read_string()
        nonce = r.read_bytestring()
        payload["client_nonce_len"] = len(nonce) if nonce is not None else 0
        cert = r.read_bytestring()
        payload["client_certificate_len"] = len(cert) if cert is not None else 0
        payload["requested_session_timeout_ms"] = r.read_double()
        payload["max_response_message_size"] = r.read_uint32()

    elif service_node_id == "ns=0;i=464":  # CreateSessionResponse
        payload["response_header"] = decode_response_header(r)
        payload["session_id"] = r.read_node_id()
        payload["authentication_token"] = r.read_node_id()
        payload["revised_session_timeout_ms"] = r.read_double()
        nonce = r.read_bytestring()
        payload["server_nonce_len"] = len(nonce) if nonce is not None else 0
        cert = r.read_bytestring()
        payload["server_certificate_sha256"] = sha256_hex(cert) if cert else None
        ep_len = r.read_int32()
        payload["server_endpoints"] = [decode_endpoint_description(r) for _ in range(max(0, ep_len))]

    elif service_node_id == "ns=0;i=467":  # ActivateSessionRequest
        payload["request_header"] = decode_request_header(r)
        payload["client_signature"] = {
            "algorithm": r.read_string(),
            "signature_len": len(r.read_bytestring() or b""),
        }
        sw_len = r.read_int32()
        for _ in range(max(0, sw_len)):
            r.read_bytestring()
        loc_len = r.read_int32()
        payload["locale_ids"] = [r.read_string() for _ in range(max(0, loc_len))]
        payload["user_identity_token"] = r.read_extension_object()

    elif service_node_id == "ns=0;i=470":  # ActivateSessionResponse
        payload["response_header"] = decode_response_header(r)
        nonce = r.read_bytestring()
        payload["server_nonce_len"] = len(nonce) if nonce is not None else 0

    elif service_node_id == "ns=0;i=473":  # CloseSessionRequest
        payload["request_header"] = decode_request_header(r)
        payload["delete_subscriptions"] = r.read_bool()

    elif service_node_id == "ns=0;i=476":  # CloseSessionResponse
        payload["response_header"] = decode_response_header(r)

    elif service_node_id == "ns=0;i=631":  # ReadRequest
        payload["request_header"] = decode_request_header(r)
        payload["max_age_ms"] = r.read_double()
        payload["timestamps_to_return"] = r.read_int32()
        count = r.read_int32()
        nodes = []
        for _ in range(max(0, count)):
            nodes.append({
                "node_id": r.read_node_id(),
                "attribute_id": r.read_uint32(),
                "index_range": r.read_string(),
                "data_encoding": r.read_qualified_name(),
            })
        payload["nodes_to_read"] = nodes

    elif service_node_id == "ns=0;i=634":  # ReadResponse
        payload["response_header"] = decode_response_header(r)
        count = r.read_int32()
        payload["results"] = [r.read_data_value() for _ in range(max(0, count))]
        diag_len = r.read_int32()
        payload["diagnostic_infos"] = [r.read_diagnostic_info() for _ in range(max(0, diag_len))]

    elif service_node_id == "ns=0;i=829":  # PublishResponse
        payload["response_header"] = decode_response_header(r)
        payload["subscription_id"] = r.read_uint32()
        avail_len = r.read_int32()
        payload["available_sequence_numbers"] = [r.read_uint32() for _ in range(max(0, avail_len))]
        payload["more_notifications"] = r.read_bool()
        notif_seq = r.read_uint32()
        publish_time = r.read_datetime()
        nd_len = r.read_int32()
        notif_data = [r.read_extension_object() for _ in range(max(0, nd_len))]
        payload["notification_message"] = {
            "sequence_number": notif_seq,
            "publish_time_utc": publish_time,
            "notification_data": notif_data,
        }

    elif service_node_id == "ns=0;i=452":  # CloseSecureChannelRequest
        payload["request_header"] = decode_request_header(r)

    else:
        payload["raw_remaining_hex"] = r.read_bytes(r.remaining).hex()

    return service_node_id, service_name, payload


# ---------------------------------------------------------------------------
# UA-TCP Frame Parser & Chunk Reassembler
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class ParsedOpcUaFrame:
    msg_type: str
    chunk_type: str
    msg_size: int
    secure_channel_id: Optional[int]
    token_id: Optional[int]
    sequence_number: Optional[int]
    request_id: Optional[int]
    service_node_id: Optional[str]
    service_name: Optional[str]
    payload: Dict[str, Any]
    frame_sha256: str


def parse_opcua_message_bytes(
    raw_frame: bytes,
    chunk_accumulator: Optional[Dict[Tuple[int, int], bytearray]] = None,
) -> Tuple[Optional[ParsedOpcUaFrame], int]:
    """
    Parse one complete IEC 62541-6 UA-TCP frame from raw_frame.
    Returns (ParsedOpcUaFrame or None if intermediate chunk buffered, consumed_bytes).
    """
    if len(raw_frame) < 8:
        raise OpcUaParseError(f"Frame shorter than 8-byte UA-TCP header ({len(raw_frame)} bytes)")

    msg_type_b, chunk_type_b, msg_size = struct.unpack("<3scI", raw_frame[:8])
    msg_type = msg_type_b.decode("ascii", errors="replace")
    chunk_type = chunk_type_b.decode("ascii", errors="replace")

    if msg_type not in ("HEL", "ACK", "ERR", "RHE", "OPN", "CLO", "MSG"):
        raise OpcUaParseError(f"Invalid OPC UA message type: {msg_type!r}")
    if chunk_type not in ("F", "C", "A"):
        raise OpcUaParseError(f"Invalid OPC UA chunk type: {chunk_type!r}")
    if msg_size < 8 or msg_size > len(raw_frame):
        raise OpcUaParseError(
            f"Truncated OPC UA frame: header declares {msg_size} bytes, available {len(raw_frame)}"
        )

    frame_bytes = raw_frame[:msg_size]
    digest = sha256_hex(frame_bytes)
    r = BinaryReader(frame_bytes, offset=8)

    if msg_type == "HEL":
        payload = {
            "protocol_version": r.read_uint32(),
            "receive_buffer_size": r.read_uint32(),
            "send_buffer_size": r.read_uint32(),
            "max_message_size": r.read_uint32(),
            "max_chunk_count": r.read_uint32(),
            "endpoint_url": r.read_string(),
        }
        return (
            ParsedOpcUaFrame(
                msg_type, chunk_type, msg_size, None, None, None, None, None, "Hello", payload, digest
            ),
            msg_size,
        )

    if msg_type == "ACK":
        payload = {
            "protocol_version": r.read_uint32(),
            "receive_buffer_size": r.read_uint32(),
            "send_buffer_size": r.read_uint32(),
            "max_message_size": r.read_uint32(),
            "max_chunk_count": r.read_uint32(),
        }
        return (
            ParsedOpcUaFrame(
                msg_type, chunk_type, msg_size, None, None, None, None, None, "Acknowledge", payload, digest
            ),
            msg_size,
        )

    if msg_type == "ERR":
        err_code = r.read_uint32()
        payload = {
            "error_code_hex": f"0x{err_code:08X}",
            "error_name": status_code_name(err_code),
            "reason": r.read_string(),
        }
        return (
            ParsedOpcUaFrame(
                msg_type, chunk_type, msg_size, None, None, None, None, None, "Error", payload, digest
            ),
            msg_size,
        )

    if msg_type == "RHE":
        payload = {
            "server_uri": r.read_string(),
            "endpoint_url": r.read_string(),
        }
        return (
            ParsedOpcUaFrame(
                msg_type, chunk_type, msg_size, None, None, None, None, None, "ReverseHello", payload, digest
            ),
            msg_size,
        )

    secure_channel_id = r.read_uint32()
    token_id: Optional[int] = None
    security_header: Dict[str, Any] = {}

    if msg_type == "OPN":
        policy_uri = r.read_string()
        sender_cert = r.read_bytestring()
        recv_thumb = r.read_bytestring()
        security_header = {
            "security_policy_uri": policy_uri,
            "sender_certificate_sha256": sha256_hex(sender_cert) if sender_cert else None,
            "receiver_thumbprint_hex": recv_thumb.hex() if recv_thumb else None,
        }
    else:
        token_id = r.read_uint32()

    seq_num = r.read_uint32()
    req_id = r.read_uint32()
    body_chunk = r.read_bytes(r.remaining)

    acc_key = (secure_channel_id, req_id)
    if chunk_type == "C":
        if chunk_accumulator is not None:
            chunk_accumulator.setdefault(acc_key, bytearray()).extend(body_chunk)
        return None, msg_size

    if chunk_type == "A":
        if chunk_accumulator is not None:
            chunk_accumulator.pop(acc_key, None)
        ab_r = BinaryReader(body_chunk)
        ab_code = ab_r.read_uint32() if ab_r.remaining >= 4 else 0
        ab_reason = ab_r.read_string() if ab_r.remaining >= 4 else None
        return (
            ParsedOpcUaFrame(
                msg_type,
                chunk_type,
                msg_size,
                secure_channel_id,
                token_id,
                seq_num,
                req_id,
                None,
                "AbortChunk",
                {"error_hex": f"0x{ab_code:08X}", "reason": ab_reason},
                digest,
            ),
            msg_size,
        )

    if chunk_accumulator is not None and acc_key in chunk_accumulator:
        full_body = bytes(chunk_accumulator.pop(acc_key)) + body_chunk
    else:
        full_body = body_chunk

    if msg_type == "OPN" and security_header.get("security_policy_uri") not in (
        None,
        SECURITY_POLICY_NONE,
    ):
        # Encrypted/signed asymmetric payload cannot be decoded without private key
        return (
            ParsedOpcUaFrame(
                msg_type,
                chunk_type,
                msg_size,
                secure_channel_id,
                token_id,
                seq_num,
                req_id,
                None,
                "EncryptedOpenSecureChannel",
                {
                    "security_header": security_header,
                    "ciphertext_bytes": len(full_body),
                    "ciphertext_sha256": sha256_hex(full_body),
                },
                digest,
            ),
            msg_size,
        )

    svc_node_id, svc_name, svc_payload = decode_service_body(full_body)
    if security_header:
        svc_payload = {"security_header": security_header, **svc_payload}

    return (
        ParsedOpcUaFrame(
            msg_type,
            chunk_type,
            msg_size,
            secure_channel_id,
            token_id,
            seq_num,
            req_id,
            svc_node_id,
            svc_name,
            svc_payload,
            digest,
        ),
        msg_size,
    )


def parse_stream_frames(stream_bytes: bytes) -> List[ParsedOpcUaFrame]:
    """Parse all sequential IEC 62541-6 frames from a contiguous TCP byte stream."""
    frames: List[ParsedOpcUaFrame] = []
    acc: Dict[Tuple[int, int], bytearray] = {}
    offset = 0
    total = len(stream_bytes)
    while offset < total:
        if total - offset < 8:
            raise OpcUaParseError(f"Trailing {total - offset} incomplete bytes at stream end")
        _, _, msg_size = struct.unpack("<3scI", stream_bytes[offset : offset + 8])
        if offset + msg_size > total:
            raise OpcUaParseError(
                f"Incomplete frame at offset {offset}: needs {msg_size} bytes, only {total - offset} left"
            )
        parsed, consumed = parse_opcua_message_bytes(stream_bytes[offset : offset + msg_size], acc)
        if parsed is not None:
            frames.append(parsed)
        offset += consumed
    return frames


# ---------------------------------------------------------------------------
# Pure-Python libpcap Parser & TCP 4840 Stream Reassembler
# ---------------------------------------------------------------------------

def parse_pcap_tcp_streams(
    pcap_path: pathlib.Path,
    target_port: int = OPCUA_DEFAULT_PORT,
) -> Dict[Tuple[str, int, str, int], Tuple[float, bytes]]:
    """
    Parse a libpcap file (Ethernet/SLL/RawIP/Loopback -> IPv4 -> TCP) and
    reassemble ordered byte streams where src_port == target_port or dst_port == target_port.
    Returns mapping: (src_ip, src_port, dst_ip, dst_port) -> (first_pkt_ts, reassembled_bytes).
    """
    raw = pcap_path.read_bytes()
    if len(raw) < 24:
        raise OpcUaParseError("PCAP file shorter than 24-byte global header")

    magic = raw[:4]
    if magic == b"\xd4\xc3\xb2\xa1":
        endian, ts_div = "<", 1_000_000.0
    elif magic == b"\xa1\xb2\xc3\xd4":
        endian, ts_div = ">", 1_000_000.0
    elif magic == b"\x4d\x3c\xb2\xa1":
        endian, ts_div = "<", 1_000_000_000.0
    elif magic == b"\xa1\xb2\x3c\x4d":
        endian, ts_div = ">", 1_000_000_000.0
    else:
        raise OpcUaParseError(f"Unsupported PCAP magic bytes: {magic.hex()}")

    _, _, _, _, _, linktype = struct.unpack(f"{endian}HHIIII", raw[4:24])
    offset = 24
    # flow_key -> list of (tcp_seq, pkt_ts, payload)
    segments: Dict[Tuple[str, int, str, int], List[Tuple[int, float, bytes]]] = {}

    while offset + 16 <= len(raw):
        ts_sec, ts_sub, incl_len, _orig_len = struct.unpack(f"{endian}IIII", raw[offset : offset + 16])
        offset += 16
        if offset + incl_len > len(raw):
            break
        pkt = raw[offset : offset + incl_len]
        offset += incl_len
        pkt_ts = ts_sec + (ts_sub / ts_div)

        # Link-layer offset
        if linktype == 1:  # Ethernet
            if len(pkt) < 14:
                continue
            eth_type = struct.unpack("!H", pkt[12:14])[0]
            if eth_type == 0x8100 and len(pkt) >= 18:
                eth_type = struct.unpack("!H", pkt[16:18])[0]
                ip_off = 18
            else:
                ip_off = 14
            if eth_type != 0x0800:
                continue
        elif linktype == 113:  # Linux SLL
            if len(pkt) < 16 or struct.unpack("!H", pkt[14:16])[0] != 0x0800:
                continue
            ip_off = 16
        elif linktype in (0, 108):  # BSD Loopback
            if len(pkt) < 4:
                continue
            ip_off = 4
        elif linktype in (101, 228):  # Raw IPv4
            ip_off = 0
        else:
            continue

        if len(pkt) < ip_off + 20:
            continue
        ver_ihl = pkt[ip_off]
        if (ver_ihl >> 4) != 4:
            continue
        ihl = (ver_ihl & 0x0F) * 4
        proto = pkt[ip_off + 9]
        if proto != 6:  # TCP
            continue
        total_ip_len = struct.unpack("!H", pkt[ip_off + 2 : ip_off + 4])[0]
        src_ip = socket.inet_ntoa(pkt[ip_off + 12 : ip_off + 16])
        dst_ip = socket.inet_ntoa(pkt[ip_off + 16 : ip_off + 20])

        tcp_off = ip_off + ihl
        if len(pkt) < tcp_off + 20:
            continue
        src_port, dst_port, tcp_seq = struct.unpack("!HHI", pkt[tcp_off : tcp_off + 8])
        if src_port != target_port and dst_port != target_port:
            continue
        data_offset = (pkt[tcp_off + 12] >> 4) * 4
        payload_start = tcp_off + data_offset
        payload_end = min(len(pkt), ip_off + total_ip_len)
        if payload_end <= payload_start:
            continue
        tcp_payload = pkt[payload_start:payload_end]
        flow = (src_ip, src_port, dst_ip, dst_port)
        segments.setdefault(flow, []).append((tcp_seq, pkt_ts, tcp_payload))

    reassembled: Dict[Tuple[str, int, str, int], Tuple[float, bytes]] = {}
    for flow, seg_list in segments.items():
        seg_list.sort(key=lambda item: item[0])
        buf = bytearray()
        expected_seq: Optional[int] = None
        first_ts = seg_list[0][1]
        for seq, _ts, data in seg_list:
            if expected_seq is None:
                buf.extend(data)
                expected_seq = seq + len(data)
            elif seq == expected_seq:
                buf.extend(data)
                expected_seq += len(data)
            elif seq < expected_seq:
                overlap = expected_seq - seq
                if overlap < len(data):
                    buf.extend(data[overlap:])
                    expected_seq += len(data) - overlap
            else:
                # Out-of-order gap; append remaining segment bytes
                buf.extend(data)
                expected_seq = seq + len(data)
        reassembled[flow] = (first_ts, bytes(buf))
    return reassembled


# ---------------------------------------------------------------------------
# SQLite3 WAL Persistence & WORM Hash-Chained Causal Ledger
# ---------------------------------------------------------------------------

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS extraction_runs (
    run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    mode            TEXT NOT NULL CHECK (mode IN ('live_tcp', 'pcap')),
    source_target   TEXT NOT NULL,
    port            INTEGER NOT NULL CHECK (port BETWEEN 1 AND 65535),
    started_utc     TEXT NOT NULL,
    completed_utc   TEXT
);

CREATE TABLE IF NOT EXISTS opcua_frames (
    frame_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id            INTEGER NOT NULL REFERENCES extraction_runs(run_id) ON DELETE CASCADE,
    frame_seq         INTEGER NOT NULL CHECK (frame_seq >= 1),
    timestamp_utc     TEXT NOT NULL,
    direction         TEXT NOT NULL CHECK (direction IN ('client_to_server', 'server_to_client', 'stream')),
    src_endpoint      TEXT NOT NULL,
    dst_endpoint      TEXT NOT NULL,
    msg_type          TEXT NOT NULL CHECK (msg_type IN ('HEL','ACK','ERR','RHE','OPN','CLO','MSG')),
    chunk_type        TEXT NOT NULL CHECK (chunk_type IN ('F','C','A')),
    msg_size          INTEGER NOT NULL CHECK (msg_size >= 8),
    secure_channel_id INTEGER,
    token_id          INTEGER,
    sequence_number   INTEGER,
    request_id        INTEGER,
    service_node_id   TEXT,
    service_name      TEXT,
    payload_json      TEXT NOT NULL,
    frame_sha256      TEXT NOT NULL CHECK (length(frame_sha256) = 64)
);

CREATE INDEX IF NOT EXISTS idx_frames_run_seq ON opcua_frames(run_id, frame_seq);
CREATE INDEX IF NOT EXISTS idx_frames_service ON opcua_frames(service_node_id);

CREATE TABLE IF NOT EXISTS extracted_data_values (
    dv_id                INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id               INTEGER NOT NULL REFERENCES extraction_runs(run_id) ON DELETE CASCADE,
    frame_id             INTEGER NOT NULL REFERENCES opcua_frames(frame_id) ON DELETE CASCADE,
    node_id              TEXT NOT NULL,
    attribute_id         INTEGER NOT NULL DEFAULT 13,
    variant_type         TEXT NOT NULL,
    value_json           TEXT NOT NULL,
    status_code_hex      TEXT NOT NULL,
    status_name          TEXT NOT NULL,
    source_timestamp_utc TEXT,
    server_timestamp_utc TEXT,
    provenance_sha256    TEXT NOT NULL CHECK (length(provenance_sha256) = 64)
);

CREATE INDEX IF NOT EXISTS idx_dv_run_node ON extracted_data_values(run_id, node_id);

CREATE TABLE IF NOT EXISTS discovered_endpoints (
    ep_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id              INTEGER NOT NULL REFERENCES extraction_runs(run_id) ON DELETE CASCADE,
    frame_id            INTEGER NOT NULL REFERENCES opcua_frames(frame_id) ON DELETE CASCADE,
    endpoint_url        TEXT NOT NULL,
    security_mode       TEXT NOT NULL,
    security_policy_uri TEXT NOT NULL,
    application_uri     TEXT,
    product_uri         TEXT
);

CREATE TABLE IF NOT EXISTS causal_ledger (
    seq            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id         INTEGER NOT NULL REFERENCES extraction_runs(run_id),
    timestamp_utc  TEXT NOT NULL,
    event_type     TEXT NOT NULL,
    provenance_ref TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256) = 64),
    prev_hash      TEXT NOT NULL CHECK (length(prev_hash) = 64),
    entry_hash     TEXT NOT NULL CHECK (length(entry_hash) = 64)
);

CREATE TRIGGER IF NOT EXISTS trg_causal_ledger_no_update
BEFORE UPDATE ON causal_ledger
BEGIN
    SELECT RAISE(ABORT, 'WORM violation: causal_ledger is append-only');
END;

CREATE TRIGGER IF NOT EXISTS trg_causal_ledger_no_delete
BEFORE DELETE ON causal_ledger
BEGIN
    SELECT RAISE(ABORT, 'WORM violation: causal_ledger is append-only');
END;
"""


class OpcUaStore:
    """SQLite3 WAL persistence engine with WORM SHA-256 hash-chained causal ledger."""

    GENESIS_HASH = "0" * 64

    def __init__(self, db_path: pathlib.Path) -> None:
        self.db_path = db_path
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def begin_run(self, mode: str, source_target: str, port: int) -> int:
        cur = self.conn.execute(
            "INSERT INTO extraction_runs(mode, source_target, port, started_utc) VALUES (?, ?, ?, ?)",
            (mode, source_target, port, utc_now_iso()),
        )
        run_id = int(cur.lastrowid)
        self._append_ledger(run_id, "RUN_START", f"{mode}:{source_target}:{port}", sha256_hex(source_target.encode()))
        self.conn.commit()
        return run_id

    def finish_run(self, run_id: int) -> None:
        now = utc_now_iso()
        self.conn.execute(
            "UPDATE extraction_runs SET completed_utc = ? WHERE run_id = ?",
            (now, run_id),
        )
        self._append_ledger(run_id, "RUN_COMPLETE", f"run:{run_id}", sha256_hex(now.encode()))
        self.conn.commit()

    def _append_ledger(self, run_id: int, event_type: str, provenance_ref: str, payload_sha256: str) -> str:
        row = self.conn.execute(
            "SELECT entry_hash FROM causal_ledger ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        prev_hash = row["entry_hash"] if row else self.GENESIS_HASH
        ts = utc_now_iso()
        canonical = f"{prev_hash}|{run_id}|{ts}|{event_type}|{provenance_ref}|{payload_sha256}".encode("utf-8")
        entry_hash = sha256_hex(canonical)
        self.conn.execute(
            """
            INSERT INTO causal_ledger(run_id, timestamp_utc, event_type, provenance_ref, payload_sha256, prev_hash, entry_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (run_id, ts, event_type, provenance_ref, payload_sha256, prev_hash, entry_hash),
        )
        return entry_hash

    def record_frame(
        self,
        run_id: int,
        frame_seq: int,
        direction: str,
        src_endpoint: str,
        dst_endpoint: str,
        frame: ParsedOpcUaFrame,
        timestamp_utc: Optional[str] = None,
        correlated_read_nodes: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        ts = timestamp_utc or utc_now_iso()
        payload_json = json.dumps(frame.payload, sort_keys=True, separators=(",", ":"))
        cur = self.conn.execute(
            """
            INSERT INTO opcua_frames(
                run_id, frame_seq, timestamp_utc, direction, src_endpoint, dst_endpoint,
                msg_type, chunk_type, msg_size, secure_channel_id, token_id,
                sequence_number, request_id, service_node_id, service_name,
                payload_json, frame_sha256
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                frame_seq,
                ts,
                direction,
                src_endpoint,
                dst_endpoint,
                frame.msg_type,
                frame.chunk_type,
                frame.msg_size,
                frame.secure_channel_id,
                frame.token_id,
                frame.sequence_number,
                frame.request_id,
                frame.service_node_id,
                frame.service_name,
                payload_json,
                frame.frame_sha256,
            ),
        )
        frame_id = int(cur.lastrowid)
        self._append_ledger(
            run_id,
            f"FRAME:{frame.msg_type}:{frame.service_name or 'RAW'}",
            f"frame:{frame_id}:req:{frame.request_id}",
            frame.frame_sha256,
        )

        # Extract discovered endpoints from GetEndpointsResponse / CreateSessionResponse
        endpoints = frame.payload.get("endpoints") or frame.payload.get("server_endpoints") or []
        for ep in endpoints:
            srv = ep.get("server") or {}
            self.conn.execute(
                """
                INSERT INTO discovered_endpoints(
                    run_id, frame_id, endpoint_url, security_mode, security_policy_uri,
                    application_uri, product_uri
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    frame_id,
                    ep.get("endpoint_url") or "",
                    ep.get("security_mode") or "None",
                    ep.get("security_policy_uri") or "",
                    srv.get("application_uri"),
                    srv.get("product_uri"),
                ),
            )

        # Extract DataValues from ReadResponse
        if frame.service_node_id == "ns=0;i=634":
            results = frame.payload.get("results") or []
            for idx, dv in enumerate(results):
                node_id = f"read_index:{idx}"
                attr_id = 13
                if correlated_read_nodes and idx < len(correlated_read_nodes):
                    node_id = correlated_read_nodes[idx]["node_id"]
                    attr_id = int(correlated_read_nodes[idx].get("attribute_id", 13))
                self._insert_data_value(run_id, frame_id, node_id, attr_id, dv, frame.frame_sha256)

        # Extract DataValues from PublishResponse -> DataChangeNotification
        if frame.service_node_id == "ns=0;i=829":
            notif_msg = frame.payload.get("notification_message") or {}
            for ext in notif_msg.get("notification_data") or []:
                decoded = ext.get("decoded") or {}
                for mi in decoded.get("monitored_items") or []:
                    node_id = f"client_handle:{mi['client_handle']}"
                    self._insert_data_value(run_id, frame_id, node_id, 13, mi["data_value"], frame.frame_sha256)

        self.conn.commit()
        return frame_id

    def _insert_data_value(
        self,
        run_id: int,
        frame_id: int,
        node_id: str,
        attr_id: int,
        dv: Dict[str, Any],
        frame_sha: str,
    ) -> None:
        variant = dv.get("variant") or {"type_name": "Null", "value": None}
        val_json = json.dumps(variant.get("value"), sort_keys=True)
        prov = sha256_hex(f"{frame_sha}|{node_id}|{attr_id}|{val_json}".encode("utf-8"))
        self.conn.execute(
            """
            INSERT INTO extracted_data_values(
                run_id, frame_id, node_id, attribute_id, variant_type, value_json,
                status_code_hex, status_name, source_timestamp_utc, server_timestamp_utc,
                provenance_sha256
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                frame_id,
                node_id,
                attr_id,
                variant.get("type_name", "Null"),
                val_json,
                dv.get("status_hex", "0x00000000"),
                dv.get("status_name", "Good"),
                dv.get("source_timestamp_utc"),
                dv.get("server_timestamp_utc"),
                prov,
            ),
        )
        self._append_ledger(run_id, "EXTRACT_DATAVALUE", f"node:{node_id}", prov)

    def verify_causal_ledger(self) -> Dict[str, Any]:
        rows = self.conn.execute("SELECT * FROM causal_ledger ORDER BY seq ASC").fetchall()
        expected_prev = self.GENESIS_HASH
        for row in rows:
            if row["prev_hash"] != expected_prev:
                return {"valid": False, "broken_seq": row["seq"], "reason": "prev_hash_mismatch"}
            canonical = (
                f"{row['prev_hash']}|{row['run_id']}|{row['timestamp_utc']}|"
                f"{row['event_type']}|{row['provenance_ref']}|{row['payload_sha256']}"
            ).encode("utf-8")
            recomputed = sha256_hex(canonical)
            if recomputed != row["entry_hash"]:
                return {"valid": False, "broken_seq": row["seq"], "reason": "entry_hash_mismatch"}
            expected_prev = recomputed
        return {"valid": True, "entries": len(rows), "head_hash": expected_prev}


# ---------------------------------------------------------------------------
# Live IEC 62541-6 OPC UA 4840/TCP Client Extractor
# ---------------------------------------------------------------------------

def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise OpcUaParseError(f"TCP socket closed after {len(buf)}/{n} bytes")
        buf.extend(chunk)
    return bytes(buf)


def _recv_opcua_frame(sock: socket.socket) -> bytes:
    header = _recv_exact(sock, 8)
    _, _, msg_size = struct.unpack("<3scI", header)
    if msg_size < 8:
        raise OpcUaParseError(f"Invalid incoming UA-TCP frame size: {msg_size}")
    return header + _recv_exact(sock, msg_size - 8)


def _wrap_ua_tcp(msg_type: bytes, chunk_type: bytes, body: bytes) -> bytes:
    return struct.pack("<3scI", msg_type, chunk_type, 8 + len(body)) + body


def _encode_request_header(
    w: BinaryWriter, auth_token: str, request_handle: int, timeout_ms: int = 10000
) -> None:
    w.write_node_id(auth_token)
    w.write_datetime()
    w.write_uint32(request_handle)
    w.write_uint32(0)  # returnDiagnostics
    w.write_string(None)  # auditEntryId
    w.write_uint32(timeout_ms)
    w.write_node_id("ns=0;i=0")  # AdditionalHeader TypeId
    w.write_byte(0x00)  # No body


def build_hel_frame(endpoint_url: str) -> bytes:
    w = BinaryWriter()
    w.write_uint32(0)       # ProtocolVersion
    w.write_uint32(65535)   # ReceiveBufferSize
    w.write_uint32(65535)   # SendBufferSize
    w.write_uint32(4194304) # MaxMessageSize
    w.write_uint32(1024)    # MaxChunkCount
    w.write_string(endpoint_url)
    return _wrap_ua_tcp(b"HEL", b"F", w.to_bytes())


def build_opn_frame(seq_num: int, req_id: int) -> bytes:
    w = BinaryWriter()
    w.write_uint32(0)  # SecureChannelId = 0 for initial issue
    w.write_string(SECURITY_POLICY_NONE)
    w.write_bytestring(None)  # SenderCertificate
    w.write_bytestring(None)  # ReceiverCertificateThumbprint
    w.write_uint32(seq_num)
    w.write_uint32(req_id)
    w.write_node_id("ns=0;i=446")  # OpenSecureChannelRequest
    _encode_request_header(w, "ns=0;i=0", req_id)
    w.write_uint32(0)  # ClientProtocolVersion
    w.write_int32(0)   # RequestType = Issue (0)
    w.write_int32(1)   # SecurityMode = None (1)
    w.write_bytestring(None)  # ClientNonce
    w.write_uint32(300000)    # RequestedLifetime (ms)
    return _wrap_ua_tcp(b"OPN", b"F", w.to_bytes())


def build_msg_frame(channel_id: int, token_id: int, seq_num: int, req_id: int, body: bytes) -> bytes:
    header = struct.pack("<IIII", channel_id, token_id, seq_num, req_id)
    return _wrap_ua_tcp(b"MSG", b"F", header + body)


def build_get_endpoints_body(req_id: int, endpoint_url: str) -> bytes:
    w = BinaryWriter()
    w.write_node_id("ns=0;i=428")
    _encode_request_header(w, "ns=0;i=0", req_id)
    w.write_string(endpoint_url)
    w.write_int32(0)  # LocaleIds
    w.write_int32(0)  # ProfileUris
    return w.to_bytes()


def build_create_session_body(req_id: int, endpoint_url: str) -> bytes:
    w = BinaryWriter()
    w.write_node_id("ns=0;i=461")
    _encode_request_header(w, "ns=0;i=0", req_id)
    # ClientDescription
    w.write_string("urn:opcua:tcp:extractor:client")
    w.write_string("urn:opcua:tcp:extractor")
    w.write_localized_text("en", "OPC UA 4840/TCP Extractor")
    w.write_int32(1)  # ApplicationType = Client
    w.write_string(None)
    w.write_string(None)
    w.write_int32(-1)  # DiscoveryUrls
    w.write_string(None)  # ServerUri
    w.write_string(endpoint_url)
    w.write_string("opcua-tcp-extractor-session")
    w.write_bytestring(None)  # ClientNonce
    w.write_bytestring(None)  # ClientCertificate
    w.write_double(120000.0)  # RequestedSessionTimeout
    w.write_uint32(4194304)   # MaxResponseMessageSize
    return w.to_bytes()


def build_activate_session_body(req_id: int, auth_token: str) -> bytes:
    w = BinaryWriter()
    w.write_node_id("ns=0;i=467")
    _encode_request_header(w, auth_token, req_id)
    w.write_string(None)      # ClientSignature.Algorithm
    w.write_bytestring(None)  # ClientSignature.Signature
    w.write_int32(0)          # ClientSoftwareCertificates
    w.write_int32(1)          # LocaleIds
    w.write_string("en")
    # AnonymousIdentityToken (ns=0;i=321)
    tok_w = BinaryWriter()
    tok_w.write_string("anonymous")
    w.write_node_id("ns=0;i=321")
    w.write_byte(0x01)
    w.write_bytestring(tok_w.to_bytes())
    w.write_string(None)      # UserTokenSignature.Algorithm
    w.write_bytestring(None)  # UserTokenSignature.Signature
    return w.to_bytes()


def build_read_body(req_id: int, auth_token: str, node_ids: Sequence[str], attribute_id: int = 13) -> bytes:
    w = BinaryWriter()
    w.write_node_id("ns=0;i=631")
    _encode_request_header(w, auth_token, req_id)
    w.write_double(0.0)  # MaxAge
    w.write_int32(2)     # TimestampsToReturn = Both (2)
    w.write_int32(len(node_ids))
    for nid in node_ids:
        w.write_node_id(nid)
        w.write_uint32(attribute_id)
        w.write_string(None)  # IndexRange
        w.write_qualified_name(0, None)  # DataEncoding
    return w.to_bytes()


def build_close_session_body(req_id: int, auth_token: str) -> bytes:
    w = BinaryWriter()
    w.write_node_id("ns=0;i=473")
    _encode_request_header(w, auth_token, req_id)
    w.write_bool(True)
    return w.to_bytes()


def build_clo_frame(channel_id: int, token_id: int, seq_num: int, req_id: int) -> bytes:
    w = BinaryWriter()
    w.write_uint32(channel_id)
    w.write_uint32(token_id)
    w.write_uint32(seq_num)
    w.write_uint32(req_id)
    w.write_node_id("ns=0;i=452")
    _encode_request_header(w, "ns=0;i=0", req_id)
    return _wrap_ua_tcp(b"CLO", b"F", w.to_bytes())


def extract_live_opcua(
    host: str,
    port: int,
    node_ids: Sequence[str],
    db_path: pathlib.Path,
    timeout_s: float = 5.0,
) -> Dict[str, Any]:
    """Connect to a live OPC UA 4840/TCP server, parse all frames, and persist DataValues."""
    endpoint_url = f"opc.tcp://{host}:{port}"
    store = OpcUaStore(db_path)
    run_id = store.begin_run("live_tcp", endpoint_url, port)
    frame_seq = 0
    seq_num = 1
    req_id = 1
    extracted_summary: List[Dict[str, Any]] = []

    try:
        with socket.create_connection((host, port), timeout=timeout_s) as sock:
            local_ep = f"{sock.getsockname()[0]}:{sock.getsockname()[1]}"
            remote_ep = f"{host}:{port}"

            def exchange(raw_req: bytes, read_nodes: Optional[List[Dict[str, Any]]] = None) -> ParsedOpcUaFrame:
                nonlocal frame_seq
                req_parsed, _ = parse_opcua_message_bytes(raw_req)
                assert req_parsed is not None
                frame_seq += 1
                store.record_frame(run_id, frame_seq, "client_to_server", local_ep, remote_ep, req_parsed)
                sock.sendall(raw_req)

                raw_resp = _recv_opcua_frame(sock)
                resp_parsed, _ = parse_opcua_message_bytes(raw_resp)
                assert resp_parsed is not None
                frame_seq += 1
                store.record_frame(
                    run_id,
                    frame_seq,
                    "server_to_client",
                    remote_ep,
                    local_ep,
                    resp_parsed,
                    correlated_read_nodes=read_nodes,
                )
                return resp_parsed

            # 1. HEL / ACK
            ack = exchange(build_hel_frame(endpoint_url))
            if ack.msg_type != "ACK":
                raise OpcUaParseError(f"Expected ACK, received {ack.msg_type}: {ack.payload}")

            # 2. OPN (SecurityPolicy#None)
            opn_resp = exchange(build_opn_frame(seq_num, req_id))
            sec_tok = opn_resp.payload["security_token"]
            channel_id = int(sec_tok["channel_id"])
            token_id = int(sec_tok["token_id"])
            seq_num += 1
            req_id += 1

            # 3. GetEndpoints
            ep_resp = exchange(
                build_msg_frame(channel_id, token_id, seq_num, req_id, build_get_endpoints_body(req_id, endpoint_url))
            )
            seq_num += 1
            req_id += 1

            # 4. CreateSession
            cs_resp = exchange(
                build_msg_frame(channel_id, token_id, seq_num, req_id, build_create_session_body(req_id, endpoint_url))
            )
            auth_token = cs_resp.payload["authentication_token"]
            seq_num += 1
            req_id += 1

            # 5. ActivateSession
            exchange(
                build_msg_frame(channel_id, token_id, seq_num, req_id, build_activate_session_body(req_id, auth_token))
            )
            seq_num += 1
            req_id += 1

            # 6. Read requested NodeIds
            read_meta = [{"node_id": nid, "attribute_id": 13} for nid in node_ids]
            read_resp = exchange(
                build_msg_frame(channel_id, token_id, seq_num, req_id, build_read_body(req_id, auth_token, node_ids)),
                read_nodes=read_meta,
            )
            for idx, dv in enumerate(read_resp.payload.get("results", [])):
                extracted_summary.append({
                    "node_id": node_ids[idx],
                    "variant_type": (dv.get("variant") or {}).get("type_name", "Null"),
                    "value": (dv.get("variant") or {}).get("value"),
                    "status": dv.get("status_name"),
                    "source_timestamp_utc": dv.get("source_timestamp_utc"),
                })
            seq_num += 1
            req_id += 1

            # 7. CloseSession & CLO
            exchange(
                build_msg_frame(channel_id, token_id, seq_num, req_id, build_close_session_body(req_id, auth_token))
            )
            seq_num += 1
            req_id += 1
            clo_raw = build_clo_frame(channel_id, token_id, seq_num, req_id)
            clo_parsed, _ = parse_opcua_message_bytes(clo_raw)
            assert clo_parsed is not None
            frame_seq += 1
            store.record_frame(run_id, frame_seq, "client_to_server", local_ep, remote_ep, clo_parsed)
            sock.sendall(clo_raw)

        store.finish_run(run_id)
        ledger_check = store.verify_causal_ledger()
        return {
            "run_id": run_id,
            "endpoint_url": endpoint_url,
            "frames_parsed": frame_seq,
            "endpoints_discovered": len(ep_resp.payload.get("endpoints", [])),
            "extracted_values": extracted_summary,
            "causal_ledger": ledger_check,
        }
    finally:
        store.close()


# ---------------------------------------------------------------------------
# PCAP Extraction Pipeline
# ---------------------------------------------------------------------------

def extract_pcap_opcua(
    pcap_path: pathlib.Path,
    db_path: pathlib.Path,
    port: int = OPCUA_DEFAULT_PORT,
) -> Dict[str, Any]:
    """Reassemble TCP streams on target port from PCAP, decode OPC UA frames, persist to SQLite WAL."""
    streams = parse_pcap_tcp_streams(pcap_path, target_port=port)
    store = OpcUaStore(db_path)
    run_id = store.begin_run("pcap", str(pcap_path), port)
    frame_seq = 0
    # Correlate ReadRequest (channel_id, request_id) -> nodes_to_read
    pending_reads: Dict[Tuple[Optional[int], Optional[int]], List[Dict[str, Any]]] = {}

    try:
        # Process client->server streams first so ReadRequest NodeIds correlate with ReadResponse
        ordered_flows = sorted(
            streams.items(),
            key=lambda kv: (0 if kv[0][3] == port else 1, kv[1][0]),
        )
        for (src_ip, src_port, dst_ip, dst_port), (first_ts, payload) in ordered_flows:
            direction = "client_to_server" if dst_port == port else "server_to_client"
            src_ep = f"{src_ip}:{src_port}"
            dst_ep = f"{dst_ip}:{dst_port}"
            ts_iso = datetime.datetime.fromtimestamp(first_ts, tz=datetime.timezone.utc).isoformat()
            frames = parse_stream_frames(payload)
            for frame in frames:
                frame_seq += 1
                if frame.service_node_id == "ns=0;i=631":
                    pending_reads[(frame.secure_channel_id, frame.request_id)] = frame.payload.get(
                        "nodes_to_read", []
                    )
                corr_nodes = None
                if frame.service_node_id == "ns=0;i=634":
                    corr_nodes = pending_reads.get((frame.secure_channel_id, frame.request_id))
                store.record_frame(
                    run_id,
                    frame_seq,
                    direction,
                    src_ep,
                    dst_ep,
                    frame,
                    timestamp_utc=ts_iso,
                    correlated_read_nodes=corr_nodes,
                )

        store.finish_run(run_id)
        dv_rows = store.conn.execute(
            "SELECT node_id, variant_type, value_json, status_name, source_timestamp_utc FROM extracted_data_values WHERE run_id = ?",
            (run_id,),
        ).fetchall()
        ledger_check = store.verify_causal_ledger()
        return {
            "run_id": run_id,
            "pcap": str(pcap_path),
            "tcp_flows": len(streams),
            "frames_parsed": frame_seq,
            "extracted_values": [
                {
                    "node_id": r["node_id"],
                    "variant_type": r["variant_type"],
                    "value": json.loads(r["value_json"]),
                    "status": r["status_name"],
                    "source_timestamp_utc": r["source_timestamp_utc"],
                }
                for r in dv_rows
            ],
            "causal_ledger": ledger_check,
        }
    finally:
        store.close()


# ---------------------------------------------------------------------------
# Minimal IEC 62541-6 Loopback Server (For Real Live-Socket Integration)
# ---------------------------------------------------------------------------

class LoopbackOpcUaServer:
    """Standards-compliant IEC 62541-6 UA-TCP loopback server for end-to-end socket verification."""

    def __init__(self, host: str, port: int, address_space: Dict[str, Tuple[int, Any, bool]]) -> None:
        self.host = host
        self.port = port
        self.address_space = address_space
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((host, port))
        self.bound_port = self._sock.getsockname()[1]
        self._sock.listen(4)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        try:
            self._sock.close()
        except OSError:
            pass
        self._thread.join(timeout=2.0)

    def _serve_loop(self) -> None:
        self._sock.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                self._handle_client(conn)

    def _encode_response_header(self, w: BinaryWriter, req_handle: int, result_code: int = 0) -> None:
        w.write_datetime()
        w.write_uint32(req_handle)
        w.write_uint32(result_code)
        w.write_byte(0x00)  # ServiceDiagnostics
        w.write_int32(0)    # StringTable
        w.write_node_id("ns=0;i=0")
        w.write_byte(0x00)

    def _encode_endpoint(self, w: BinaryWriter, endpoint_url: str) -> None:
        w.write_string(endpoint_url)
        w.write_string("urn:iec62541:loopback:server")
        w.write_string("urn:iec62541:loopback:product")
        w.write_localized_text("en", "IEC 62541-6 Loopback Telemetry Server")
        w.write_int32(0)  # Server
        w.write_string(None)
        w.write_string(None)
        w.write_int32(1)
        w.write_string(endpoint_url)
        w.write_bytestring(None)
        w.write_int32(1)  # SecurityMode = None
        w.write_string(SECURITY_POLICY_NONE)
        w.write_int32(1)
        w.write_string("anonymous")
        w.write_int32(0)
        w.write_string(None)
        w.write_string(None)
        w.write_string(None)
        w.write_string("http://opcfoundation.org/UA-Profile/Transport/uatcp-uasc-uabinary")
        w.write_byte(0)

    def _handle_client(self, conn: socket.socket) -> None:
        channel_id = 1001
        token_id = 1
        server_seq = 1
        endpoint_url = f"opc.tcp://{self.host}:{self.bound_port}"

        while True:
            try:
                raw = _recv_opcua_frame(conn)
            except OpcUaParseError:
                break
            frame, _ = parse_opcua_message_bytes(raw)
            if frame is None:
                continue

            if frame.msg_type == "HEL":
                w = BinaryWriter()
                w.write_uint32(0)
                w.write_uint32(65535)
                w.write_uint32(65535)
                w.write_uint32(4194304)
                w.write_uint32(1024)
                conn.sendall(_wrap_ua_tcp(b"ACK", b"F", w.to_bytes()))

            elif frame.msg_type == "OPN":
                req_h = frame.payload["request_header"]["request_handle"]
                w = BinaryWriter()
                w.write_uint32(channel_id)
                w.write_string(SECURITY_POLICY_NONE)
                w.write_bytestring(None)
                w.write_bytestring(None)
                w.write_uint32(server_seq)
                w.write_uint32(frame.request_id or 1)
                w.write_node_id("ns=0;i=449")
                self._encode_response_header(w, req_h)
                w.write_uint32(0)
                w.write_uint32(channel_id)
                w.write_uint32(token_id)
                w.write_datetime()
                w.write_uint32(300000)
                w.write_bytestring(None)
                conn.sendall(_wrap_ua_tcp(b"OPN", b"F", w.to_bytes()))
                server_seq += 1

            elif frame.msg_type == "MSG":
                req_h = frame.payload["request_header"]["request_handle"]
                bw = BinaryWriter()
                if frame.service_node_id == "ns=0;i=428":  # GetEndpoints
                    bw.write_node_id("ns=0;i=431")
                    self._encode_response_header(bw, req_h)
                    bw.write_int32(1)
                    self._encode_endpoint(bw, endpoint_url)

                elif frame.service_node_id == "ns=0;i=461":  # CreateSession
                    bw.write_node_id("ns=0;i=464")
                    self._encode_response_header(bw, req_h)
                    bw.write_node_id("ns=1;i=5001")
                    bw.write_node_id("ns=1;i=5002")
                    bw.write_double(120000.0)
                    bw.write_bytestring(None)
                    bw.write_bytestring(None)
                    bw.write_int32(1)
                    self._encode_endpoint(bw, endpoint_url)

                elif frame.service_node_id == "ns=0;i=467":  # ActivateSession
                    bw.write_node_id("ns=0;i=470")
                    self._encode_response_header(bw, req_h)
                    bw.write_bytestring(None)
                    bw.write_int32(0)
                    bw.write_int32(0)

                elif frame.service_node_id == "ns=0;i=631":  # Read
                    bw.write_node_id("ns=0;i=634")
                    self._encode_response_header(bw, req_h)
                    nodes = frame.payload.get("nodes_to_read", [])
                    bw.write_int32(len(nodes))
                    now = datetime.datetime.now(datetime.timezone.utc)
                    for item in nodes:
                        nid = item["node_id"]
                        if nid in self.address_space:
                            t_id, val, is_arr = self.address_space[nid]
                            bw.write_data_value(t_id, val, is_array=is_arr, source_ts=now, server_ts=now)
                        else:
                            # BadNodeIdUnknown (0x80340000)
                            bw.write_byte(0x02)
                            bw.write_uint32(0x80340000)
                    bw.write_int32(0)

                elif frame.service_node_id == "ns=0;i=473":  # CloseSession
                    bw.write_node_id("ns=0;i=476")
                    self._encode_response_header(bw, req_h)

                conn.sendall(build_msg_frame(channel_id, token_id, server_seq, frame.request_id or 1, bw.to_bytes()))
                server_seq += 1

            elif frame.msg_type == "CLO":
                break


# ---------------------------------------------------------------------------
# Query & CLI Entrypoint
# ---------------------------------------------------------------------------

def query_database(db_path: pathlib.Path) -> Dict[str, Any]:
    store = OpcUaStore(db_path)
    try:
        runs = [dict(r) for r in store.conn.execute("SELECT * FROM extraction_runs ORDER BY run_id").fetchall()]
        endpoints = [dict(r) for r in store.conn.execute("SELECT * FROM discovered_endpoints ORDER BY ep_id").fetchall()]
        dvs = [dict(r) for r in store.conn.execute("SELECT * FROM extracted_data_values ORDER BY dv_id").fetchall()]
        for d in dvs:
            d["value"] = json.loads(d.pop("value_json"))
        frames_count = store.conn.execute("SELECT COUNT(*) AS c FROM opcua_frames").fetchone()["c"]
        ledger = store.verify_causal_ledger()
        return {
            "runs": runs,
            "frames_total": frames_count,
            "discovered_endpoints": endpoints,
            "extracted_data_values": dvs,
            "causal_ledger": ledger,
        }
    finally:
        store.close()


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="IEC 62541-6 OPC UA 4840/TCP Binary Parser, Live Extractor & PCAP Reassembler"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_live = sub.add_parser("extract-live", help="Connect to an OPC UA 4840/TCP server and extract nodes")
    p_live.add_argument("--host", required=True, help="Target OPC UA host/IP")
    p_live.add_argument("--port", type=int, default=OPCUA_DEFAULT_PORT, help="TCP port (default: 4840)")
    p_live.add_argument("--nodes", required=True, help="Comma-separated OPC UA NodeIds (e.g. ns=0;i=2258,ns=2;s=Temp)")
    p_live.add_argument("--db", required=True, help="Output SQLite3 WAL database path")
    p_live.add_argument("--timeout", type=float, default=5.0, help="Socket timeout in seconds")

    p_pcap = sub.add_parser("parse-pcap", help="Parse OPC UA 4840/TCP traffic from a libpcap file")
    p_pcap.add_argument("--pcap", required=True, help="Input .pcap file path")
    p_pcap.add_argument("--port", type=int, default=OPCUA_DEFAULT_PORT, help="TCP port filter (default: 4840)")
    p_pcap.add_argument("--db", required=True, help="Output SQLite3 WAL database path")

    p_q = sub.add_parser("query", help="Query extracted OPC UA data and verify WORM causal ledger")
    p_q.add_argument("--db", required=True, help="SQLite3 WAL database path")

    args = parser.parse_args(argv)

    if args.cmd == "extract-live":
        nodes = [n.strip() for n in args.nodes.split(",") if n.strip()]
        res = extract_live_opcua(args.host, args.port, nodes, pathlib.Path(args.db), timeout_s=args.timeout)
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "parse-pcap":
        res = extract_pcap_opcua(pathlib.Path(args.pcap), pathlib.Path(args.db), port=args.port)
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "query":
        res = query_database(pathlib.Path(args.db))
        print(json.dumps(res, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
