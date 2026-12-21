from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .cas import CASIntegrityError, MerkleNode, assert_cid, reassemble_shards, shard_payload
from .storage import LocalCASStore


def _http_json(url: str, method: str = "GET", body: Optional[Dict[str, Any]] = None, timeout: float = 3.0) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_bytes(url: str, timeout: float = 3.0) -> Tuple[bytes, Dict[str, str]]:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return resp.read(), headers


def _http_post_bytes(url: str, payload: bytes, headers: Dict[str, str], timeout: float = 3.0) -> Any:
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class _ReuseThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class P2PNode:
    """Decentralized, serverless local-first P2P CAS & Gossip node."""

    def __init__(
        self,
        store: LocalCASStore,
        host: str = "127.0.0.1",
        port: int = 0,
        extra_get_handler: Optional[Callable[[BaseHTTPRequestHandler, str], bool]] = None,
        extra_post_handler: Optional[Callable[[BaseHTTPRequestHandler, str, bytes], bool]] = None,
    ) -> None:
        self.store = store
        self.host = host
        self.port = port
        self._extra_get = extra_get_handler
        self._extra_post = extra_post_handler
        self._server: Optional[_ReuseThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.url: str = ""

    @property
    def node_id(self) -> str:
        return self.store.node_id

    def start(self) -> str:
        node_ref = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(self, code: int, obj: Any) -> None:
                raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _send_bytes(self, code: int, raw: bytes, extra_headers: Optional[Dict[str, str]] = None) -> None:
                self.send_response(code)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(raw)))
                if extra_headers:
                    for k, v in extra_headers.items():
                        self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                path = self.path.split("?", 1)[0]
                try:
                    if path == "/p2p/status":
                        st = node_ref.store.stats()
                        st["url"] = node_ref.url
                        st["peers"] = node_ref.store.list_peers()
                        st["block_cids"] = [b["cid"] for b in node_ref.store.list_blocks()]
                        self._send_json(200, st)
                        return

                    if path.startswith("/p2p/has/"):
                        cid = path[len("/p2p/has/") :]
                        self._send_json(200, {"cid": cid, "has": node_ref.store.has_block(cid)})
                        return

                    if path.startswith("/p2p/block/"):
                        cid = path[len("/p2p/block/") :]
                        blk = node_ref.store.get_raw_block(cid)
                        if blk is None:
                            self._send_json(404, {"error": f"Block {cid} not found"})
                            return
                        codec, kind, payload = blk
                        self._send_bytes(
                            200,
                            payload,
                            {"X-Block-Codec": codec, "X-Block-Kind": kind, "X-Block-Cid": cid},
                        )
                        return

                    if node_ref._extra_get and node_ref._extra_get(self, self.path):
                        return
                    self._send_json(404, {"error": f"Not found: {path}"})
                except Exception as exc:
                    self._send_json(500, {"error": str(exc)})

            def do_POST(self) -> None:
                path = self.path.split("?", 1)[0]
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length) if length > 0 else b""
                try:
                    if path == "/p2p/gossip":
                        msg = json.loads(raw_body.decode("utf-8"))
                        remote_id = str(msg["node_id"])
                        remote_url = str(msg["url"]).rstrip("/")
                        remote_vclock = dict(msg.get("vector_clock", {}))
                        remote_lamport = int(msg.get("lamport", 0))
                        if remote_id != node_ref.node_id and remote_url:
                            node_ref.store.register_peer(remote_id, remote_url, remote_vclock, status="active")
                        node_ref.store.tick_clock(remote_lamport=remote_lamport, remote_vclock=remote_vclock)
                        for p in msg.get("peers", []):
                            pid = str(p["peer_id"])
                            purl = str(p["url"]).rstrip("/")
                            if pid != node_ref.node_id and purl:
                                node_ref.store.register_peer(pid, purl, p.get("vector_clock", {}), status="active")
                        merged = node_ref.store.merge_crdt_pins(msg.get("pins", []))
                        lamport, vclock = node_ref.store.get_clocks()
                        self._send_json(
                            200,
                            {
                                "node_id": node_ref.node_id,
                                "url": node_ref.url,
                                "lamport": lamport,
                                "vector_clock": vclock,
                                "pins": node_ref.store.list_pins(include_tombstones=True),
                                "peers": node_ref.store.list_peers(),
                                "merged_pins": merged,
                            },
                        )
                        return

                    if path == "/p2p/push_block":
                        cid = self.headers.get("X-Block-Cid", "")
                        kind = self.headers.get("X-Block-Kind")
                        stored = node_ref.store.put_verified_block(cid, raw_body, kind=kind)
                        self._send_json(200, {"stored": stored, "bytes": len(raw_body)})
                        return

                    if node_ref._extra_post and node_ref._extra_post(self, self.path, raw_body):
                        return
                    self._send_json(404, {"error": f"Not found: {path}"})
                except CASIntegrityError as exc:
                    self._send_json(400, {"error": f"CAS integrity failure: {exc}"})
                except Exception as exc:
                    self._send_json(500, {"error": str(exc)})

        self._server = _ReuseThreadingHTTPServer((self.host, self.port), Handler)
        actual_port = self._server.server_address[1]
        self.port = actual_port
        self.url = f"http://{self.host}:{actual_port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def connect_peer(self, peer_url: str) -> Dict[str, Any]:
        """Connect to a seed peer via decentralized gossip (no central tracker)."""
        peer_url = peer_url.rstrip("/")
        status = _http_json(f"{peer_url}/p2p/status")
        pid = str(status["node_id"])
        if pid != self.node_id:
            self.store.register_peer(pid, peer_url, status.get("vector_clock", {}), status="active")
        return self._gossip_with_url(peer_url)

    def _gossip_with_url(self, peer_url: str) -> Dict[str, Any]:
        lamport, vclock = self.store.get_clocks()
        payload = {
            "node_id": self.node_id,
            "url": self.url,
            "lamport": lamport,
            "vector_clock": vclock,
            "pins": self.store.list_pins(include_tombstones=True),
            "peers": self.store.list_peers(),
        }
        reply = _http_json(f"{peer_url}/p2p/gossip", method="POST", body=payload)
        self.store.register_peer(
            str(reply["node_id"]),
            str(reply["url"]),
            reply.get("vector_clock", {}),
            status="active",
        )
        for p in reply.get("peers", []):
            if str(p["peer_id"]) != self.node_id:
                self.store.register_peer(
                    str(p["peer_id"]),
                    str(p["url"]),
                    p.get("vector_clock", {}),
                    status=str(p.get("status", "active")),
                )
        self.store.merge_crdt_pins(reply.get("pins", []))
        return reply

    def _active_peer_urls(self) -> List[str]:
        urls = []
        for p in self.store.list_peers():
            if p["peer_id"] != self.node_id and p["url"] != self.url:
                urls.append(p["url"])
        return urls

    def push_block_to_peer(self, peer_url: str, cid: str) -> bool:
        blk = self.store.get_raw_block(cid)
        if blk is None:
            raise KeyError(f"Local block {cid} missing")
        codec, kind, payload = blk
        _http_post_bytes(
            f"{peer_url.rstrip('/')}/p2p/push_block",
            payload,
            {"X-Block-Cid": cid, "X-Block-Kind": kind, "X-Block-Codec": codec},
        )
        return True

    def replicate_dag_to_peers(self, root_cid: str) -> Dict[str, Any]:
        """Traverse local Merkle-DAG reachable from root_cid and push all blocks to active peers."""
        visited: Set[str] = set()
        queue = deque([root_cid])
        dag_cids: List[str] = []
        while queue:
            cid = queue.popleft()
            if cid in visited:
                continue
            visited.add(cid)
            if not self.store.has_block(cid):
                continue
            dag_cids.append(cid)
            blk = self.store.get_raw_block(cid)
            if blk and blk[0] == "dag-json":
                node = MerkleNode.from_payload(blk[2], expected_cid=cid)
                for child in node.links:
                    if child not in visited:
                        queue.append(child)

        replicated_to: List[str] = []
        failed_peers: List[str] = []
        for peer in self.store.list_peers():
            if peer["peer_id"] == self.node_id:
                continue
            purl = peer["url"]
            try:
                for cid in dag_cids:
                    self.push_block_to_peer(purl, cid)
                self._gossip_with_url(purl)
                replicated_to.append(peer["peer_id"])
            except Exception:
                self.store.register_peer(peer["peer_id"], purl, peer["vector_clock"], status="unreachable")
                failed_peers.append(peer["peer_id"])
        self.store.append_event(
            "P2P_REPLICATE_DAG",
            root_cid,
            {"blocks": len(dag_cids), "replicated_to": replicated_to, "failed": failed_peers},
        )
        return {
            "root_cid": root_cid,
            "blocks_pushed": len(dag_cids),
            "replicated_to": replicated_to,
            "failed_peers": failed_peers,
        }

    def distribute_sharded_block(
        self,
        raw_bytes: bytes,
        chunk_size: int = 256,
        replicas_per_chunk: int = 2,
        original_codec: str = "dag-json",
    ) -> Dict[str, Any]:
        """
        Split a block into content-addressed chunks + ShardManifest and distribute
        fragments across connected peers (without requiring every peer to hold every chunk).
        """
        manifest, chunks = shard_payload(raw_bytes, chunk_size=chunk_size, original_codec=original_codec)
        manifest_cid = self.store.put_node(manifest)
        peers = [p for p in self.store.list_peers() if p["peer_id"] != self.node_id and p["status"] == "active"]
        if not peers:
            for cid, cbytes in chunks:
                self.store.put_verified_block(cid, cbytes, kind="raw_chunk")
            return {
                "manifest_cid": manifest_cid,
                "whole_cid": manifest.body["whole_cid"],
                "chunk_count": len(chunks),
                "placement": {c[0]: [self.node_id] for c in chunks},
            }

        placement: Dict[str, List[str]] = {}
        for idx, (chunk_cid, chunk_bytes) in enumerate(chunks):
            assigned: List[str] = []
            for offset in range(min(len(peers), max(1, replicas_per_chunk))):
                peer = peers[(idx + offset) % len(peers)]
                try:
                    _http_post_bytes(
                        f"{peer['url']}/p2p/push_block",
                        chunk_bytes,
                        {"X-Block-Cid": chunk_cid, "X-Block-Kind": "raw_chunk", "X-Block-Codec": "raw"},
                    )
                    assigned.append(peer["peer_id"])
                except Exception:
                    pass
            if not assigned:
                self.store.put_verified_block(chunk_cid, chunk_bytes, kind="raw_chunk")
                assigned.append(self.node_id)
            placement[chunk_cid] = assigned

        manifest_bytes = manifest.to_payload()
        for peer in peers:
            try:
                _http_post_bytes(
                    f"{peer['url']}/p2p/push_block",
                    manifest_bytes,
                    {"X-Block-Cid": manifest_cid, "X-Block-Kind": "shard_manifest", "X-Block-Codec": "dag-json"},
                )
            except Exception:
                pass

        return {
            "manifest_cid": manifest_cid,
            "whole_cid": manifest.body["whole_cid"],
            "chunk_count": len(chunks),
            "placement": placement,
        }

    def fetch_block_from_peers(self, cid: str) -> bytes:
        """Locate and verify a missing CID across surviving peers with automatic failover."""
        existing = self.store.get_raw_block(cid)
        if existing is not None:
            return existing[2]

        peers = [p for p in self.store.list_peers() if p["peer_id"] != self.node_id]
        errors: List[str] = []
        for peer in peers:
            purl = peer["url"]
            try:
                has_resp = _http_json(f"{purl}/p2p/has/{cid}", timeout=2.0)
                if not has_resp.get("has"):
                    continue
                raw_bytes, headers = _http_bytes(f"{purl}/p2p/block/{cid}", timeout=3.0)
                assert_cid(cid, raw_bytes)
                self.store.put_verified_block(cid, raw_bytes, kind=headers.get("x-block-kind"))
                self.store.register_peer(peer["peer_id"], purl, peer["vector_clock"], status="active")
                return raw_bytes
            except Exception as exc:
                errors.append(f"{peer['peer_id']}: {exc}")
                self.store.register_peer(peer["peer_id"], purl, peer["vector_clock"], status="unreachable")
        raise RuntimeError(f"Failed to retrieve verified block {cid} from any surviving peer ({errors})")

    def fetch_dag_from_peers(self, root_cid: str) -> Dict[str, Any]:
        """BFS-fetch an entire Merkle-DAG from surviving peers, verifying every node cryptographically."""
        queue = deque([root_cid])
        visited: Set[str] = set()
        fetched = 0
        while queue:
            cid = queue.popleft()
            if cid in visited:
                continue
            visited.add(cid)
            was_local = self.store.has_block(cid)
            payload = self.fetch_block_from_peers(cid)
            if not was_local:
                fetched += 1
            blk = self.store.get_raw_block(cid)
            if blk and blk[0] == "dag-json":
                node = MerkleNode.from_payload(payload, expected_cid=cid)
                for child in node.links:
                    if child not in visited:
                        queue.append(child)
        self.store.append_event(
            "P2P_FETCH_DAG",
            root_cid,
            {"total_dag_blocks": len(visited), "newly_fetched": fetched},
        )
        return {"root_cid": root_cid, "total_dag_blocks": len(visited), "newly_fetched": fetched}

    def reconstruct_sharded_payload(self, manifest_cid: str) -> bytes:
        """Fetch ShardManifest + fragments from surviving peers, reassemble and verify whole hash."""
        self.fetch_dag_from_peers(manifest_cid)
        manifest = self.store.get_node(manifest_cid)
        if manifest is None:
            raise KeyError(f"Manifest {manifest_cid} missing")
        chunk_lookup: Dict[str, bytes] = {}
        for chunk_cid in manifest.body["chunk_cids"]:
            chunk_lookup[chunk_cid] = self.fetch_block_from_peers(chunk_cid)
        reassembled = reassemble_shards(manifest, chunk_lookup)
        self.store.put_verified_block(manifest.body["whole_cid"], reassembled)
        return reassembled

    def sync_with_mesh(self) -> Dict[str, Any]:
        """Run decentralized anti-entropy: gossip clocks/pins, then pull missing Merkle-DAGs."""
        gossiped = 0
        unreachable: List[str] = []
        for peer in list(self.store.list_peers()):
            if peer["peer_id"] == self.node_id:
                continue
            try:
                self._gossip_with_url(peer["url"])
                gossiped += 1
            except Exception:
                self.store.register_peer(peer["peer_id"], peer["url"], peer["vector_clock"], status="unreachable")
                unreachable.append(peer["peer_id"])

        pulled_roots: List[Dict[str, Any]] = []
        failed_roots: List[Dict[str, str]] = []
        for pin in self.store.list_pins():
            try:
                res = self.fetch_dag_from_peers(pin["cid"])
                pulled_roots.append(res)
            except Exception as exc:
                failed_roots.append({"cid": pin["cid"], "error": str(exc)})

        return {
            "node_id": self.node_id,
            "gossiped_peers": gossiped,
            "unreachable_peers": unreachable,
            "synced_roots": pulled_roots,
            "failed_roots": failed_roots,
        }
