#!/usr/bin/env python3
"""Global Primary Archive, Facility & Public API Catalog Connector.

Indexes all 7 institutional domains (136 entries) from `data/global_archive_catalog.json`:
- Deterministic keyword/entity matching + spatial H3/haversine proximity matching.
- Strict Runtime Boundary Honesty:
  * Air-gapped / sovereign / physical-vault entries are NEVER probed or simulated;
    they emit `BOUNDARY_AIR_GAPPED_OR_PHYSICAL` with any verified public FOIA/catalog URLs.
  * Public REST APIs (`PUBLIC_API`) execute real `BaseRealConnector.http_fetch` calls
    with verbatim raw-byte capture, emitting `UPSTREAM_ERROR` when unreachable.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from core.spatiotemporal.cylinder_engine import SpatiotemporalCylinder, haversine_distance_m
from ingest.base_connector import BaseRealConnector, RawCaptureRecord, STATUS_OK_DATA, STATUS_OK_EMPTY

STATUS_BOUNDARY_AIR_GAPPED = "BOUNDARY_AIR_GAPPED_OR_PHYSICAL"


class GlobalArchivesCatalogConnector(BaseRealConnector):
    """Cross-references queries against the 7-category Global Primary Archive Catalog."""

    def __init__(self, engine_root: Path):
        self.catalog_path = engine_root / "data" / "global_archive_catalog.json"
        self._catalog: dict[str, Any] | None = None

    def load_catalog(self) -> dict[str, Any]:
        if self._catalog is None:
            self._catalog = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        return self._catalog

    def query_catalog(
        self,
        event: str,
        subject: str,
        identifiers: dict[str, list[str]] | None = None,
        cylinder: SpatiotemporalCylinder | None = None,
        radius_km: float = 250.0,
        probe_public_apis: bool = False,
        max_live_probes: int = 2,
    ) -> dict[str, Any]:
        cat = self.load_catalog()
        tokens = {
            t.lower()
            for t in re.findall(r"[A-Za-z0-9]{3,}", f"{event} {subject} " + " ".join((identifiers or {}).get("raw_tokens", [])))
            if t.lower() not in {"the", "and", "for", "with", "audit", "from", "that", "this", "data", "archive", "system"}
        }

        matched_entries: list[dict[str, Any]] = []
        spatial_matches: list[dict[str, Any]] = []
        boundary_notes: list[dict[str, Any]] = []
        live_captures: list[RawCaptureRecord] = []

        for entry in cat.get("entries", []):
            haystack = (
                f"{entry['source_name']} {entry['physical_facility']} "
                f"{entry['network_fabric_or_path']} {entry['technical_architecture']} {entry['category_name']}"
            ).lower()
            hit_tokens = sorted(t for t in tokens if t in haystack)

            min_dist_km: float | None = None
            if cylinder is not None and cylinder.has_spatial_anchor and cylinder.center_lat is not None and cylinder.center_lon is not None:
                for c in entry.get("coordinates", []):
                    d_km = haversine_distance_m(cylinder.center_lat, cylinder.center_lon, c["lat"], c["lon"]) / 1000.0
                    if min_dist_km is None or d_km < min_dist_km:
                        min_dist_km = round(d_km, 3)

            is_spatial = min_dist_km is not None and min_dist_km <= radius_km
            if hit_tokens or is_spatial:
                match_rec = {
                    "entry_id": entry["entry_id"],
                    "category_id": entry["category_id"],
                    "category_name": entry["category_name"],
                    "source_name": entry["source_name"],
                    "physical_facility": entry["physical_facility"],
                    "access_boundary": entry["access_boundary"],
                    "public_urls": entry["public_urls"],
                    "matched_tokens": hit_tokens,
                    "distance_km": min_dist_km,
                    "cid_blake2b": entry["cid_blake2b"],
                }
                matched_entries.append(match_rec)
                if is_spatial:
                    spatial_matches.append(match_rec)
                if entry["access_boundary"] in {"AIR_GAPPED_OFFLINE_ONLY", "PHYSICAL_VAULT_ONLY"}:
                    boundary_notes.append(
                        {
                            "entry_id": entry["entry_id"],
                            "source_name": entry["source_name"],
                            "status": STATUS_BOUNDARY_AIR_GAPPED,
                            "reason": "Sovereign air-gapped or physical-only vault; zero network probing or simulation permitted.",
                            "public_counterpart_urls": entry["public_urls"],
                        }
                    )

        # Optional real HTTP probes strictly on matched PUBLIC_API endpoints
        if probe_public_apis:
            probed = 0
            for m in matched_entries:
                if probed >= max_live_probes:
                    break
                if m["access_boundary"] != "PUBLIC_API":
                    continue
                for url in m["public_urls"]:
                    if not url.startswith(("http://", "https://")) or "{" in url:
                        continue
                    cap = self.http_fetch(
                        connector_id=f"gac_{m['entry_id'].lower()}",
                        source_name=m["source_name"],
                        source_layer="GLOBAL_ARCHIVE_CATALOG",
                        url=url,
                        timeout_sec=4.0,
                    )
                    live_captures.append(cap)
                    probed += 1
                    break

        return {
            "catalog_sha256": cat["catalog_sha256"],
            "catalog_total_entries": cat["total_entries"],
            "matched_count": len(matched_entries),
            "spatial_match_count": len(spatial_matches),
            "matched_entries": matched_entries[:50],
            "spatial_matches": spatial_matches[:25],
            "boundary_honesty_disclosures": boundary_notes[:25],
            "live_captures": live_captures,
            "status": STATUS_OK_DATA if matched_entries else STATUS_OK_EMPTY,
        }
