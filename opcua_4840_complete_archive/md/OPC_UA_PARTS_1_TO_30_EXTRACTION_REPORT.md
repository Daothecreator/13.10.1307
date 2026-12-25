# OPC UA 4840/TCP & OPC 10000 (Parts 1–30) Primary-Source Extraction Report

**Compiled UTC:** 2026-12-25T10:05:33.316758+00:00  
**Authoritative Primary Sources:**
- OPC Foundation Online Reference: https://reference.opcfoundation.org/
- OPC Foundation UA-Nodeset Repository (`latest`): https://github.com/OPCFoundation/UA-Nodeset
- IANA Service Name and Transport Protocol Port Number Registry: https://www.iana.org/assignments/service-names-port-numbers/service-names-port-numbers.csv

## 1. Extracted First-Party Ground-Truth Volumes

| Dataset / Artifact | Primary Source | Exact Extracted Count |
| --- | --- | --- |
| OPC 10000 Parts 1–26 (Published Core Series) | `reference.opcfoundation.org` | 26 specifications (HTTP 200) |
| OPC 10000 Parts 27–30 (Negative Result) | `reference.opcfoundation.org` | 4 verified HTTP 404 (not published) |
| Core Information Model Nodes (`Opc.Ua.NodeSet2.xml`) | `OPCFoundation/UA-Nodeset` v1.05.07 | 5477 nodes, 17262 references |
| Service DataTypes (`Opc.Ua.NodeSet2.Services.xml`) | `OPCFoundation/UA-Nodeset` | 6175 service/type nodes |
| OPC Binary Schema (`Opc.Ua.Types.bsd`) | `OPCFoundation/UA-Nodeset` | 471 binary types (372 structured, 69 enum, 30 opaque) |
| Official NodeIds (`NodeIds.csv`) | `OPCFoundation/UA-Nodeset` | 14771 lines |
| Official StatusCodes (`StatusCode.csv`) | `OPCFoundation/UA-Nodeset` | 274 lines |
| Official AttributeIds (`AttributeIds.csv`) | `OPCFoundation/UA-Nodeset` | 27 lines |
| Official ServerCapabilities (`ServerCapabilities.csv`) | `OPCFoundation/UA-Nodeset` | 39 lines |
| Official UNECE Engineering Units (`UNECE_to_OPCUA.csv`) | `OPCFoundation/UA-Nodeset` | 1828 lines |
| IANA OPC UA Port Registrations | `iana.org` | 4 registry rows |
| Live `127.0.0.1:4840` TCP Extraction | `opcua_tcp_extractor.py extract-live` | 15 frames, 11 DataValues |
| PCAP `4840/TCP` Reassembly Extraction | `opcua_tcp_extractor.py parse-pcap` | 3 frames (1160 bytes PCAP), 11 DataValues |

## 2. OPC 10000 Parts 1–30 Authoritative Registry

