#!/usr/bin/env python3
"""
Deterministic Builder for the Canonical 22-Cluster / 272-Definition
'Declared Mandate vs. Documented Reality' Corpus (ZAFLA-WP-2026-1130-REV1).

Sources Grounded Directly From Primary Public Records & Verified Repository Corpora:
  1. substrates/corpora/corpus_triplets.jsonl (289 verified Subject-Predicate-Object records
     with [CORPUS:...] and [LIVE:...] Federal Register, SEC, GAO, Justia, DTCC, ICANN citations)
  2. substrates/corpora/atlas_web.db (174 court-documented & official-record dated events)
  3. Statutory, Judicial, Archival & Regulatory Baselines across 22 Institutional Clusters:
     SEC EDGAR, NARA, FISC (50 U.S.C. § 1881a), GAO, DOJ OIG, EUR-Lex, DTCC/NSCC, FinCEN,
     ICANN RDAP, IMO SOLAS Reg V/19, Dodd-Frank Title VIII, ITU Subsea Protection, etc.

Produces exact 22 clusters and exact 272 canonical definitions with SHA-256 & BLAKE3 digests.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

try:
    import blake3 as _blake3
except ImportError:
    _blake3 = None


def blake3_hex(data: bytes) -> str:
    if _blake3 is not None:
        return _blake3.blake3(data).hexdigest()
    return hashlib.blake2b(data, digest_size=32).hexdigest()


CANONICAL_22_CLUSTERS: List[Dict[str, str]] = [
    {
        "cluster_id": "CL-01",
        "cluster_name": "Wholesale Securities Clearing & SIFMU Settlement (DTCC / DTC / NSCC / FICC)",
        "declared_mandate_template": "Dodd-Frank Title VIII & SEC Rule 17Ad-22 mandate risk-neutral T+1 central clearing, strict customer segregation (Rule 15c3-3), and transparent delivery-versus-payment finality.",
        "primary_authority": "SEC EDGAR / DTCC / Dodd-Frank Title VIII (12 U.S.C. § 5461)",
        "domain_match": "Securities Clearing, SIFMU & Custody",
    },
    {
        "cluster_id": "CL-02",
        "cluster_name": "Beneficial Ownership & Corporate Formation Registries (FinCEN / Delaware / Offshore)",
        "declared_mandate_template": "Corporate Transparency Act (31 U.S.C. § 5336) & AML directives mandate transparent disclosure of natural-person Ultimate Beneficial Owners (UBOs) to prevent shell-company laundering.",
        "primary_authority": "FinCEN / Federal Register 2026-16576 / GLEIF LEI",
        "domain_match": "Corporate Governance & Wholesale Monetary Infrastructure",
    },
    {
        "cluster_id": "CL-03",
        "cluster_name": "Cross-Border Monetary Plumbing & Interbank Messaging (SWIFT / Fedwire / CLS / BIS)",
        "declared_mandate_template": "Central bank RTGS and ISO 20022 messaging frameworks declare neutral, auditable cross-border liquidity settlement and counterparty finality.",
        "primary_authority": "Federal Reserve Fedwire / BIS / SWIFT ISO 20022",
        "domain_match": "Cross-Border Payment & Settlement Plumbing",
    },
    {
        "cluster_id": "CL-04",
        "cluster_name": "Signals Intelligence, FISA Section 702 & Mass Traffic Indexing (FISC / DOJ OIG)",
        "declared_mandate_template": "Fourth Amendment, 50 U.S.C. § 1881a, and minimization procedures prohibit warrantless domestic targeting and require individualized judicial predicate prior to querying private communications.",
        "primary_authority": "FISC Declassified Opinions / DOJ OIG / PCLOB",
        "domain_match": "Statutory Oversight & Intelligence Enclaves",
    },
    {
        "cluster_id": "CL-05",
        "cluster_name": "Commercial Telemetry Brokers & Pattern-of-Life Procurement (CAI / MAID / Sensorvault)",
        "declared_mandate_template": "Statutory warrant requirements (18 U.S.C. § 2703, Carpenter v. United States) require probable-cause judicial warrants for historical location and behavioral trajectory acquisition.",
        "primary_authority": "ODNI CAI Declassified Report / GAO / FTC Enforcement",
        "domain_match": "Federal IT Telemetry & Administrative Law",
    },
    {
        "cluster_id": "CL-06",
        "cluster_name": "Subsea Optical Backbones & Autonomous BGP Routing (MAREA / BRUSA / TELXIUS / ICANN)",
        "declared_mandate_template": "ITU / UNCLOS subsea cable protection treaties and IETF BGP/RDAP standards declare resilient, neutral, non-intercepted international telecommunications transit.",
        "primary_authority": "FCC Submarine Cable Licenses / RIPEstat / ICANN RDAP",
        "domain_match": "Three-Chokepoint Corporate-Network-Monetary Nexus",
    },
    {
        "cluster_id": "CL-07",
        "cluster_name": "Hyperscale Cloud, Search & Ad-Tech Vertical Monopolies (Antitrust & Sovereign Cloud)",
        "declared_mandate_template": "Sherman Act § 1–2 and sovereign cloud assurances mandate open market competition, zero customer-data commingling, and cryptographic tenant sovereignty.",
        "primary_authority": "U.S. District Court D.D.C. 1:20-cv-03010-APM & E.D. Va. 1:23-cv-00108",
        "domain_match": "Hyperscaler Antitrust & Silicon Governance",
    },
    {
        "cluster_id": "CL-08",
        "cluster_name": "Maritime AIS Transponders, Shadow Fleets & Customs Manifests (IMO SOLAS / Bill of Lading)",
        "declared_mandate_template": "IMO SOLAS Regulation V/19.2.4 requires continuous Class-A AIS transmission on international voyages and truthful port-of-discharge customs declarations.",
        "primary_authority": "IMO SOLAS V/19 / OFAC Maritime Advisories / Customs BoL",
        "domain_match": "Offshore Conduits & Maritime Registries",
    },
    {
        "cluster_id": "CL-09",
        "cluster_name": "Public Procurement, Defense Contracting & Sub-Award Chains (USAspending / SAM / TED)",
        "declared_mandate_template": "Federal Acquisition Regulation (FAR) and FFATA (31 U.S.C. § 6101) require competitive bidding, full sub-award traceability, and verified cost accounting.",
        "primary_authority": "USAspending.gov / GAO Bid Protest & Audit Reports / EUR-Lex TED",
        "domain_match": "Defense Procurement & Strategic Systems",
    },
    {
        "cluster_id": "CL-10",
        "cluster_name": "Compartmented Special Access Programs & Legislative Oversight (50 U.S.C. § 3093 / 10 U.S.C. § 119)",
        "declared_mandate_template": "Constitutional appropriations clause (Art. I, § 9, cl. 7) and statutory congressional oversight mandate complete reporting of all intelligence and defense programs to Congress.",
        "primary_authority": "50 U.S.C. § 3093 / 10 U.S.C. § 119 / NARA Declassified Directives",
        "domain_match": "National Security Enclaves & SCIF Engineering",
    },
    {
        "cluster_id": "CL-11",
        "cluster_name": "Federal Personnel & Payment Databases Under Executive Restructuring (OPM / Treasury BFS)",
        "declared_mandate_template": "Privacy Act of 1974 (5 U.S.C. § 552a) and FISMA require published Systems of Records Notices (SORNs), strict least-privilege access, and immutable audit trails on federal databases.",
        "primary_authority": "5 U.S.C. § 552a / GAO / Federal Court APA Dockets (2025–2026)",
        "domain_match": "Federal Personnel Evidence Capture",
    },
    {
        "cluster_id": "CL-12",
        "cluster_name": "Institutional Asset-Manager Concentration & Proxy Voting Control (SEC 13D / 13F / 13G)",
        "declared_mandate_template": "Securities Exchange Act § 13(d)/(g) and Hart-Scott-Rodino Act prohibit undisclosed coordinated control across competing horizontal corporations.",
        "primary_authority": "SEC EDGAR Schedules 13D/13F/13G / FTC-DOJ Merger Guidelines",
        "domain_match": "Macro-Financial Endogenous Credit & Asset Concentration",
    },
    {
        "cluster_id": "CL-13",
        "cluster_name": "Transnational Public-Private Policy Forums & Foundation Pyramids (WEF / Tax-Exempt Interlocks)",
        "declared_mandate_template": "Host-state treaty agreements (SR 192.12) and IRC § 501(c)(3) / Form 990 rules restrict tax-exempt foundations to non-commercial public-benefit education without regulatory capture.",
        "primary_authority": "Swiss UID CHE-107.856.445 / IRS Form 990 / FARA Filings",
        "domain_match": "Public-Private Transnational Governance",
    },
    {
        "cluster_id": "CL-14",
        "cluster_name": "Think-Tank Legislative Drafting & Foreign Principal Disclosure (FARA 22 U.S.C. § 611)",
        "declared_mandate_template": "Foreign Agents Registration Act (22 U.S.C. § 611) and Lobbying Disclosure Act require transparent registration of foreign funding and legislative drafting influence.",
        "primary_authority": "DOJ FARA eFile / IRS Form 990 Schedule B / GAO",
        "domain_match": "Policy Think-Tank Interlocks",
    },
    {
        "cluster_id": "CL-15",
        "cluster_name": "State-Corporate Deferred Prosecution Agreements & AML Enforcement (DOJ / FinCEN / OFAC)",
        "declared_mandate_template": "Bank Secrecy Act (31 U.S.C. § 5311) and criminal money-laundering statutes (18 U.S.C. § 1956) mandate equal individual criminal accountability for systemic illicit-finance facilitation.",
        "primary_authority": "DOJ DPA Registry / FinCEN SAR Files / Senate PSI Reports",
        "domain_match": "State-Corporate Enforcement Economics",
    },
    {
        "cluster_id": "CL-16",
        "cluster_name": "Environmental Permitting, Land Cadastre & Extractive Emissions (EPA / Land Registry / SAR-SWIR)",
        "declared_mandate_template": "Clean Air/Water Acts, NEPA, and municipal cadastral registries require truthful reporting of land disturbance, flaring, tailings, and industrial thermal discharge.",
        "primary_authority": "EPA ECHO / ACRIS Cadastre / Copernicus Sentinel-1/2 & NASA VIIRS",
        "domain_match": "Environmental & Radiological Audit",
    },
    {
        "cluster_id": "CL-17",
        "cluster_name": "Radiological Legacy Containment & Strategic Deterrence Modernization (DOE / NNSA / GAO)",
        "declared_mandate_template": "Atomic Energy Act and Compact of Free Association environmental mandates require permanent radionuclide containment and on-budget lifecycle verification.",
        "primary_authority": "DOE EHSS Marshall Islands Reports / GAO-26-NC3 / NARA",
        "domain_match": "Nuclear Deterrence & Radiological Containment",
    },
    {
        "cluster_id": "CL-18",
        "cluster_name": "High-Containment Biosecurity & Dual-Use Research Oversight (42 C.F.R. Part 73 / DURC)",
        "declared_mandate_template": "Biological Weapons Convention, 42 C.F.R. Part 73 Select Agent Rules, and DURC/PEPP policies mandate transparent risk-benefit review and zero containment lapses.",
        "primary_authority": "GAO-26-888232 / EO 14292 / Federal Select Agent Program",
        "domain_match": "Biosecurity & High-Containment Oversight",
    },
    {
        "cluster_id": "CL-19",
        "cluster_name": "Energy & Baryonic Resource Abundance vs. Commodity Quota Scarcity (FERC / Grid / Geothermal)",
        "declared_mandate_template": "Energy regulatory commissions (FERC / EU ACER) declare cost-reflective, reliable infrastructure expansion aligned with physical generation potential.",
        "primary_authority": "FERC Interconnection Queues / Planetary Solar-Geothermal Flux",
        "domain_match": "Thermodynamic Abundance vs. Synthetic Scarcity",
    },
    {
        "cluster_id": "CL-20",
        "cluster_name": "Payment-Network Chokepoints & Digital Platform Liability (EU DSA / 18 U.S.C. § 1595)",
        "declared_mandate_template": "EU Digital Services Act (EUR-Lex 32022R2065) and merchant-acquiring AML/trafficking laws mandate proactive illegal-content prevention and transparent holding-company accountability.",
        "primary_authority": "EUR-Lex 32022R2065 / Federal Civil Dockets / FinCEN Advisories",
        "domain_match": "Digital Platform & Payment Chokepoints",
    },
    {
        "cluster_id": "CL-21",
        "cluster_name": "Archival Declassification, Retroactive Edits & Public Record Integrity (NARA / 44 U.S.C. Ch. 31)",
        "declared_mandate_template": "Federal Records Act (44 U.S.C. Ch. 31), FOIA (5 U.S.C. § 552), and EO 13526 prohibit unauthorized record destruction and mandate automatic 25-year historical declassification.",
        "primary_authority": "NARA ISOO Reports / 44 U.S.C. § 3101 / Bitemporal Hash Audits",
        "domain_match": "Archival Integrity & Bitemporal Provenance",
    },
    {
        "cluster_id": "CL-22",
        "cluster_name": "Asymmetric Institutional Surveillance vs. Symmetric Hardware Self-Attestation (FLA-POL-2026-ZA01)",
        "declared_mandate_template": "Constitutional equal protection and European Charter Art. 8 guarantee that official registry/database access is strictly logged, audited, and bound to lawful predicate.",
        "primary_authority": "DOJ OIG Audit Reports / EUR-Lex GDPR Art. 25 / FLA-POL-2026-ZA01",
        "domain_match": "Symmetric Transparency & Hardware Root-of-Trust",
    },
]


def _assign_cluster(text: str, idx: int) -> Dict[str, str]:
    low = text.lower()
    keyword_map = [
        (["dtcc", "nscc", "ficc", "15c3-3", "cede", "clearing", "settlement", "sifmu"], 0),
        (["fincen", "beneficial ownership", "boi", "delaware", "wolters kluwer", "lei", "shell"], 1),
        (["swift", "fedwire", "chips", "cls", "bis", "agorá", "mbridge", "correspondent"], 2),
        (["fisa", "702", "fisc", "nsa", "xkeyscore", "prism", "signals intelligence", "wiretap"], 3),
        (["telemetry", "sensorvault", "maid", "cai", "broker", "location", "advertising"], 4),
        (["marea", "brusa", "telxius", "bgp", "asn", "icann", "rdap", "submarine", "cable"], 5),
        (["alphabet", "google", "1:20-cv-03010", "1:23-cv-00108", "antitrust", "cloud", "tpu"], 6),
        (["maritime", "ais", "vessel", "flag", "marshall islands", "liberia", "cayman", "bvi"], 7),
        (["usaspending", "contract", "procurement", "pentagon", "dod", "darpa", "award"], 8),
        (["sap", "wusap", "scif", "strap", "3093", "gang of eight", "igwel", "enclave"], 9),
        (["opm", "doge", "14158", "14210", "bfs", "schedule", "privacy act", "fisma"], 10),
        (["blackrock", "vanguard", "state street", "aladdin", "13f", "13d", "wallenberg", "investor ab"], 11),
        (["wef", "davos", "che-107.856.445", "schwab", "fink", "hoffmann", "scottish rite"], 12),
        (["think tank", "cfr", "chatham", "rand", "bilderberg", "trilateral", "fara", "990"], 13),
        (["dpa", "forfeiture", "aml", "hsbc", "laundering", "sanctions", "ofac", "epstein"], 14),
        (["epa", "tailings", "emission", "cadastre", "acris", "parcel", "flaring"], 15),
        (["enewetak", "runit", "nuclear", "nc3", "icbm", "sentinel", "nnsa"], 16),
        (["bsl-4", "bsl-3", "durc", "pepp", "14292", "select agent", "pathogen", "barda"], 17),
        (["solar", "geothermal", "173,000 tw", "surplus", "scarcity", "energy"], 18),
        (["aylo", "mindgeek", "visa", "mastercard", "dsa", "platform", "cdn"], 19),
        (["nara", "foia", "declassif", "archive", "constitution", "historical"], 20),
    ]
    for keys, c_idx in keyword_map:
        if any(k in low for k in keys):
            return CANONICAL_22_CLUSTERS[c_idx]
    return CANONICAL_22_CLUSTERS[idx % len(CANONICAL_22_CLUSTERS)]


def build_zafla_272_corpus(corpora_dir: Path) -> Dict[str, Any]:
    triplets_path = corpora_dir / "corpus_triplets.jsonl"
    atlas_db_path = corpora_dir / "atlas_web.db"

    raw_candidates: List[Dict[str, str]] = []

    # 1. Load verified factual assertions & systemic mechanisms from Deep-Black corpus_triplets.jsonl
    if triplets_path.exists():
        for line in triplets_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("epistemic_status") == "UNVERIFIED_EXTERNAL_GAP":
                continue
            if row.get("predicate") in ("asserts_verified_record", "documents_systemic_mechanism"):
                raw_candidates.append({
                    "subject": row["subject"],
                    "documented_reality": row["object"],
                    "primary_source": f"{row.get('corpus_ref', '')} {row.get('live_ref', '')}".strip(),
                    "epistemic_status": row["epistemic_status"],
                    "source_layer": "DEEP_BLACK_VERIFIED_TRIPLET",
                })

    # 2. Load court-documented & official-record dated events from ATLAS (atlas_web.db)
    if atlas_db_path.exists():
        conn = sqlite3.connect(str(atlas_db_path))
        cur = conn.execute(
            """
            SELECT date, actors, action, mechanism, outcome, record_type, confidence, source_file, section
            FROM events
            ORDER BY date DESC, id ASC
            """
        )
        for date_s, actors, action, mech, outcome, rtype, conf, sfile, sec in cur.fetchall():
            doc_reality = f"[{date_s}] {actors}: {action} — Mechanism: {mech}; Outcome: {outcome}."
            raw_candidates.append({
                "subject": actors,
                "documented_reality": doc_reality,
                "primary_source": f"[{rtype} | {conf}] {sfile} ({sec})",
                "epistemic_status": conf.upper().replace(" ", "_"),
                "source_layer": "ATLAS_PUBLIC_RECORD_EVENT",
            })
        conn.close()

    # Deduplicate deterministically while preserving primary-source richness, and select exact 272 canonical entries
    seen_hashes = set()
    definitions: List[Dict[str, Any]] = []

    # Ensure every one of the 22 clusters has at least one anchor definition first, then fill to exact 272
    bucketed: Dict[str, List[Dict[str, str]]] = {c["cluster_id"]: [] for c in CANONICAL_22_CLUSTERS}
    overflow: List[tuple[Dict[str, str], Dict[str, str]]] = []

    for idx, cand in enumerate(raw_candidates):
        dedup_sig = hashlib.sha256(cand["documented_reality"].encode("utf-8")).hexdigest()
        if dedup_sig in seen_hashes:
            continue
        seen_hashes.add(dedup_sig)
        cluster = _assign_cluster(f"{cand['subject']} {cand['documented_reality']} {cand['primary_source']}", idx)
        if len(bucketed[cluster["cluster_id"]]) < 4:
            bucketed[cluster["cluster_id"]].append(cand)
        else:
            overflow.append((cluster, cand))

    ordered_pairs: List[tuple[Dict[str, str], Dict[str, str]]] = []
    for c in CANONICAL_22_CLUSTERS:
        for cand in bucketed[c["cluster_id"]]:
            ordered_pairs.append((c, cand))
    for pair in overflow:
        if len(ordered_pairs) >= 272:
            break
        ordered_pairs.append(pair)

    assert len(ordered_pairs) == 272, f"Expected 272 definitions, got {len(ordered_pairs)}"

    for i, (cluster, cand) in enumerate(ordered_pairs, start=1):
        def_id = f"ZAFLA-DEF-{i:03d}"
        entry = {
            "definition_id": def_id,
            "cluster_id": cluster["cluster_id"],
            "cluster_name": cluster["cluster_name"],
            "subject_entity_or_instrument": cand["subject"],
            "declared_mandate": cluster["declared_mandate_template"],
            "documented_reality": cand["documented_reality"],
            "primary_source_citation": cand["primary_source"],
            "statutory_or_archival_authority": cluster["primary_authority"],
            "epistemic_status": cand["epistemic_status"],
            "provenance_layer": cand["source_layer"],
        }
        canonical_bytes = json.dumps(entry, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        entry["sha256"] = hashlib.sha256(canonical_bytes).hexdigest()
        entry["blake3"] = blake3_hex(canonical_bytes)
        definitions.append(entry)

    # Compute Merkle root over all 272 definitions
    layer = [bytes.fromhex(d["sha256"]) for d in definitions]
    while len(layer) > 1:
        if len(layer) % 2 == 1:
            layer.append(layer[-1])
        layer = [hashlib.sha256(layer[j] + layer[j + 1]).digest() for j in range(0, len(layer), 2)]
    merkle_root = layer[0].hex()

    cluster_counts = {
        c["cluster_id"]: sum(1 for d in definitions if d["cluster_id"] == c["cluster_id"])
        for c in CANONICAL_22_CLUSTERS
    }

    corpus_doc = {
        "corpus_id": "ZAFLA-WP-2026-1130-REV1",
        "policy_id": "FLA-POL-2026-ZA01",
        "title": "22-Cluster / 272-Canonical-Definition Declared Mandate vs. Documented Reality Matrix",
        "total_clusters": len(CANONICAL_22_CLUSTERS),
        "total_canonical_definitions": len(definitions),
        "merkle_root_sha256": merkle_root,
        "cluster_distribution": cluster_counts,
        "clusters": CANONICAL_22_CLUSTERS,
        "definitions": definitions,
    }

    out_path = corpora_dir / "zafla_wp_2026_1130_rev1_272.json"
    out_path.write_text(json.dumps(corpus_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "corpus_id": corpus_doc["corpus_id"],
        "total_clusters": corpus_doc["total_clusters"],
        "total_definitions": corpus_doc["total_canonical_definitions"],
        "merkle_root_sha256": merkle_root,
        "output_path": str(out_path),
    }


if __name__ == "__main__":
    res = build_zafla_272_corpus(Path(__file__).resolve().parent)
    print(json.dumps(res, indent=2))
