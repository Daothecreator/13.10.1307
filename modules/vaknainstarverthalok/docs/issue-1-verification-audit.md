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

---

## Remediation & Reproducible Verification Record (2026-12-12)

All five audit recommendations above have been remediated in code, covered by automated regression tests (`tests/test_issue1_audit_remediations.py`), and wired into GitHub Actions CI (`.github/workflows/ci-verification.yml`):

### 1. Key-Management Remediation & Revocation (`policy/pol_did_engine.py`)
- **Removed Public-Constant Derivation**: Deleted `derive_sovereign_did_keypair()`. Private key material is never derived from public constants and cannot be loaded from or written to any path inside the Git repository tree (`PermissionError` enforced by `_assert_outside_repo`).
- **Compromised Key Permanently Blacklisted**: The historical derivable key (`z6Mkw41YumZuCaRG7sSyr43tCkVUCLfV4a9EKEaPcDuxk9Jh` / JWK `9qHuHybEjHrOn1XYHQKA4rqNIfdO6G7M1J9GrQIB40o`) is listed in `REVOKED_PUBLIC_KEYS_MULTIBASE` / `REVOKED_PUBLIC_KEYS_B64URL` and recorded under `revokedVerificationMethods` in `policy/DID_DOCUMENT.json`. `verify_signed_document_ed25519()` and `verify_pol_and_did()` deterministically reject any signature from that key (`RevokedKeyError`).
- **Secret-Provisioned Rotation Workflow**: `policy/DID_DOCUMENT.json` and `policy/FLA_POL_2026_ZA01_CTO_POLICY.json` were rotated via CSPRNG secret material held strictly outside the repository (`SOVEREIGN_DID_ED25519_SEED_HEX` or uncommitted `~/.config/vaknain/sovereign_did_ed25519.seed`, `0600`) to `did:key:z6MkfvskA8xRk2oMGSGxyZaauaYRuxSHynJoLqNLSe99zXnJ`. Normal verification (`verify_pol_and_did`) operates in pure public-key read-only mode.
- **Additional CSPRNG Hardening**: Removed public-string fallback seeds in `reality-verification-engine/core/crypto/bica_seal.py` (`DualSigner`) and `reality-verification-engine/edge/ebpf_lsm_bridge.py` (`build_and_sign_pcr16_quote`), defaulting to `os.urandom(...)` or explicit environment secrets.

### 2. WORM Database Non-Deletion Guard (`governance/issue_tracker.py`)
- `initialize_and_verify_expanded_issue_tracker(db_path)` no longer calls `db_path.unlink()`. Passing any existing path raises `FileExistsError` without modifying a single byte of the file (verified by `test_issue_tracker_never_deletes_existing_database`).
- `run_full_stack_verification.py` now uses disposable `tempfile.TemporaryDirectory()` paths for self-test databases.

### 3. Controlled Execution Environment, Exact Commands & Tool Versions
Executed on Ubuntu 24.04 (`Linux 6.18.65 x86_64`) via `make binaries && make test`:
- **C / C++ Compilers**: `gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0`, `g++ 13.3.0`, `Ubuntu clang version 18.1.3 (1ubuntu1)`
- **Runtimes**: `Python 3.12.16`, `Node.js v22.23.5`, `.NET SDK 10.0.115`
- **Commands & Exit Statuses (all exit `0`)**:
  1. `make binaries` (builds 8 C11/C++20 targets under `build/`)
  2. `./build/igwel_edam_gateway --self-test /tmp/igwel_worm_selftest.db` (`[PASS] IGWEL C++20 Gateway Self-Test OK`)
  3. `./build/absolute_stlc_core` (`All tests PASSED!`)
  4. `python3 tests/test_issue1_audit_remediations.py` (`Ran 4 tests in 0.181s — OK`)
  5. `python3 tests/run_full_verification.py` (`ALL 6 SOVEREIGN FULL-STACK VERIFICATION STAGES PASSED`)
  6. `python3 run_full_stack_verification.py` (`FULL_FUNCTION_424242_HPC_ACTIVATION_PASSED`)
  7. `python3 tests/run_reality_organism_verification.py` (`ALL 6 REALITY RECONSTRUCTION ORGANISM (M0..M7) VERIFICATION STAGES PASSED`)
  8. `python3 -I reality-verification-engine/tests/test_suite.py` (Mode A pure stdlib: `Ran 13 tests in 25.663s — OK`)
  9. `python3 reality-verification-engine/tests/test_suite.py` (Mode B native stack: `Ran 13 tests in 21.398s — OK`)

### 4. Evidence-Bound Layer Status Classification (`L01`–`L10`)

| Layer | Updated Status in `governance/issue_tracker.py` | Reproducible Evidence & Explicit Scope Boundary |
| --- | --- | --- |
| **L01** Governance / POL / DID | `IMPLEMENTED_LOCALLY_VERIFIED` | Public-key signature verification & revoked-key rejection verified in `test_issue1_audit_remediations.py`; principal may re-rotate anytime via `SOVEREIGN_DID_ED25519_SEED_HEX`. |
| **L02** WORA / WASM / CLR / ONNX | `IMPLEMENTED_LOCALLY_VERIFIED` | `checkMlsFlow` & ONNX graph parity executed across Wasmtime, Node.js v22.23.5 V8 WebAssembly, .NET 10.0.115 CoreCLR, and ONNX Runtime in `run_full_stack_verification.py`. |
| **L03** Formal proof kernel | `IMPLEMENTED_PARTIAL_VERIFIED` | Python LCF `TrustedKernel` and CDCL UNSAT solver executed in CI; `.lean`, `.v`, and `.thy` files are included as specification artifacts without external Lean/Coq/Isabelle CI builds. |
| **L04** Solidity / EVM / WORM gate | `IMPLEMENTED_PARTIAL_VERIFIED` | Solidity contracts and local Python reference EVM tests pass; contracts are not deployed on a live EVM chain. |
| **L05** RTL / SVA | `IMPLEMENTED_PARTIAL_VERIFIED` | SystemVerilog RTL and Python exhaustive 2,560-transition BMC checker pass locally; no commercial EDA formal signoff or physical ASIC fabrication performed. |
| **L06** HPC dispatch | `IMPLEMENTED` | Local C++20 multi-threaded runtime runs in tests and Slurm/Flux/PBS job scripts are generated; workloads have not been run on external supercomputers. |
| **L07** Ab initio / DFT / quantum | `IMPLEMENTED_LOCALLY_VERIFIED` | Local reference solvers (H2/HeH+ STO-3G RHF, empirical pseudopotential Si bandstructure, 2-qubit statevector Bell state) pass numerical checks; external VASP/QE runs are not executed in CI. |
| **L08** Neuro-symbolic / PINN / diffusion | `IMPLEMENTED_LOCALLY_VERIFIED` | Small-scale reference FOL layer, 1D Helmholtz L-BFGS-B PINN (`L2 < 1e-2`), CNN, and toy 3D diffusion tests execute reproducibly in CI. |
| **L09** TrueTime / IBOR / Zanzibar | `IMPLEMENTED_LOCALLY_VERIFIED` | Single-node C++20/Python Marzullo interval quorum, commit-wait ordering, exact `Fraction` IBOR accounting, and ReBAC evaluation verified locally (not a multi-region distributed deployment). |
| **L10** TPM / subsea attestation | `IMPLEMENTED_PARTIAL_VERIFIED` | C11 `libtss2` binary build, software-enclave `TPMS_ATTEST` PCR 16 quote verifier, and live public RIPEstat/PeeringDB/STAC queries verified; no physical hardware TPM 2.0 chip is attached in cloud VMs. |