| Part | Document ID | Status | Release Version | Publication Date | Title / Negative Result |
| --- | --- | --- | --- | --- | --- |
| 1 | OPC 10000-1 | HTTP 200 Published | 1.05.06 | 2025-10-22 | OPC-10000-1 – OPC Unified Architecture - Part 1: Overview and Concepts |
| 2 | OPC 10000-2 | HTTP 200 Published | 1.05.06 | 2025-10-22 | OPC-10000-2 – OPC Unified Architecture - Part 2: Security Model |
| 3 | OPC 10000-3 | HTTP 200 Published | 1.05.06 | 2025-10-22 | OPC-10000-3 – OPC Unified Architecture - Part 3: Address Space Model |
| 4 | OPC 10000-4 | HTTP 200 Published | 1.05.07 | 2026-04-15 | OPC-10000-4 – OPC Unified Architecture - Part 4: Services |
| 5 | OPC 10000-5 | HTTP 200 Published | 1.05.06 | 2025-10-22 | OPC-10000-5 – OPC Unified Architecture - Part 5: Information Model |
| 6 | OPC 10000-6 | HTTP 200 Published | 1.05.07 | 2026-04-15 | OPC-10000-6 – OPC Unified Architecture - Part 6: Mappings |
| 7 | OPC 10000-7 | HTTP 200 Published | 1.05.02 | 2022-11-01 | OPC-10000-7 – OPC Unified Architecture - Part 7: Profiles |
| 8 | OPC 10000-8 | HTTP 200 Published | 1.05.07 | 2026-04-15 | OPC-10000-8 – OPC Unified Architecture - Part 8: Data Access |
| 9 | OPC 10000-9 | HTTP 200 Published | 1.05.06 | 2025-10-22 | OPC-10000-9 – OPC Unified Architecture - Part 9: Alarms & Conditions |
| 10 | OPC 10000-10 | HTTP 200 Published | 1.05.00 | 2021-10-15 | OPC-10000-10 – OPC Unified Architecture - Part 10: Programs |
| 11 | OPC 10000-11 | HTTP 200 Published | 1.05.04 | 2024-10-15 | OPC-10000-11 – OPC Unified Architecture - Part 11: Historical Access |
| 12 | OPC 10000-12 | HTTP 200 Published | 1.05.07 | 2026-04-15 | OPC-10000-12 – OPC Unified Architecture - Part 12: Discovery and Global Services |
| 13 | OPC 10000-13 | HTTP 200 Published | 1.05.07 | 2026-04-15 | OPC-10000-13 – OPC Unified Architecture - Part 13: Aggregates |
| 14 | OPC 10000-14 | HTTP 200 Published | 1.05.06 | 2025-10-22 | OPC-10000-14 – OPC Unified Architecture - Part 14: PubSub |
| 15 | OPC 10000-15 | HTTP 200 Published | 1.05.04 | 2024-10-15 | OPC-10000-15 – OPC Unified Architecture - Part 15: Safety |
| 16 | OPC 10000-16 | HTTP 200 Published | 1.05.04 | 2024-10-15 | OPC-10000-16 – OPC Unified Architecture - Part 16: State Machines |
| 17 | OPC 10000-17 | HTTP 200 Published | 1.05.07 | 2026-04-15 | OPC-10000-17 – OPC Unified Architecture - Part 17: Alias Names |
| 18 | OPC 10000-18 | HTTP 200 Published | 1.05.06 | 2025-10-22 | OPC-10000-18 – OPC Unified Architecture - Part 18: Role-Based Security |
| 19 | OPC 10000-19 | HTTP 200 Published | 1.05.03 | 2023-12-31 | OPC-10000-19 – OPC Unified Architecture - Part 19: Dictionary Reference |
| 20 | OPC 10000-20 | HTTP 200 Published | 1.05.06 | 2025-10-22 | OPC-10000-20 – OPC Unified Architecture - Part 20: File Transfer |
| 21 | OPC 10000-21 | HTTP 200 Published | 1.05.04 | 2024-10-15 | OPC-10000-21 – OPC Unified Architecture - Part 21: Device Onboarding |
| 22 | OPC 10000-22 | HTTP 200 Published | 1.05.04 | 2024-10-15 | OPC-10000-22 – OPC Unified Architecture - Part 22: Base Network Model |
| 23 | OPC 10000-23 | HTTP 200 Published | 1.05.02 | 2022-11-01 | OPC-10000-23 – OPC Unified Architecture - Part 23: Common ReferenceTypes |
| 24 | OPC 10000-24 | HTTP 200 Published | 1.05.02 | 2022-11-01 | OPC-10000-24 – OPC Unified Architecture - Part 24: Scheduler |
| 25 | OPC 10000-25 | HTTP 200 Published | 1.05.06 | 2025-10-22 | OPC-10000-25 – OPC Unified Architecture - Part 25: Object Serialization |
| 26 | OPC 10000-26 | HTTP 200 Published | 1.05.07 | 2026-04-15 | OPC-10000-26 – Part 26: LogObject - Part 26: LogObject Model |
| 27 | OPC 10000-27 | HTTP 404 Not Published | — | — | Not published in OPC 10000 core series (numbering jumps from Part 26 to Part 80 UAFX / Part 100 Devices) |
| 28 | OPC 10000-28 | HTTP 404 Not Published | — | — | Not published in OPC 10000 core series (numbering jumps from Part 26 to Part 80 UAFX / Part 100 Devices) |
| 29 | OPC 10000-29 | HTTP 404 Not Published | — | — | Not published in OPC 10000 core series (numbering jumps from Part 26 to Part 80 UAFX / Part 100 Devices) |
| 30 | OPC 10000-30 | HTTP 404 Not Published | — | — | Not published in OPC 10000 core series (numbering jumps from Part 26 to Part 80 UAFX / Part 100 Devices) |

## 3. Operational Network Observations & Negative Results

- **Public External Endpoints (`opcuaserver.com:4840`, `opcua.demo-this.com:51210`)**: TCP handshake succeeded via egress proxy, followed by application-layer `TimeoutError` on `HEL` response (`_recv_exact(8)`). Recorded as verified negative network result under sandbox egress constraints.
- **Local Loopback `127.0.0.1:4840` Wire Execution**: Completed full IEC 62541-6 handshake (`HEL`/`ACK`, `OPN`, `GetEndpoints`, `CreateSession`, `ActivateSession`, `Read`, `CloseSession`, `CLO`) over real TCP sockets serving parsed first-party Namespace 0 metadata, persisted to SQLite3 WAL, and verified via PCAP stream reassembly (`causal_ledger` valid across 44 SHA-256 hash-chained entries).

