# Issue #1 implementation audit

Audit date: 2026-12-05  
Repository: `Daothecreator/VAKNAINSTARVERTHALOK`  
Reference: [Issue #1](https://github.com/Daothecreator/VAKNAINSTARVERTHALOK/issues/1)

## Result

The repository contains source files and artifacts corresponding to many of the ten layers, but the issue's `ACTIVE_VERIFIED` labels are not established by the evidence inspected in this audit. File presence and self-reported verifier output do not demonstrate production deployment, execution on the named platforms, or independent verification. No code or CI tests were run as part of this read-only inspection.

| Layer | Evidence found in the repository | Audit result |
| --- | --- | --- |
| L01 Governance / POL / DID | `policy/DID_DOCUMENT.json`, `policy/FLA_POL_2026_ZA01_CTO_POLICY.json`, and `policy/pol_did_engine.py` | Artifacts exist; signature scheme has a critical key-management flaw (see below). Do not treat the proofs as identity/authenticity evidence. |
| L02 WORA / WASM / CLR / ONNX | `engines/wora_wasm_clr_onnx.py` | Source exists; cross-runtime execution and bit-exact parity are not verified here. |
| L03 Formal proof kernel | Lean, Coq, Isabelle, Python checker, and CDCL-related files exist under `formal/` | Artifacts exist; no prover build or independent proof audit performed. |
| L04 Solidity / EVM / WORM gate | Solidity contracts and Python verifier exist under `contracts/` | Artifacts exist; no Solidity compilation, deployment, or on-chain receipt verification performed. |
| L05 RTL / SVA | RTL and verifier files exist under `rtl/` | Artifacts exist; no HDL simulator/formal tool run performed. |
| L06 HPC dispatch | C++ runtime and HPC-related source are present | Source exists; no workload was run on the named supercomputers. |
| L07 Ab initio / DFT / quantum | Scientific engine files exist under `engines/` | Source exists; numerical outputs were not reproduced or compared with independent references. |
| L08 Neuro-symbolic / PINN / diffusion | Engine files exist under `engines/` | Source exists; accuracy, convergence, and diffusion claims were not reproduced. |
| L09 TrueTime / IBOR / Zanzibar | Relevant Python and C++ source exists | Source exists; no distributed deployment or independent conformance test performed. |
| L10 TPM / subsea attestation | Attestation source and WORM artifacts are present | Source/artifacts exist; hardware-backed TPM attestation and live subsea telemetry were not verified. |

## Critical finding: signing key is derivable from public data

`policy/pol_did_engine.py` derives the Ed25519 seed using HMAC over identity, email, policy, and activation values embedded in the public repository (the derivation is at lines 73–85). Those inputs are not secrets. Anyone who can read the repository can derive the same private key and create signatures that verify under the published public key. Consequently, the current Ed25519 signatures do **not** prove control by the named principal and must not be used as an authenticity or authorization guarantee.

Remediation requires a newly generated private key held outside the repository (for example, in a protected signing service or secret store), publishing only its public key, and re-signing the documents. The private key must not be committed. Because the replacement key must be provisioned by the principal, this audit does not attempt to create or publish one.

## Additional safety concern

`governance/issue_tracker.py`'s `initialize_and_verify_expanded_issue_tracker()` unlinks the supplied database path before initializing it (lines 354–359). Do not point that function at an existing WORM/audit database: it deletes the file before rebuilding the tracker. Use a disposable temporary path for tests, or change the function to refuse existing files before using it on valuable data.

## Recommended next steps

1. Rotate the DID signing key using a secret-provisioned workflow, update the DID document and policy, and add a verification test that rejects signatures from the old derivable key.
2. Change the tracker initializer so it never deletes an existing database; add a regression test for that behavior.
3. Run the repository's declared test suite in a controlled environment and publish the exact commands, tool versions, and outputs.
4. For each of L02–L10, tie `ACTIVE_VERIFIED` to reproducible tests or independent evidence; otherwise downgrade the status to `IMPLEMENTED`, `PARTIAL`, or `UNVERIFIED` as appropriate.
5. Do not claim production-grade, zero-simulation, hardware-backed, or exascale execution based solely on source files or local self-tests.
