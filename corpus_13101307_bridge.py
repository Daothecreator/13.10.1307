#!/usr/bin/env python3
"""13.10.1307 Forensic Audit Ontology & Causal Knowledge Graph Bridge.

Integrates the pre-indexed corpus from `13.10.1307`:
- `data/13101307/CAUSAL_GRAPH.json` (3,338 nodes, 3,201 edges)
- `data/13101307/entity_network.json` (42 curated institutional nodes, 37 verified edges)
- `data/13101307/forensic_audit_dimensions.md` (12 multi-entity forensic dimensions + Dead-End honesty rules)
- `substrates/corpora/zafla_wp_2026_1130_rev1_272.json` (272 ZAFLA-WP-2026-1130-REV1 formal definitions)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


class Corpus13101307Bridge:
    """Deterministic cross-referencer against the 13.10.1307 forensic graph & 12 audit dimensions."""

    # Explicit Verified Dead-Ends documented in Dim 06 of 13.10.1307 (anti-hallucination standard)
    VERIFIED_DEAD_ENDS = {
        "iixxmmxxi llc": "Dim 06 Verified Dead-End: Connecticut USPTO patent-holding LLC (US 11,702,211, inventor pseudonym 'Aidan Panthera'); zero verified operational or cross-entity coordination beyond unverified directory listing.",
        "aidan panthera": "Dim 06 Verified Dead-End: Pseudonymous inventor on US 11,702,211 assigned to IIXXMMXXI LLC; zero independent civil/corporate records.",
        "aidan fitzgerald ltd": "Dim 06/12 Verified Non-Connection: UK Companies House #08429548 legitimate medical practice; strictly unrelated to defense/aerospace or IIXXMMXXI LLC.",
    }

    def __init__(self, engine_root: Path):
        self.engine_root = engine_root
        self.data_dir = engine_root / "data" / "13101307"
        self.causal_graph_path = self.data_dir / "CAUSAL_GRAPH.json"
        self.entity_net_path = self.data_dir / "entity_network.json"
        self.dimensions_path = self.data_dir / "forensic_audit_dimensions.md"
        self.zafla_272_path = engine_root.parent / "substrates" / "corpora" / "zafla_wp_2026_1130_rev1_272.json"

        self._cg_nodes: list[dict[str, Any]] = []
        self._cg_edges: list[dict[str, Any]] = []
        self._en_nodes: list[dict[str, Any]] = []
        self._en_edges: list[dict[str, Any]] = []
        self._dimensions: list[dict[str, str]] = []
        self._zafla_defs: list[dict[str, Any]] = []
        self._loaded = False

    def ensure_loaded(self) -> None:
        if self._loaded:
            return
        if self.causal_graph_path.exists():
            cg = json.loads(self.causal_graph_path.read_text(encoding="utf-8"))
            self._cg_nodes = cg.get("nodes") or []
            self._cg_edges = cg.get("edges") or []
        if self.entity_net_path.exists():
            en = json.loads(self.entity_net_path.read_text(encoding="utf-8"))
            self._en_nodes = en.get("nodes") or []
            self._en_edges = en.get("edges") or []
        if self.dimensions_path.exists():
            self._dimensions = self._parse_dimensions(self.dimensions_path.read_text(encoding="utf-8"))
        if self.zafla_272_path.exists():
            zdoc = json.loads(self.zafla_272_path.read_text(encoding="utf-8"))
            self._zafla_defs = zdoc.get("definitions") or []
        self._loaded = True

    @staticmethod
    def _parse_dimensions(md_text: str) -> list[dict[str, str]]:
        dims: list[dict[str, str]] = []
        blocks = re.split(r"(?=^### Dim \d+)", md_text, flags=re.MULTILINE)
        for blk in blocks:
            blk = blk.strip()
            if not blk.startswith("### Dim "):
                continue
            lines = blk.splitlines()
            header = lines[0].replace("### ", "").strip()
            dims.append({"dimension": header, "summary": " ".join(ln.strip() for ln in lines[1:] if ln.strip())[:600]})
        return dims

    def cross_reference(self, event_text: str, subject_text: str, identifiers: list[str] | None = None) -> dict[str, Any]:
        self.ensure_loaded()
        combined = f"{event_text} {subject_text} {' '.join(identifiers or [])}".lower()
        tokens = {
            tok
            for tok in re.findall(r"[a-z0-9_.\-]{4,}", combined)
            if tok not in {"with", "from", "that", "this", "into", "over", "near", "between", "audit", "event", "entity"}
        }

        dead_end_alerts: list[str] = []
        for phrase, explanation in self.VERIFIED_DEAD_ENDS.items():
            if phrase in combined:
                dead_end_alerts.append(explanation)

        matched_en_nodes: list[dict[str, Any]] = []
        matched_en_ids: set[str] = set()
        for node in self._en_nodes:
            blob = json.dumps(node, ensure_ascii=False).lower()
            if any(tok in blob for tok in tokens):
                matched_en_nodes.append(node)
                nid = str(node.get("id") or node.get("name") or "")
                if nid:
                    matched_en_ids.add(nid)

        matched_en_edges = [
            edge
            for edge in self._en_edges
            if str(edge.get("source") or edge.get("from") or "") in matched_en_ids
            or str(edge.get("target") or edge.get("to") or "") in matched_en_ids
        ]

        matched_cg_nodes: list[dict[str, Any]] = []
        matched_cg_ids: set[str] = set()
        if tokens:
            for node in self._cg_nodes:
                label = str(node.get("label") or node.get("id") or node.get("title") or "").lower()
                ntype = str(node.get("type") or "").lower()
                score = sum(1 for tok in tokens if tok in label or tok in ntype)
                if score > 0:
                    matched_cg_nodes.append({**node, "_match_tokens": score})
                    matched_cg_ids.add(str(node.get("id", "")))
                    if len(matched_cg_nodes) >= 25:
                        break

        matched_cg_edges: list[dict[str, Any]] = []
        if matched_cg_ids:
            for edge in self._cg_edges:
                s = str(edge.get("source") or edge.get("from") or "")
                t = str(edge.get("target") or edge.get("to") or "")
                if s in matched_cg_ids or t in matched_cg_ids:
                    matched_cg_edges.append(edge)
                    if len(matched_cg_edges) >= 40:
                        break

        matched_dims = [
            d for d in self._dimensions if any(tok in d["dimension"].lower() or tok in d["summary"].lower() for tok in tokens)
        ]
        if not matched_dims and self._dimensions:
            # Always attach Dim 12 (Cross-Entity Linkage & Network Mapping) as structural audit baseline
            matched_dims = [self._dimensions[-1]]

        matched_zafla = [
            {"id": d.get("id"), "term": d.get("term"), "cluster_id": d.get("cluster_id")}
            for d in self._zafla_defs
            if any(tok in str(d.get("term", "")).lower() for tok in tokens)
        ][:12]

        return {
            "corpus_inventory": {
                "causal_graph_total_nodes": len(self._cg_nodes),
                "causal_graph_total_edges": len(self._cg_edges),
                "entity_network_total_nodes": len(self._en_nodes),
                "entity_network_total_edges": len(self._en_edges),
                "audit_dimensions_count": len(self._dimensions),
                "zafla_definitions_count": len(self._zafla_defs),
            },
            "verified_dead_end_flags": dead_end_alerts,
            "matched_entity_network_nodes": matched_en_nodes[:20],
            "matched_entity_network_edges": matched_en_edges[:30],
            "matched_causal_graph_nodes": matched_cg_nodes[:25],
            "matched_causal_graph_edges": matched_cg_edges[:40],
            "applicable_audit_dimensions": matched_dims[:6],
            "matched_zafla_definitions": matched_zafla,
        }
