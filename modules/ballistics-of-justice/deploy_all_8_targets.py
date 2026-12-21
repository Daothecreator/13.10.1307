#!/usr/bin/env python3
"""
ZAFLA-DEEP-BLACK-OMNI-INDEX-2026 — Sequential 8-Target Multi-Ecosystem Publisher
Policy Envelope: FLA-POL-2026-ZA01 | Canonical Author: Davyd Kochuhur (ORCID 0009-0001-2102-3821)

Executes Targets 1-8 sequentially with fail-closed credential checks, live HTTP/CLI status capture,
automatic Zenodo DOI -> ORCID chaining, and structured verification receipt output.

Usage:
  export GITHUB_TOKEN=... ZENODO_TOKEN=... ORCID_TOKEN=... HF_TOKEN=...
  export DOCUMENTCLOUD_USERNAME=... DOCUMENTCLOUD_PASSWORD=...
  export ALEPH_HOST=https://aleph.occrp.org ALEPH_API_KEY=...
  export WIKIDATA_QS_TOKEN=... OSF_TOKEN=...
  python3 deploy_all_8_targets.py --bundle-dir ./zafla_deep_black_omni_index_2026 --receipt-out deployment_receipt.json
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def http_json(method: str, url: str, headers: dict, payload=None, raw_bytes: bytes = None, timeout: int = 60):
    data = raw_bytes if raw_bytes is not None else (json.dumps(payload).encode("utf-8") if payload is not None else None)
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(body)
            except Exception:
                parsed = {"raw": body}
            return resp.status, parsed
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        return e.code, {"error": body}
    except Exception as e:
        return 0, {"error": str(e)}


def run_cmd(cmd: list, cwd: str = None, env: dict = None):
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def target_1_github(bundle: Path) -> dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        return {"target": "Target 1: GitHub (daothecreator/deep-black & Daothecreator/17)", "status": "AWAITING_TOKEN", "code": "ENV:GITHUB_TOKEN_UNSET", "identifier": "UNPUBLISHED"}
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir = Path(tmp) / "deep-black"
        rc, out, err = run_cmd(["git", "clone", f"https://x-access-token:{token}@github.com/daothecreator/deep-black.git", str(repo_dir)])
        if rc != 0:
            return {"target": "Target 1: GitHub (daothecreator/deep-black & Daothecreator/17)", "status": "FAILED", "code": f"EXIT:{rc}", "identifier": err[:200]}
        for rel in ["00_MASTER_SYSTEMIC_SYNTHESIS.md", "CITATION.cff", "INDEX.json", "MANIFEST.sha256"]:
            shutil.copy2(bundle / rel, repo_dir / rel)
        for sub in ["dossiers", "full_text_mirrors"]:
            shutil.copytree(bundle / sub, repo_dir / sub, dirs_exist_ok=True)
        (repo_dir / "indexing").mkdir(exist_ok=True)
        for rel in ["croissant_metadata.json", "prov_knowledge_graph.jsonld", "corpus_triplets.jsonl", "llms.txt"]:
            shutil.copy2(bundle / "indexing" / rel, repo_dir / "indexing" / rel)
        run_cmd(["git", "add", "-A"], cwd=str(repo_dir))
        run_cmd(["git", "commit", "-m", "ZAFLA-DEEP-BLACK-OMNI-INDEX-2026: Add synthesis, 31 dossiers, mirrors, and indexing pack"], cwd=str(repo_dir))
        rc_p, _, err_p = run_cmd(["git", "push", "origin", "main"], cwd=str(repo_dir))
        _, sha, _ = run_cmd(["git", "rev-parse", "HEAD"], cwd=str(repo_dir))
        if rc_p != 0:
            return {"target": "Target 1: GitHub (daothecreator/deep-black & Daothecreator/17)", "status": "FAILED", "code": f"EXIT:{rc_p}", "identifier": err_p[:200]}
        return {"target": "Target 1: GitHub (daothecreator/deep-black & Daothecreator/17)", "status": "LIVE_PUBLISHED", "code": "EXIT:0", "identifier": f"https://github.com/daothecreator/deep-black/commit/{sha}"}


def target_2_zenodo(bundle: Path, zip_path: Path) -> tuple[dict, str]:
    token = os.environ.get("ZENODO_TOKEN")
    if not token:
        return {"target": "Target 2: Zenodo (Zero_Azimuth_Vivifactor)", "status": "AWAITING_TOKEN", "code": "ENV:ZENODO_TOKEN_UNSET", "identifier": "UNPUBLISHED"}, ""
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    meta = json.loads((bundle / "indexing" / "zenodo_datacite.json").read_text(encoding="utf-8"))
    st, dep = http_json("POST", "https://zenodo.org/api/deposit/depositions", headers, payload=meta)
    if st not in (200, 201):
        return {"target": "Target 2: Zenodo (Zero_Azimuth_Vivifactor)", "status": "FAILED", "code": f"HTTP:{st}", "identifier": str(dep)[:200]}, ""
    bucket = dep["links"]["bucket"]
    dep_id = dep["id"]
    for up_path in [zip_path, bundle / "00_MASTER_SYSTEMIC_SYNTHESIS.md", bundle / "indexing" / "croissant_metadata.json"]:
        if up_path.exists():
            http_json("PUT", f"{bucket}/{urllib.parse.quote(up_path.name)}", {"Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream"}, raw_bytes=up_path.read_bytes(), timeout=300)
    st_pub, pub = http_json("POST", f"https://zenodo.org/api/deposit/depositions/{dep_id}/actions/publish", headers)
    doi = pub.get("doi", f"10.5281/zenodo.{dep_id}")
    return {"target": "Target 2: Zenodo (Zero_Azimuth_Vivifactor)", "status": "LIVE_PUBLISHED" if st_pub in (200, 202) else "FAILED", "code": f"HTTP:{st_pub}", "identifier": doi}, doi


def target_3_orcid(bundle: Path, minted_doi: str) -> dict:
    token = os.environ.get("ORCID_TOKEN")
    if not token:
        return {"target": "Target 3: ORCID (0009-0001-2102-3821)", "status": "AWAITING_TOKEN", "code": "ENV:ORCID_TOKEN_UNSET", "identifier": "UNPUBLISHED"}
    works = json.loads((bundle / "indexing" / "orcid_works.json").read_text(encoding="utf-8"))
    work = works["works"][0]
    if minted_doi:
        work["external-ids"]["external-id"].append({
            "external-id-type": "doi",
            "external-id-value": minted_doi,
            "external-id-url": {"value": f"https://doi.org/{minted_doi}"},
            "external-id-relationship": "self",
        })
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/vnd.orcid+json", "Accept": "application/json"}
    st, resp = http_json("POST", "https://api.orcid.org/v3.0/0009-0001-2102-3821/work", headers, payload=work)
    return {"target": "Target 3: ORCID (0009-0001-2102-3821)", "status": "LIVE_PUBLISHED" if st in (200, 201) else "FAILED", "code": f"HTTP:{st}", "identifier": str(resp)[:160]}


def target_4_huggingface(bundle: Path) -> dict:
    token = os.environ.get("HF_TOKEN")
    if not token:
        return {"target": "Target 4: Hugging Face Datasets", "status": "AWAITING_TOKEN", "code": "ENV:HF_TOKEN_UNSET", "identifier": "UNPUBLISHED"}
    env = dict(os.environ, HF_TOKEN=token)
    rc, out, err = run_cmd(["hf", "upload", "Daothecreator/deep-black-forensic-corpus", str(bundle), ".", "--repo-type", "dataset"], env=env)
    return {"target": "Target 4: Hugging Face Datasets", "status": "LIVE_PUBLISHED" if rc == 0 else "FAILED", "code": f"EXIT:{rc}", "identifier": "https://huggingface.co/datasets/Daothecreator/deep-black-forensic-corpus" if rc == 0 else err[:200]}


def target_5_documentcloud(bundle: Path) -> dict:
    user, pwd = os.environ.get("DOCUMENTCLOUD_USERNAME"), os.environ.get("DOCUMENTCLOUD_PASSWORD")
    if not (user and pwd):
        return {"target": "Target 5: DocumentCloud", "status": "AWAITING_TOKEN", "code": "ENV:DOCUMENTCLOUD_CREDS_UNSET", "identifier": "UNPUBLISHED"}
    try:
        from documentcloud import DocumentCloud
    except ImportError:
        return {"target": "Target 5: DocumentCloud", "status": "FAILED", "code": "MISSING_PKG:python-documentcloud", "identifier": "pip install python-documentcloud"}
    client = DocumentCloud(username=user, password=pwd)
    ann_data = json.loads((bundle / "indexing" / "documentcloud_annotations.json").read_text(encoding="utf-8"))
    urls = []
    for doc_entry in ann_data.get("documents", []):
        doc = client.documents.upload(doc_entry["source_url"], title=doc_entry["title"], access="public")
        for ann in doc_entry.get("annotations", []):
            doc.notes.create(title=ann["title"], page=max(0, ann["page"] - 1), content=ann["content"], access="public")
        urls.append(doc.canonical_url)
    return {"target": "Target 5: DocumentCloud", "status": "LIVE_PUBLISHED", "code": "EXIT:0", "identifier": f"{len(urls)} docs ({urls[0] if urls else 'none'})"}


def target_6_aleph(bundle: Path) -> dict:
    host, key = os.environ.get("ALEPH_HOST"), os.environ.get("ALEPH_API_KEY")
    if not (host and key):
        return {"target": "Target 6: OCCRP Aleph (FollowTheMoney)", "status": "AWAITING_TOKEN", "code": "ENV:ALEPH_CREDS_UNSET", "identifier": "UNPUBLISHED"}
    ftm_path = bundle / "indexing" / "followthemoney_entities.jsonl"
    entity_count = sum(1 for _ in ftm_path.open(encoding="utf-8"))
    with ftm_path.open("rb") as fh:
        proc = subprocess.run(["alephclient", "write-entities", "--foreign-id", "zafla_deep_black_2026"], stdin=fh, capture_output=True, text=True)
    return {"target": "Target 6: OCCRP Aleph (FollowTheMoney)", "status": "LIVE_PUBLISHED" if proc.returncode == 0 else "FAILED", "code": f"EXIT:{proc.returncode}", "identifier": f"{entity_count} FtM entities" if proc.returncode == 0 else proc.stderr[:200]}


def target_7_wikidata(bundle: Path) -> dict:
    token = os.environ.get("WIKIDATA_QS_TOKEN")
    if not token:
        return {"target": "Target 7: Wikidata QuickStatements", "status": "AWAITING_TOKEN", "code": "ENV:WIKIDATA_QS_TOKEN_UNSET", "identifier": "UNPUBLISHED"}
    qs_text = (bundle / "indexing" / "wikidata_quickstatements.qs").read_text(encoding="utf-8")
    form = urllib.parse.urlencode({"action": "import", "submit": "1", "format": "v1", "token": token, "data": qs_text}).encode("utf-8")
    st, resp = http_json("POST", "https://quickstatements.toolforge.org/api.php", {"Content-Type": "application/x-www-form-urlencoded"}, raw_bytes=form)
    return {"target": "Target 7: Wikidata QuickStatements", "status": "QUEUED_WITH_RECEIPT" if st == 200 else "FAILED", "code": f"HTTP:{st}", "identifier": str(resp.get("batch_id", resp))[:160]}


def target_8_osf_and_swh(bundle: Path) -> dict:
    osf_token = os.environ.get("OSF_TOKEN")
    swh_st, swh_resp = http_json("POST", "https://archive.softwareheritage.org/api/1/origin/save/git/url/https://github.com/daothecreator/deep-black/", {"Accept": "application/json"})
    swh_id = swh_resp.get("id", swh_resp.get("save_request_status", str(swh_resp)[:80]))
    if not osf_token:
        return {"target": "Target 8: OSF & Software Heritage", "status": "AWAITING_TOKEN" if swh_st == 0 else "QUEUED_WITH_RECEIPT", "code": f"OSF:AWAITING_TOKEN | SWH:HTTP:{swh_st}", "identifier": f"OSF:UNPUBLISHED | SWH:{swh_id}"}
    osf_meta = json.loads((bundle / "indexing" / "osf_and_ssrn_manifest.json").read_text(encoding="utf-8"))["osf_project"]
    osf_payload = {"data": {"type": "nodes", "attributes": {"title": osf_meta["title"], "category": osf_meta["category"], "public": True, "tags": osf_meta["tags"]}}}
    osf_st, osf_resp = http_json("POST", "https://api.osf.io/v2/nodes/", {"Authorization": f"Bearer {osf_token}", "Content-Type": "application/vnd.api+json"}, payload=osf_payload)
    osf_id = osf_resp.get("data", {}).get("id", str(osf_resp)[:80])
    return {"target": "Target 8: OSF & Software Heritage", "status": "LIVE_PUBLISHED" if osf_st in (200, 201) else "FAILED", "code": f"OSF:HTTP:{osf_st} | SWH:HTTP:{swh_st}", "identifier": f"OSF:https://osf.io/{osf_id}/ | SWH:{swh_id}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle-dir", required=True)
    ap.add_argument("--zip-path", default="zafla_deep_black_omni_index_2026.zip")
    ap.add_argument("--receipt-out", default="deployment_receipt.json")
    args = ap.parse_args()
    bundle = Path(args.bundle_dir)
    zip_path = Path(args.zip_path)

    rows = []
    rows.append(target_1_github(bundle))
    r2, doi = target_2_zenodo(bundle, zip_path)
    rows.append(r2)
    rows.append(target_3_orcid(bundle, doi))
    rows.append(target_4_huggingface(bundle))
    rows.append(target_5_documentcloud(bundle))
    rows.append(target_6_aleph(bundle))
    rows.append(target_7_wikidata(bundle))
    rows.append(target_8_osf_and_swh(bundle))

    Path(args.receipt_out).write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    for r in rows:
        print(f"| {r['target']} | {r['status']} | {r['code']} | {r['identifier']} |")


if __name__ == "__main__":
    main()