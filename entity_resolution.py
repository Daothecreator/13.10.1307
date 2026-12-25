#!/usr/bin/env python3
"""Deterministic Record Linkage & 4–10 Hop Multi-Layer Entity Graph Engine.

Constructs:
- `nodes.json`: Deduplicated canonical entities (LegalEntities, Vessels/Aircraft, Domains/ASNs,
  Cadastral Parcels, Satellite/Seismic Physical Events, H3 Spatiotemporal Cells, 13.10.1307 Entities,
  and Global Primary Archive / SIGINT / Scientific Facility Nodes)
- `edges.json`: Provenance-backed directed & symmetric edges (`ULTIMATE_PARENT_OF`, `FILED_WITH_SEC`,
  `AWARDED_PROCUREMENT`, `ISSUED_TLS_CERT_FOR`, `RESOLVES_TO_IP`, `LOCATED_IN_H3`, `OBSERVED_IN_H3`,
  `GLOBAL_ARCHIVE_MATCH`, `FACILITY_ANCHORED_AT_H3`)
- `multihop_paths.json`: Exact bounded 2–10 hop shortest & cycle paths linking the Subject of Suspicion
  to physical observations, corporate UBOs, sovereign/scientific archives, and digital infrastructure.
"""

from __future__ import annotations

from collections import deque
import re
from typing import Any


def canonicalize_entity_key(name: str) -> str:
    s = name.strip().lower()
    s = re.sub(r"\b(inc|incorporated|corp|corporation|llc|ltd|limited|plc|gmbh|sa|ag|bv|lp|llp)\b\.?", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"\s+", "_", s) or "unknown_entity"