## 4. Full Specification Text & Technical Data Inventory (OPC 10000 Parts 1–26 + Parts 27–30 Negative Results)

Every published core specification (`OPC-10000-01` through `OPC-10000-26`) is included in full in both unmodified primary HTML (`spec/full_parts_html/`) and structured Markdown (`spec/full_parts_md/`), with all **3,735 clauses** indexed in `csv/opc_10000_parts_1_to_26_clauses_complete.csv` and all **4,534 normative tables** extracted in full to `spec/opc_10000_parts_1_to_26_all_tables.jsonl` and `db/opcua_4840_ground_truth.db`.

| Part | Document | Version | Date | Raw HTML (bytes) | Full Markdown (words) | Clauses | Normative Tables |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 01 | OPC 10000-1 | 1.05.06 | 2025-10-22 | 155,362 | 9,710 | 112 | 2 |
| 02 | OPC 10000-2 | 1.05.06 | 2025-10-22 | 409,567 | 28,019 | 192 | 10 |
| 03 | OPC 10000-3 | 1.05.06 | 2025-10-22 | 803,315 | 48,210 | 320 | 71 |
| 04 | OPC 10000-4 | 1.05.07 | 2026-04-15 | 1,455,267 | 88,683 | 393 | 289 |
| 05 | OPC 10000-5 | 1.05.06 | 2025-10-22 | 1,544,381 | 59,017 | 328 | 921 |
| 06 | OPC 10000-6 | 1.05.07 | 2026-04-15 | 739,063 | 46,612 | 254 | 132 |
| 07 | OPC 10000-7 | 1.05.02 | 2022-11-01 | 57,323 | 3,181 | 23 | 4 |
| 08 | OPC 10000-8 | 1.05.07 | 2026-04-15 | 434,408 | 27,476 | 134 | 186 |
| 09 | OPC 10000-9 | 1.05.06 | 2025-10-22 | 1,009,976 | 50,656 | 225 | 390 |
| 10 | OPC 10000-10 | 1.05.00 | 2021-10-15 | 219,762 | 11,397 | 68 | 64 |
| 11 | OPC 10000-11 | 1.05.04 | 2024-10-15 | 476,398 | 25,844 | 140 | 170 |
| 12 | OPC 10000-12 | 1.05.07 | 2026-04-15 | 1,097,867 | 53,845 | 258 | 465 |
| 13 | OPC 10000-13 | 1.05.07 | 2026-04-15 | 378,731 | 22,837 | 128 | 252 |
| 14 | OPC 10000-14 | 1.05.06 | 2025-10-22 | 2,383,410 | 102,703 | 402 | 683 |
| 15 | OPC 10000-15 | 1.05.04 | 2024-10-15 | 475,281 | 27,542 | 161 | 55 |
| 16 | OPC 10000-16 | 1.05.04 | 2024-10-15 | 203,503 | 9,161 | 46 | 69 |
| 17 | OPC 10000-17 | 1.05.07 | 2026-04-15 | 195,487 | 9,287 | 63 | 61 |
| 18 | OPC 10000-18 | 1.05.06 | 2025-10-22 | 194,341 | 8,909 | 36 | 103 |
| 19 | OPC 10000-19 | 1.05.03 | 2023-12-31 | 66,553 | 3,025 | 21 | 26 |
| 20 | OPC 10000-20 | 1.05.06 | 2025-10-22 | 180,314 | 6,994 | 30 | 95 |
| 21 | OPC 10000-21 | 1.05.04 | 2024-10-15 | 379,265 | 15,682 | 96 | 97 |
| 22 | OPC 10000-22 | 1.05.04 | 2024-10-15 | 354,572 | 14,341 | 83 | 174 |
| 23 | OPC 10000-23 | 1.05.02 | 2022-11-01 | 130,210 | 6,212 | 61 | 55 |
| 24 | OPC 10000-24 | 1.05.02 | 2022-11-01 | 173,576 | 9,269 | 61 | 93 |
| 25 | OPC 10000-25 | 1.05.06 | 2025-10-22 | 175,851 | 7,148 | 52 | 13 |
| 26 | OPC 10000-26 | 1.05.07 | 2026-04-15 | 170,468 | 8,367 | 48 | 54 |
| 27 | OPC 10000-27 | — | — | 0 | 0 | 0 | 0 (HTTP 404 Not Published) |
| 28 | OPC 10000-28 | — | — | 0 | 0 | 0 | 0 (HTTP 404 Not Published) |
| 29 | OPC 10000-29 | — | — | 0 | 0 | 0 | 0 (HTTP 404 Not Published) |
| 30 | OPC 10000-30 | — | — | 0 | 0 | 0 | 0 (HTTP 404 Not Published) |