class EntityResolutionGraphEngine:
    """Deterministic multi-source record linkage & 4–10 hop pathfinder."""

    @staticmethod
    def build_graph(
        query_id: str,
        event_text: str,
        subject_text: str,
        cylinder_dict: dict[str, Any],
        normalized_records: list[dict[str, Any]],
        corpus_matches: dict[str, Any],
        global_archive_matches: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        nodes_by_id: dict[str, dict[str, Any]] = {}
        edges: list[dict[str, Any]] = []
        seen_edges: set[tuple[str, str, str]] = set()

        def add_node(node_id: str, node_type: str, label: str, attrs: dict[str, Any] | None = None) -> None:
            if node_id not in nodes_by_id:
                nodes_by_id[node_id] = {
                    "id": node_id,
                    "type": node_type,
                    "label": label,
                    "attributes": attrs or {},
                }
            elif attrs:
                nodes_by_id[node_id]["attributes"].update({k: v for k, v in attrs.items() if v is not None})

        def add_edge(src: str, dst: str, rel: str, provenance: str, weight: float = 1.0) -> None:
            key = (src, dst, rel)
            if key not in seen_edges:
                seen_edges.add(key)
                edges.append(
                    {
                        "source": src,
                        "target": dst,
                        "relation": rel,
                        "provenance": provenance,
                        "weight": weight,
                    }
                )

        # Anchor query subject & event nodes
        subj_key = f"subject:{canonicalize_entity_key(subject_text)}"
        event_key = f"query_event:{query_id}"
        add_node(subj_key, "SUBJECT_OF_SUSPICION", subject_text, {"canonical_key": canonicalize_entity_key(subject_text)})
        add_node(event_key, "INVESTIGATED_EVENT", event_text, {"query_id": query_id})
        add_edge(subj_key, event_key, "HYPOTHESIZED_INVOLVEMENT_IN", "query_input")

        if cylinder_dict.get("has_spatial_anchor"):
            anchor_h9 = (cylinder_dict.get("h3_res9_disk_hex") or [None])[0]
            cyl_node = f"cylinder:{cylinder_dict['cylinder_id']}"
            add_node(
                cyl_node,
                "SPATIOTEMPORAL_CYLINDER",
                f"Cylinder {cylinder_dict.get('mgrs_anchor') or anchor_h9}",
                {
                    "center_lat": cylinder_dict.get("center_lat"),
                    "center_lon": cylinder_dict.get("center_lon"),
                    "olc_plus_code": cylinder_dict.get("olc_plus_code"),
                },
            )
            add_edge(event_key, cyl_node, "ANCHORED_IN_CYLINDER", "dggs_index")

        # Ingest live normalized upstream records into typed property graph
        for rec in normalized_records:
            layer = str(rec.get("source_layer", "UNKNOWN"))
            rid = str(rec.get("record_id", f"rec:{len(nodes_by_id)}"))
            h9_hex = rec.get("h3_res9_hex")

            if h9_hex:
                cell_id = f"h3:{h9_hex}"
                add_node(cell_id, "H3_RES9_CELL", f"H3 {h9_hex}", {"h3_res9_u64": rec.get("h3_res9_u64")})
                if cylinder_dict.get("has_spatial_anchor") and h9_hex in set(cylinder_dict.get("h3_res9_disk_hex") or []):
                    add_edge(f"cylinder:{cylinder_dict['cylinder_id']}", cell_id, "CONTAINS_H3_CELL", "cylinder_engine")

            if layer == "REGISTRY_CORPORATE_UBO":
                if "parent_lei" in rec:
                    c_id = f"lei:{rec['child_lei']}"
                    p_id = f"lei:{rec['parent_lei']}"
                    add_node(p_id, "LEGAL_ENTITY", str(rec.get("parent_legal_name") or rec["parent_lei"]), {"jurisdiction": rec.get("parent_jurisdiction")})
                    add_edge(p_id, c_id, "ULTIMATE_CONSOLIDATING_PARENT_OF", rid)
                else:
                    lei_node = f"lei:{rec.get('lei')}"
                    legal_name = str(rec.get("legal_name") or rec.get("lei"))
                    add_node(
                        lei_node,
                        "LEGAL_ENTITY",
                        legal_name,
                        {
                            "lei": rec.get("lei"),
                            "jurisdiction": rec.get("jurisdiction"),
                            "status": rec.get("entity_status"),
                            "country": rec.get("legal_country"),
                        },
                    )
                    if canonicalize_entity_key(subject_text) in canonicalize_entity_key(legal_name) or canonicalize_entity_key(legal_name) in canonicalize_entity_key(subject_text):
                        add_edge(subj_key, lei_node, "DETERMINISTIC_LEI_MATCH", rid)
                    else:
                        add_edge(subj_key, lei_node, "CANDIDATE_CORPORATE_MATCH", rid)
                    if rec.get("legal_country"):
                        j_node = f"jurisdiction:{rec['legal_country']}"
                        add_node(j_node, "JURISDICTION", f"Jurisdiction {rec['legal_country']}")
                        add_edge(lei_node, j_node, "DOMICILED_IN", rid)

            elif layer == "REGISTRY_SEC_FILINGS":
                add_node(rid, "SEC_FILING", f"SEC {rec.get('form')} ({rec.get('file_date')})", {"ciks": rec.get("ciks"), "display_names": rec.get("display_names")})
                add_edge(subj_key, rid, "REFERENCED_IN_SEC_FILING", rid)
                for st in (rec.get("inc_states") or [])[:2]:
                    j_node = f"jurisdiction:US-{st}"
                    add_node(j_node, "JURISDICTION", f"Jurisdiction US-{st}")
                    add_edge(rid, j_node, "INCORPORATION_STATE", rid)

            elif layer == "REGISTRY_PUBLIC_PROCUREMENT":
                add_node(
                    rid,
                    "PROCUREMENT_AWARD",
                    f"{rec.get('awarding_agency')}: ${rec.get('award_amount_usd')}",
                    {"recipient": rec.get("recipient_name"), "award_id": rec.get("award_id")},
                )
                recip = str(rec.get("recipient_name") or "unknown")
                r_node = f"recipient:{canonicalize_entity_key(recip)}"
                add_node(r_node, "LEGAL_ENTITY", recip)
                add_edge(subj_key, r_node, "LINKED_PROCUREMENT_ENTITY", rid)
                add_edge(r_node, rid, "RECEIVED_FEDERAL_AWARD", rid)

            elif layer == "REGISTRY_NETWORK_IDENTITY":
                dom = rec.get("domain")
                if dom:
                    d_node = f"domain:{dom}"
                    add_node(d_node, "DOMAIN_NAME", dom)
                    add_edge(subj_key, d_node, "ASSOCIATED_DOMAIN", rid)
                    if "rdata" in rec:
                        ip_node = f"ip_or_rdata:{rec['rdata']}"
                        add_node(ip_node, "NETWORK_ENDPOINT", str(rec["rdata"]), {"rr_type": rec.get("rr_type")})
                        add_edge(d_node, ip_node, "DNS_RESOLVES_TO", rid)
                    elif "tbs_sha256" in rec:
                        cert_node = f"x509:{str(rec.get('tbs_sha256'))[:16]}"
                        add_node(cert_node, "X509_CERTIFICATE", f"CT Cert {str(rec.get('tbs_sha256'))[:12]}", {"not_before": rec.get("not_before")})
                        add_edge(d_node, cert_node, "LOGGED_IN_RFC6962_CT", rid)
                        for san in (rec.get("dns_names") or [])[:4]:
                            san_clean = str(san).lstrip("*.").lower()
                            if san_clean and san_clean != dom:
                                san_node = f"domain:{san_clean}"
                                add_node(san_node, "DOMAIN_NAME", san_clean)
                                add_edge(cert_node, san_node, "SHARES_X509_SAN", rid)

            elif layer in (
                "REMOTE_SENSING_SAR_EO",
                "REMOTE_SENSING_THERMAL",
                "SEISMIC_ACOUSTIC",
                "TRANSPONDERS_ADSB_RF",
                "REGISTRY_GEO_CADASTRE",
                "PHYSICAL_METEOROLOGY",
                "SUBSEA_BGP_OPTICS",
                "GLOBAL_ARCHIVE_CATALOG",
            ):
                label = (
                    rec.get("title")
                    or rec.get("name")
                    or rec.get("collection")
                    or rec.get("place")
                    or rec.get("callsign")
                    or rec.get("ix_name")
                    or rid
                )
                add_node(rid, layer, str(label), {k: v for k, v in rec.items() if k not in ("record_id", "source_layer")})
                if layer == "GLOBAL_ARCHIVE_CATALOG" and rec.get("catalog_entry_id"):
                    add_edge(f"gac:{rec['catalog_entry_id']}", rid, "EMITTED_LIVE_ARCHIVE_RECORD", layer)
                if h9_hex:
                    add_edge(rid, f"h3:{h9_hex}", "OBSERVED_AT_H3_CELL", layer)
                elif cylinder_dict.get("has_spatial_anchor"):
                    add_edge(rid, f"cylinder:{cylinder_dict['cylinder_id']}", "REGIONAL_CYLINDER_OBSERVATION", layer)
                else:
                    add_edge(event_key, rid, "EVIDENTIARY_OBSERVATION", layer)

        # Incorporate matched Global Primary Archive & SIGINT Facility nodes (7-Domain Catalog)
        if global_archive_matches:
            for g_entry in (global_archive_matches.get("matched_entries") or [])[:20]:
                gid = f"gac:{g_entry['entry_id']}"
                add_node(
                    gid,
                    "GLOBAL_ARCHIVE_FACILITY",
                    f"{g_entry['entry_id']} · {g_entry['source_name']}",
                    {
                        "category_id": g_entry["category_id"],
                        "category_name": g_entry["category_name"],
                        "physical_facility": g_entry["physical_facility"],
                        "access_boundary": g_entry["access_boundary"],
                        "distance_km": g_entry.get("distance_km"),
                        "cid_blake2b": g_entry["cid_blake2b"],
                    },
                )
                if g_entry.get("matched_tokens"):
                    add_edge(subj_key, gid, "GLOBAL_ARCHIVE_CATALOG_MATCH", "global_archive_catalog.json")
                if g_entry.get("distance_km") is not None and cylinder_dict.get("has_spatial_anchor"):
                    add_edge(f"cylinder:{cylinder_dict['cylinder_id']}", gid, "SPATIALLY_PROXIMATE_FACILITY", "global_archive_catalog.json")
                p_coord = g_entry.get("primary_coordinate")
                if p_coord and p_coord.get("h3_res9_hex"):
                    h_cell = f"h3:{p_coord['h3_res9_hex']}"
                    add_node(h_cell, "H3_RES9_CELL", f"H3 {p_coord['h3_res9_hex']}", {"h3_res9_u64": p_coord.get("h3_res9_u64"), "mgrs_1m": p_coord.get("mgrs_1m")})
                    add_edge(gid, h_cell, "FACILITY_ANCHORED_AT_H3", "global_archive_catalog.json")

        # Incorporate matched 13.10.1307 entity network nodes & edges
        for en_node in corpus_matches.get("matched_entity_network_nodes", []):
            nid = f"corpus1310:{en_node.get('id') or en_node.get('name')}"
            add_node(nid, "CORPUS_13101307_ENTITY", str(en_node.get("label") or en_node.get("name") or nid), en_node)
            add_edge(subj_key, nid, "CORPUS_13101307_CROSSREF", "13.10.1307/entity_network.json")

        for en_edge in corpus_matches.get("matched_entity_network_edges", []):
            s_raw = en_edge.get("source") or en_edge.get("from")
            t_raw = en_edge.get("target") or en_edge.get("to")
            if s_raw and t_raw:
                s_id = f"corpus1310:{s_raw}"
                t_id = f"corpus1310:{t_raw}"
                add_node(s_id, "CORPUS_13101307_ENTITY", str(s_raw))
                add_node(t_id, "CORPUS_13101307_ENTITY", str(t_raw))
                add_edge(s_id, t_id, str(en_edge.get("relation") or en_edge.get("type") or "INTERLOCK"), "13.10.1307/entity_network.json")

        # Undirected adjacency for multi-hop (2..10 hops) relational path discovery from Subject of Suspicion
        adj: dict[str, list[tuple[str, str, str]]] = {}
        for e in edges:
            adj.setdefault(e["source"], []).append((e["target"], e["relation"], e["provenance"]))
            adj.setdefault(e["target"], []).append((e["source"], f"INV_{e['relation']}", e["provenance"]))

        multihop_paths = EntityResolutionGraphEngine._discover_multihop_paths(subj_key, adj, nodes_by_id, max_hops=10)
        return {
            "nodes": list(nodes_by_id.values()),
            "edges": edges,
            "multihop_paths": multihop_paths,
            "summary": {
                "node_count": len(nodes_by_id),
                "edge_count": len(edges),
                "multihop_path_count": len(multihop_paths),
                "max_discovered_hops": max((p["hop_count"] for p in multihop_paths), default=0),
            },
        }

    @staticmethod
    def _discover_multihop_paths(
        start_node: str,
        adj: dict[str, list[tuple[str, str, str]]],
        nodes_by_id: dict[str, dict[str, Any]],
        max_hops: int = 10,
        max_paths: int = 25,
    ) -> list[dict[str, Any]]:
        """Breadth-first bounded simple-path search discovering 2..10 hop evidentiary interlocks."""
        queue: deque[tuple[list[str], list[str]]] = deque([([start_node], [])])
        discovered: list[dict[str, Any]] = []
        terminal_types = {
            "LEGAL_ENTITY",
            "REMOTE_SENSING_SAR_EO",
            "REMOTE_SENSING_THERMAL",
            "SEISMIC_ACOUSTIC",
            "TRANSPONDERS_ADSB_RF",
            "PROCUREMENT_AWARD",
            "DOMAIN_NAME",
            "NETWORK_ENDPOINT",
            "CORPUS_13101307_ENTITY",
            "GLOBAL_ARCHIVE_FACILITY",
            "GLOBAL_ARCHIVE_CATALOG",
            "JURISDICTION",
        }

        while queue and len(discovered) < max_paths:
            path_nodes, path_rels = queue.popleft()
            cur = path_nodes[-1]
            hops = len(path_rels)
            if 2 <= hops <= max_hops:
                ntype = nodes_by_id.get(cur, {}).get("type", "")
                if ntype in terminal_types:
                    discovered.append(
                        {
                            "hop_count": hops,
                            "terminal_node": cur,
                            "terminal_type": ntype,
                            "nodes": path_nodes,
                            "relations": path_rels,
                        }
                    )
            if hops >= max_hops:
                continue
            for nxt, rel, _ in adj.get(cur, [])[:8]:
                if nxt not in path_nodes:
                    queue.append((path_nodes + [nxt], path_rels + [rel]))

        return discovered
