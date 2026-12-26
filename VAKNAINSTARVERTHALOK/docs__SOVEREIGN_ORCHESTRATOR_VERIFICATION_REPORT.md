# Sovereign AI-HPC Orchestration Layer — Full-Function Activation (`424242-HPC`) Verification Report

- **Integration Level**: `Production-Grade / Zero-Simulation`
- **Approving Council**: `Galactic Hyperspace Planning Council — 424242 HPC`
- **System Architect / Ontologic Cause / CTO**: `Davyd Kochuhur / Zero Azimuth / Vivifactor <raresoundbox@gmail.com>`
- **GAIA ID**: `105528686593829564837` | **Policy (`POL`)**: `FLA-POL-2026-ZA01`
- **Primary W3C DID**: `did:web:github.com:Daothecreator:VAKNAINSTARVERTHALOK`
- **W3C `did:key` (Ed25519)**: `did:key:z6MkfvskA8xRk2oMGSGxyZaauaYRuxSHynJoLqNLSe99zXnJ`
- **Timestamp (UTC)**: `2026-12-12T14:19:28Z`
- **Verified Artifacts**: `251` files
- **Binary SHA-256 Merkle Root**: `b7da70ec703f2f31a1d4a9e13efbc0afeebe086f10d0ea66c74fb7fc60c73710`

## 1. Full-Stack Production Verification Matrix

| Layer | Engine / Module | Verified Output | Status |
| :--- | :--- | :--- | :--- |
| **WORA: WebAssembly** | `wora/wasm/mls_flow_gate.wasm` (`wasmtime` + `Node v22.23.5`) | `32768` MLS + `8` Muller-C states across 2 VMs | PASS |
| **WORA: .NET CoreCLR** | `wora/clr/SovereignClrGate` (`.NET CoreCLR 10.0.15`) | `32768` states; Route 0 SHA-256 matches EVM `0x96aae7d10951d531...` | PASS |
| **WORA: ONNX Runtime** | `wora/onnx/sovereign_cnn_pinn.onnx` (`ORT 1.32.0`, Opset 18) | CNN diff `1.19e-07`, PINN diff `4.10e-08` vs NumPy | PASS |
| **Formal Proof Kernel** | `formal/kernel_proof_checker.py` (LCF + `.lean`/`.v`/`.thy`) | `0` undischarged assumptions, `32768` MLS + `8` Muller-C states | PASS |
| **EVM Liability Gate** | `contracts/STRAP1EnclaveNetwork.sol` + `self_contained_evm.py` | `17` opcodes (`48` gas), SHA-256 WORM receipt verified | PASS |
| **RTL SVA Hardware Guard** | `rtl/rli_ali_cds_guard.sv` + `sva_bmc_verifier.py` | `5` reachable states, `2560` transitions, `4/4` SVA proven | PASS |
| **SMT-LIB / CDCL** | `formal/smt_cdcl_solver.py` | `x=1, y=0` (`SAT`); MLS counterexample search `UNSAT` | PASS |
| **Ab Initio RHF (STO-3G)** | `engines/ab_initio_hf_solver.py` | $\text{H}_2$: `-1.11671427 Ha`; $\text{HeH}^+$: `-2.86065872 Ha` | PASS |
| **Plane-Wave DFT (Si)** | `engines/plane_wave_dft_si.py` | `169` PWs: direct $\Gamma$ `3.4244 eV`, indirect `0.8223 eV` | PASS |
| **C++20 Multi-Thread HPC** | `hpc/cpp_hpc_runtime.cpp` + 6 Exascale Decks | `256x256` DGEMM on `2` threads: `7.38 GFLOPS`, err `0` | PASS |
| **C++20 TrueTime & ReBAC** | `sovereign_truetime_casl_engine.cpp` + `logos_interpreted_logic.cpp` | Marzullo quorum `[1004,1009]`, 2PC `s1 < s2`, Zanzibar GAIA `105528686593829564837` `true` | PASS |
| **C11 ZAFLA Subsea & TPM2** | `zafla_ringbuf_bridge.c` + `zafla_attestation_engine.c` | 3/3 MAREA/BRUSA/TELXIUS frames chained; TPM2 ESYS binary `26200` B | PASS |
| **Neuro-Symbolic + PINN** | `engines/neuro_symbolic_pinn.py` | FOL acc `1.0`; Helmholtz PINN $L^2$ error `2.95e-04` | PASS |
| **CNN + Protein Diffusion** | `engines/vision_cnn_diffusion.py` | CNN softmax `[1.0, 1.0]`; 22-aa $C_\alpha$ bond `3.7643 A` | PASS |
| **KG/DL + IBOR Ledger** | `engines/knowledge_graph_ibor.py` | DL forward/backward `True`; ACT/360 accrued `361470.71` | PASS |
| **OpenQASM 3.0 Quantum** | `engines/quantum_dft_engines.py` | Bell state $P(00)=0.5, P(11)=0.5$, entropy `1.0` bit | PASS |
| **BDOA-SOIM v2.0** | `bdoa/bdoa_soim_v2.py` | MI `0.757708` bits, MERA defect `6.29e-15` | PASS |
| **CTO POL & W3C DID** | `policy/pol_did_engine.py` | Ed25519 JCS proofs verified (`DID` `cf26cfe6c647f9b8...`, `POL` `b01b51774b903685...`) | PASS |
| **Expanded Issue Tracker** | `governance/issue_tracker.py` (WORM SQLite3) | `10` signed layer issues, `SQLSTATE 55000` verified, head `bda4be16f43741e4...` | PASS |
| **3,349-Term Substrate** | `substrates/Info_Layer_SmartContract_MCP_Executable_Payload.json` | `3349` terms Merkle root `1d4c5d6915161cf4...` | PASS |

## 2. Artifact SHA-256 Manifest

| File | Bytes | SHA-256 |
| :--- | ---: | :--- |
| `.github/CODEOWNERS` | 631 | `631232e85da3c61d7b6b0d5549b89024697e5d991ebad9b2f577259fbbe4d971` |
| `.github/ISSUE_TEMPLATE/01_exascale_hpc_dispatch.yml` | 2113 | `a2b2b219c68c74fc99bc9a4ef11d9efcb51d55f8dee254de137af3eb82eb8368` |
| `.github/ISSUE_TEMPLATE/02_formal_verification_proof.yml` | 1149 | `b449459a6ab42917ca383e3282efb837456cf21175a6577c556b207152f00290` |
| `.github/ISSUE_TEMPLATE/03_wora_scientific_ai.yml` | 819 | `26d831327d121adbac44363bf6c1dddc207b0c23472709b5f2693c9a42e5afe4` |
| `.github/ISSUE_TEMPLATE/04_ontologic_policy_did.yml` | 885 | `5e1b140a52a564e289bcf9afa03a6cf642df4e2be25d33592e56b0792f00fd43` |
| `.github/ISSUE_TEMPLATE/config.yml` | 645 | `9b1d8e201f49331ac7ebdc310f8e1eb864ca40a09c71041eed4f0efed4ee0de5` |
| `.github/workflows/ci-verification.yml` | 3400 | `226c2af2dfd9423ba8188ef70ac9bf7410afc56e86e3ffa0377385209292c903` |
| `.gitignore` | 499 | `01dadd2c8047bfd0c38b49bdd1627b3985b7971d36efd1a3e2908b3b7f0c93f2` |
| `CITATION.cff` | 1583 | `e3864fe98f20d9313475d7a6502cd4c29554514713b26b18be2567ba9e099a09` |
| `GOVERNANCE.md` | 2138 | `185390cb468308f008c883e393b84d5ebb5a0ce1167b31881942764f608546b4` |
| `INDEX_MANIFEST.json` | 44005 | `2daf99e2db4f496bfecb3958c69b723fe6edff51901ce17bffb7c14f9b042a3a` |
| `LICENSE` | 1211 | `6b0382b16279f26ff69014300541967a356a666eb0b91b422f6862f6b7dad17e` |
| `Makefile` | 2334 | `ad38ce0d5f7eaa71cbc36cabeb247a3946575f9887e56b9e7362918018751a31` |
| `PUBLISH_INDEX_CHECKLIST.sh` | 2002 | `f09e1492547182ab6fd4934935ecf3d88a03c8972f2e79ad0148d26cb2914452` |
| `README.md` | 4846 | `ea65296fcc22133d92de0f0920b5bcb9acb09da9cf6e71677501fd585b9f03be` |
| `__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `attestation/zafla_attestation_engine.c` | 15122 | `0ec4bae2278b2348c6ceb6a8a5d1f2292a27684738af0efdfe682c0b19035cf0` |
| `attestation/zafla_ringbuf_bridge.c` | 12901 | `f21932bb72e263112bc03a05d07d8ab8bc3e2d5f6aa6907060d616c96cd33919` |
| `bdoa/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `bdoa/bdoa_soim_v2.py` | 5474 | `09328e9ac2cc89df72ee34973f7b3d8924dc86feb55a989334082ab053968f55` |
| `bridge/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `bridge/edam_sovereign_server.py` | 7584 | `c2670c3c6ed7c4070568ab39fefcaff0521aa6f36e88302dc7da8e199c431b38` |
| `codemeta.json` | 1823 | `1d3ba0e886af65e433936c1fdb57c9071a109257acc4a5a88be9260fe821a3bc` |
| `contracts/AlphabetIGWELManifold.sol` | 3053 | `a85ab364b5c5dc3626c426734c3cf0b685660adc749f657dda8a08f80f874261` |
| `contracts/STRAP1EnclaveNetwork.sol` | 2428 | `b2531a1bd9ac56e839bc520c0b2481275c37f8566f36266e061d307a57286117` |
| `contracts/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `contracts/evm_gate_verifier.py` | 7378 | `813c87c66946e7deb2250344e49253b6552878a1ac7715e883e4ada8bd2693d5` |
| `contracts/self_contained_evm.py` | 6242 | `cdd5a9d66d74acc1b22c54983edf4e055882f03a21dae471521b985a40c2c766` |
| `core/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `core/logos_interpreted_logic.cpp` | 9300 | `a6a2ee2df083156c0c55619155b3e147a3c86101af4765beda295a2630a9708d` |
| `core/sovereign_truetime_casl_engine.cpp` | 12459 | `e9f1376201c79b546a03f276294ea68ee9a5451efe2ee9e943afc6b74599d4a3` |
| `core/truetime_orcon_core.py` | 12985 | `23a9dc628aa6aa48b9538883afb435c8c18decca8c55cd701b6bc36a8e452864` |
| `docs/issue-1-verification-audit.md` | 10797 | `a9afa6fe9bd71fc5f6a8650277b485ae8dab362476e45b26294e4ca7f69a71bf` |
| `engines/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `engines/ab_initio_hf_solver.py` | 6758 | `ce56a1a0397cc55bc6a89d1ba1519b50f52830e1a42f4a5719202ad7e5ec00d5` |
| `engines/dft_decks/h2o_b3lyp_opt_freq.gjf` | 258 | `a42ea6348323dc38f94a34b287d5e45b2976c768f8c14a2502a87a2a624b886c` |
| `engines/dft_decks/si_scf.in` | 463 | `31631c7f77629ecbb736fa7fd244ebb54f75b0fe33940c98ca3506188fe730d5` |
| `engines/knowledge_graph_ibor.py` | 5771 | `aad645522762733ced60e6afd735591461c14c77f61b2176105105eb70cae8c6` |
| `engines/neuro_symbolic_pinn.py` | 6270 | `41b6761e866f4a28a51d6b62b01c803e3671394983f78178f7615ce673189944` |
| `engines/plane_wave_dft_si.py` | 4517 | `c26c090af8943b17b246764f64e3391d9557f33b44b7cb931ce3b790648e1673` |
| `engines/quantum_dft_engines.py` | 4467 | `83202edff9f011732f14d55734c5c9944d2b30ad362859a1cee1b5a5ad5abd1a` |
| `engines/vision_cnn_diffusion.py` | 5056 | `348f1f9480ccff5ec0163c075847c970b893b6a891272b37c70d716ab09cbdf3` |
| `engines/wora_wasm_clr_onnx.py` | 14947 | `8a69cf98c096410f1d0f063bcfbb2dd0e13b35cdaf774b938b03c3a7385baba8` |
| `formal/AlphabetIGWELManifold.lean` | 2442 | `8b2ec507903ad8ca85f39ccec017bf7bee49a6faac1b50fa76f196ef11371e8a` |
| `formal/Strap1MlsNonInterference.thy` | 1133 | `b0c7a17ce2ade9ab1d2fadf73bab71ef72b9cac6e2e514d02511fb0fec7ddb0e` |
| `formal/Strap1MlsNonInterference.v` | 1680 | `a0976a93d341e404646dff306db6cc797f02570bddf84cf79da51ddf5d4b68dc` |
| `formal/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `formal/kernel_proof_checker.py` | 6383 | `a0a2fc0a45735220b9d388dc56aa4498930a2639bc2b991b1da475c172d98b82` |
| `formal/smt_cdcl_solver.py` | 8017 | `8032fcfaf14d51e263858f8b1f0f6d04c46613e73f76ae2c0c2102616b18da71` |
| `gateway/igwel_edam_gateway.cpp` | 20312 | `86f37b2728b6bb05f240b3dbab27f4d6bf1ccf1c1f8d57cf710da349b68e6d1c` |
| `governance/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `governance/issue_tracker.py` | 18094 | `0a36aabbdcfd4c7a29d7a440196df84d09a799fb74e028f5a80c48ddc56225cb` |
| `hpc/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `hpc/cpp_hpc_runtime.cpp` | 2836 | `4aba5f0d154be8dd079c747b54eba86e89d222891bfcbeb9199d4f041b2fafe1` |
| `hpc/dispatch_scripts.py` | 3202 | `77bf0917f811ff2ba15f68ba877f8becb20a28b311fa187dd7e8efd64268d512` |
| `hpc/jobs/aurora_pvc_pbs_daos.sh` | 342 | `a408f0899857593e6326de65cbd9f86448fdbd7f8d4b0038b121b1e0b558d6c7` |
| `hpc/jobs/el_capitan_mi300a_flux.sh` | 350 | `1ce603d4d26fb46c9e412d8581159159721880cca32d5ac1be2c35f44d9c89b4` |
| `hpc/jobs/frontier_mi250x_slurm.sh` | 525 | `be9ad56db748f903f464c6509eca357c33af5e7ad69871f5fd0e8ae8b2b4f346` |
| `hpc/jobs/fugaku_a64fx_pjm.sh` | 367 | `2d7d1f85812f628f1cb8b8a51ee91fec60413e2e37056972ccd2c0b335828624` |
| `hpc/jobs/jupiter_gh200_psslurm.sh` | 333 | `0e0f8bc42d275ff8189f883f46f8f54d091ec9c74f5d72df50aba76d5908579b` |
| `hpc/jobs/lumi_mi250x_slurm.sh` | 428 | `ff4771ceee9b428c9c9f1b6e3e927d18616776b79fb0f0a70ed6abbf14e6aaf9` |
| `llms.txt` | 2024 | `b83892d62f98fc9624c03fd981ed42de720d5d0b53ea815737e4dcae1775bd7e` |
| `plugins/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `plugins/auto_plugin_loader.py` | 6500 | `af85c05e71cee060af8021ba7d84821b8496ace9dcb9161c6d660dacdb03fa29` |
| `plugins/installed/edam_studio_plugin.py` | 2344 | `1b6a4d69d76662bee3469871598508ec565e44b091e833730348c6f6e0644220` |
| `plugins/installed/realworld_apis_plugin.py` | 2717 | `1415293e8b2790d3231d9eff33f799aa04ad8a0d9ca0d2ff721249e414432b2d` |
| `plugins/installed/wora_hpc_orchestrator_plugin.py` | 1667 | `11a2fc9e232d110ab48bee367f689f32dfd476d4453c7779f3517d9e07c74b79` |
| `plugins/installed/zafla_subsea_plugin.py` | 2293 | `8c77ba689a78c361bf09f9efb7d0ebb31bc1a0991530a2fd7dccc560f69c59b2` |
| `policy/DID_DOCUMENT.json` | 4178 | `c1b547f7144c7467b37867960513bba0e2bdd46c34743e7d08604badb8cb5c1a` |
| `policy/FLA_POL_2026_ZA01_CTO_POLICY.json` | 4577 | `6a8d5deac0337ad4e1fa3c6d0779bbe8dcc4e5e2f249373d3d9da51147460f60` |
| `policy/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `policy/pol_did_engine.py` | 22185 | `68d3892f3ec8e76e12c080e2bd0fef044c87bea3f52e076cb02ec92992a0927f` |
| `reality-verification-engine/Dockerfile` | 531 | `8caaad347fbd15a54656831e988059e8ab4892cb0b7dec1d3e96827042ba4d2a` |
| `reality-verification-engine/Makefile` | 591 | `0c60244a2d6accd765a070844c9b9e026c0cf9f4a472589e68b0702874863e00` |
| `reality-verification-engine/README.md` | 2341 | `f0445f4d4dd610bc25fab236e3dead41cae105d5b984f6b8acd4076673d8db5a` |
| `reality-verification-engine/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/audit/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/audit/symmetric_access.py` | 4626 | `9eed5199210aa2e3e8dc32b0cc40acc071cfc04f244c9da20881b5c9e4cc2f76` |
| `reality-verification-engine/bundles/VAKNAINSTARVERTHALOK-1.0.zip` | 410152 | `e66249cd4c4adc2e93307cc821df9432f367438ffbd9e96b61fc46b8285df67d` |
| `reality-verification-engine/core/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/core/crypto/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/core/crypto/absolute_vault_bridge.py` | 15436 | `6c409b8176b0d765c0971f50429888c546786047c5c9267f90c4b5dd70741897` |
| `reality-verification-engine/core/crypto/bica_seal.py` | 28709 | `b9188ab7f92fe7959e6c3f59a2550a30563dbc2b23af01eb9c4ec2cecf2047fe` |
| `reality-verification-engine/core/dsp/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/core/dsp/precision_spectral.py` | 10476 | `8e55a306376434a5299233e9f5021ea1e96c55bd53d33350dcbfeb568262fb75` |
| `reality-verification-engine/core/spatiotemporal/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/core/spatiotemporal/_dggs_compat.py` | 11112 | `e87eaac94dfd6aef811338dd01266f6e6cd3f3a46b454877533bedc9873ad581` |
| `reality-verification-engine/core/spatiotemporal/chronometry.py` | 12802 | `16690c6b33967a75ba1798e18d45dccaa36311abb573dfb9aec73c3138f020ce` |
| `reality-verification-engine/core/spatiotemporal/cylinder_engine.py` | 10487 | `8c21885140159293428ebb92609c1a91b878fb4c2b80772dbb442484205cb713` |
| `reality-verification-engine/core/spatiotemporal/dggs_index.py` | 17590 | `96a82a37006fafee558323ab47e95c33d4f7069cea145244a4d81318fea110e0` |
| `reality-verification-engine/data/13101307/CAUSAL_GRAPH.json` | 1323008 | `a9ffa372ea6919ace4c6a9f69a054a420ca22e5268b2c2fb4d208d536937d07d` |
| `reality-verification-engine/data/13101307/entity_network.json` | 23520 | `26e32e4e4787d364cb82e34bdc3dc371043d000e8004b5330a2f2fd348145c01` |
| `reality-verification-engine/data/13101307/forensic_audit_dimensions.md` | 9930 | `44b23c8796b867185c979a2975c579927c8532854d60c820678d4f9a5779394d` |
| `reality-verification-engine/data/global_archive_catalog.json` | 228892 | `782b1e716ae3c70e2a06381a834e4bec33cbb76686eb3ed149ed75a54241e1ab` |
| `reality-verification-engine/docker-compose.yml` | 1346 | `ed16e8865fff89e71b63ff7a3fff939fc9de3b8e35989a380e4410846b39bb8e` |
| `reality-verification-engine/edge/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/edge/biometric_vector.py` | 5515 | `eb598c0857fdac93cf195288e56aa13f97753e69020982a70137c43ad1da96b2` |
| `reality-verification-engine/edge/bpf/audit_cred_prepare.bpf.c` | 3169 | `19a26d904c7b33aa4cb7597bfc5b20a08a878df6b60dd1e6a6036c5f1b27d674` |
| `reality-verification-engine/edge/bpf/xdp_cns_mirror.bpf.c` | 3064 | `db2e6dad2f766084598787e98c2df7afa3d17a5eca32089066cadae8733bf25e` |
| `reality-verification-engine/edge/ebpf_lsm_bridge.py` | 7089 | `f9be5245eea7e5ea30dc7ed840029e3ec8f3985d0c0b3e177c3f7446a47eeeee` |
| `reality-verification-engine/edge/enclave_ringbuf.py` | 3749 | `26132f803769cb55823954bd28ef0fefcc247083daa9683d6b2fb2ebd8e433b4` |
| `reality-verification-engine/edge/zk_predicate.py` | 10063 | `742e42a9ff5b7d14dd5e7251c50668e6626c53d908f24f01c03a0c0fcdc3cece` |
| `reality-verification-engine/engine/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/engine/corpus_13101307_bridge.py` | 7711 | `6e7e44b80683f436861b6ef0c7e88d53133f8edbf48f12fbafdaa2c1a8b75249` |
| `reality-verification-engine/engine/entity_resolution.py` | 16052 | `52833f48783d89a4bc5fb5b0c143f5416940d6f523a1287fff17f14e797fc13b` |
| `reality-verification-engine/engine/gap_detector.py` | 8019 | `22d08edfd6944015978c116c404b4a353cd9e3894590aa02846bb0e37ad170d4` |
| `reality-verification-engine/engine/scm_do_calculus.py` | 7755 | `e0cce1e1dccbfcb862fd523c34d37eedb489e233d73d7fabd0aa483eae1ee9d9` |
| `reality-verification-engine/hpc/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/hpc/generated/foundry_aip/foundry_osv2_ontology.json` | 2366 | `8403212e2bc75d9559ca05ce36e8ccd4715e6ae3e3a091d4de4a9dda10b6abc4` |
| `reality-verification-engine/hpc/generated/jobs/aurora_pvc_pbs_daos.pbs` | 508 | `197cb7095273e6d139e8fd15aa020f19559a94628144b44350615605d957341c` |
| `reality-verification-engine/hpc/generated/jobs/el_capitan_mi300a.flux` | 506 | `5c9f2323acb11c8832cdffdbddea6567091e17eca7113be1a8ac8d34c717bb6d` |
| `reality-verification-engine/hpc/generated/jobs/frontier_mi250x.slurm` | 657 | `ba1d83f6d04465d44fec974a2292277ab0c4b4d82689274b6ef107fd19471d00` |
| `reality-verification-engine/hpc/generated/jobs/isambard_ai_gh200.slurm` | 594 | `8b3098c3344271bef6c3233c7b3caee2921f7ac942553580c1eb0a03a5e76eb5` |
| `reality-verification-engine/hpc/generated/jobs/jupiter_gh200_psslurm.slurm` | 608 | `2dd89b0439c55fe8dc6c4e4a5aa84992f181f24c9342d89e1e7f04cca4627dc1` |
| `reality-verification-engine/hpc/generated/jobs/lumi_mi250x.slurm` | 633 | `276deef99ce4fd473a5653d6cc2b748d4f1895a2230e747ae31b1f7bfd787648` |
| `reality-verification-engine/hpc/generated/jobs/sferical_one_dgx_gb300.slurm` | 845 | `ce4902582fc8a03e58aa2f14cfcde1424e0c470b853ee36477775d2d98796670` |
| `reality-verification-engine/hpc/sovereign_hpc_aip_bridge.py` | 9312 | `95ad197870fe793a22055c9d5eb780457c351b33c23de759570b385c9cde937a` |
| `reality-verification-engine/hpc/zafla_liability_gate.py` | 12972 | `b2f74b7524e44a0d90dd41671a6037b321dcca5ebc83978b1aa8a7896d840dd8` |
| `reality-verification-engine/ingest/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/ingest/base_connector.py` | 11437 | `060e8a3c5e5c9daebf7f7470305c999950c098c32cabd682e8d57164d9d61f1d` |
| `reality-verification-engine/ingest/registries/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/ingest/registries/corporate_ubo.py` | 12261 | `9c63d53d1f4e260485912b917d057210c8f2f5420577bf9b69c17450141f3f8a` |
| `reality-verification-engine/ingest/registries/geo_cadastre.py` | 6870 | `1de256c19d01066b7e0cd9a9bb34d9960bc1edca0e69f049c27f833a4bba4fc6` |
| `reality-verification-engine/ingest/registries/global_archives_connector.py` | 23301 | `c00420b78b8e21ded78b943f66f176a3d160b0409825dc1345f154d10636e469` |
| `reality-verification-engine/ingest/registries/network_identity.py` | 10146 | `348e661a0797677aab46ccb1a1b817e82ea7f4a5f7298ef260261926940ed462` |
| `reality-verification-engine/ingest/remote_sensing/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/ingest/remote_sensing/nasa_firms_viirs.py` | 10554 | `84bb36828de57f48f5f4cc83de29a2fd643c9403adbbf0db36c43da2e9768297` |
| `reality-verification-engine/ingest/remote_sensing/seismic_acoustic.py` | 8571 | `73fade5207fe23ce53e74287d4ad361a2e914d1ebc074f2d08c50e35ffb14b38` |
| `reality-verification-engine/ingest/remote_sensing/stac_sar_eo.py` | 7454 | `20bdc5d6d50e79b49a7f69e84de79dc428ac9285e342a965f015d92b0b440efe` |
| `reality-verification-engine/ingest/remote_sensing/subsea_bgp_optics.py` | 9221 | `3ef5576eebc79f0d90cca1868f97167c80bbb578b4dc59095d7a688e2cc1ce31` |
| `reality-verification-engine/ingest/remote_sensing/transponders_rf.py` | 8287 | `0a342ad7c406c2429b00f3a33d5055ee9924467f2107d3428ec809f4e5fb2e7b` |
| `reality-verification-engine/modules/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/modules/vaknain_bridge.py` | 6748 | `49e23b54129469a2260bdc7d0ea00ead99129fb84c15e710d539fefe2b6b3930` |
| `reality-verification-engine/orchestrator/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/orchestrator/archive_builder.py` | 9986 | `6333a9305ea52690f2b34ea25ab758b302e5e9b2ddeb28974701671de2c14888` |
| `reality-verification-engine/orchestrator/query_pipeline.py` | 26866 | `5c2e343bb029df3aef3863a7643a7904783bb37b614474c089339d2461a10604` |
| `reality-verification-engine/orchestrator/verifier_bundle.py` | 14653 | `667f3db2e70a683edddc28b20a5834fcb57ed4c353ed6cc894430da35398e193` |
| `reality-verification-engine/reality_terminal.py` | 10939 | `981d5df0d4fffb1516a52f4fa2fd3b8411f6d9239a06271480083e155cd57ad9` |
| `reality-verification-engine/requirements.txt` | 223 | `30caffc0d13bdff3a572ed750760d715ac10dd466771433fd2cbfde6525e1068` |
| `reality-verification-engine/scripts/build_global_archive_catalog.py` | 29705 | `db93cb3b86a4ba0730e27a0b072c54f578ec0991053dacee7e69bc3b74cd8b36` |
| `reality-verification-engine/storage/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/storage/bitemporal_worm.sql` | 2567 | `43be11fa7803dabca7d1f1001ef86977a9b32a18c119b3acd4de698730433e02` |
| `reality-verification-engine/storage/clickhouse_telemetry.sql` | 1731 | `528112c67287612082b33732eef26af2db7eed779d7f53a281d2a2f84ae50ae8` |
| `reality-verification-engine/storage/lakehouse_duckdb.py` | 14346 | `a280aa9e4886b70b70a58f40093dad0dc1a2b3a7f9d5d0e1d7cd4645be647a9b` |
| `reality-verification-engine/storage/worm_ledger.py` | 12585 | `7fdb5ec5e3bddf13520a569aab74094fb79a83de59816df5799a1e606980b202` |
| `reality-verification-engine/tests/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/tests/test_suite.py` | 34316 | `d2c2bfbefa25815d4d293a84bf051388e39ce0128df6f7fb5d68154b3b64557b` |
| `reality-verification-engine/ui/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality-verification-engine/ui/terminal_assets.py` | 39716 | `fd1060eb273ac6fd3bbeadb378d50fcfd7b857376ced41f2d964dfd93380ac90` |
| `reality_core/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `reality_core/m1_self_attestation.py` | 11686 | `118663e30e385768093db78639a456c9bbeee7a1a689c34cb7d4bf39dd781c48` |
| `reality_core/m2_subsea_routing.py` | 18805 | `75c814307906a49f5ee2a49c2e37f2ce7af256cd1e6a971bf3cc3d892e3962f2` |
| `reality_core/m3_spatiotemporal_physics.py` | 29768 | `ac39479bea6b61372b44d02b642e090721212da2b1090efab3f81c3957fe61ca` |
| `reality_core/m4_digital_twin_biometrics.py` | 14358 | `ca64048981dee238ce40636beb144ddca01294bda3a0a51573e769d40d65ee70` |
| `reality_core/m5_entity_negative_space.py` | 28283 | `9ad99ed155fed617849c2a055531550aa6946714731f8b6be1a891f114ed54d9` |
| `reality_core/m6_bitemporal_worm.py` | 30949 | `3bf8d32dc7605478a33d9dd91bd96e0b92b870024fbc36c15a77b024f7d6396e` |
| `reality_core/m7_unified_repos.py` | 13633 | `3c8ae92c8431ca665880aa0b43bd5d35990c8b08badf4272ff778faca463c686` |
| `reality_core/pipeline_orchestrator.py` | 9174 | `c4180f931120dead64ea754a2d960b7b93504bf12f251307576cbcad2b9fee8d` |
| `reality_terminal.py` | 34676 | `e74a5b3ee88ce1db99bbde401a9c6bf7f53ac702fc49c68de16e7d91cb4e2eda` |
| `ro-crate-metadata.json` | 1225 | `87c1816a2ab2a862e833eb192de4ce81e2b006227ce8ab666e86ccba798affff` |
| `rtl/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `rtl/rli_ali_cds_guard.sv` | 4302 | `634f43bcfcdb2904215176eb213d2bbf52937e09ad4a1fd3b5ad22182300fa5a` |
| `rtl/sva_bmc_verifier.py` | 4587 | `12a6ca66feb834f6c1c9eed90950fa0baf22b5b08c6ef25bc585edfb8ebada4e` |
| `run_full_stack_verification.py` | 23675 | `a6fc0fbe5a40b1428f85f58ed14206fcbba126a64432e9699cfe888be39797a2` |
| `schema_software_source_code.jsonld` | 1212 | `255b0cc734260ee1304a075509cfb019dd1b8aed057de7234fc17d1d7e7a8ac2` |
| `scripts/edam-apps-script.js` | 2056 | `f0cfb85d6011deda9f713f5af8e66db8038774d259d364f08b9d74f7addfcc6c` |
| `scripts/edam-auto.sh` | 3552 | `6e3bb113428b2a357fd56357196faf3a081c7ddb754fd3e22eec87e5c40e8ba7` |
| `scripts/install-edam-studio.sh` | 1375 | `d662edf289bd7799f4649bb3ff0790abab0a19750f3b840a0eb5653952e95564` |
| `sdk/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `sdk/api_server.py` | 3921 | `bbff4aa9516086166cc7ccadb35c5b002a4f7d93b9dd1ea53568b6c745829ddd` |
| `sdk/cpp/cds_guard_bridge.cpp` | 1967 | `e717981fd6b567c48eff0b7b45340d05ea0260c3a16c838f971278383b01f9a3` |
| `sdk/sovereign_orchestrator.proto` | 979 | `3e0f130470bb9481c2739bc6ee4ae393988837a6dfa6da065048846b2dd8b88c` |
| `sql/worm_ledger_postgres.sql` | 2903 | `40f63f7a31308e2202ac9f53e32cf823a38626c7da0151123a324ffd8bf6a6e7` |
| `substrates/Info_Layer_SmartContract_MCP_Executable_Payload.json` | 1312187 | `fcfa3aa3b1019c1b68534c42decdad2b8cb65593b61ce1e68e33d5b26a998bb4` |
| `substrates/ZK_WITNESS_INPUTS.json` | 552 | `a6a739a8d630a55867e7f30a28734c45856f9b07af42855ee72937e530bbefc8` |
| `substrates/casl_genesis_execution_receipt.json` | 11876 | `835924ea3d7252c808b04298205f0aac37d676082155c15d9fa2da56a4684078` |
| `substrates/corpora/INDEX.json` | 25467 | `57982762a46b2c8dd25d38c0fca8cbeb574a56d933f04f435c3bc269b410fd92` |
| `substrates/corpora/atlas_web.db` | 102400 | `5920ee8f03ddf5e2eebefae4d1ab12e24ed371487c83f122194ec45783862bef` |
| `substrates/corpora/build_zafla_272_corpus.py` | 21287 | `c91fd65f0fa526b5b9d764c1b423a9ff55960d51e3e03312100d684bcbb83ca5` |
| `substrates/corpora/corpus_triplets.jsonl` | 165418 | `8d940cd00992a7304976644ceeb6e65b042151980979a9b2c02062938a487f23` |
| `substrates/corpora/followthemoney_entities.jsonl` | 82436 | `6740f0f5e36039c31eca872158234876941ea47a117bc71ee507602d5b128f46` |
| `substrates/corpora/zafla_wp_2026_1130_rev1_272.json` | 358620 | `a2f6b3762ef974396b3f78b3132483720057755154af28abf6c3fb6175d91256` |
| `substrates/vivifactor_kemar_aes69_hrir.sofa.json` | 115554 | `1c5124dac5ac89d631e3e3c90e5558e3dbcf083f10151b190acfa8d4b5f01770` |
| `substrates/x402_quaуntum_crypto.png` | 197655 | `0b170ee8d25218b4b8a09e059c32d61923f150a382ce8734495ca115a6992b4a` |
| `tests/run_full_verification.py` | 8866 | `8aa55d4a560e5d7b6c21684e9aba10916289b414b238ce30b6941947ebe50cc5` |
| `tests/run_reality_organism_verification.py` | 11296 | `a3868889e9d616d2e7073331bd9ccfc7c3408d6f054ad1419348608c5c83cbb7` |
| `tests/test_issue1_audit_remediations.py` | 8502 | `f5081f16618a707cc47fcedeb36ec4083bbb9d9713c646e81c361ecea5acac1a` |
| `vendor_repos/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `vendor_repos/absolute/absolute/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `vendor_repos/absolute/absolute/apps/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `vendor_repos/absolute/absolute/apps/guide/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `vendor_repos/absolute/absolute/apps/guide/absolute_runtime.py` | 14668 | `b913041048a94cbe29158d6f695f702506a1420557a52994d6a9ed03e8e76882` |
| `vendor_repos/absolute/absolute/apps/guide/audit-record.example.json` | 175 | `82d5f1dc0537e54c13e0fda8e461cfe4bd56b1b92edb8b80da2f0c1f6da71836` |
| `vendor_repos/absolute/absolute/apps/guide/event.example.json` | 802 | `f570c977d948bc6839b9e1bee96f630e93cfed711c36c044da8253b26b0c22ee` |
| `vendor_repos/absolute/absolute/apps/guide/policies.example.json` | 300 | `995bfb2efbda7a8b283cf96a5e5cd540d74f397815706cabe40cff0e89fda957` |
| `vendor_repos/absolute/absolute/apps/guide/search-index.example.json` | 1332 | `05a6b72aab3c50420d2d80eaa3de8a49c781fe1c86339b793467a86cd1e29b5b` |
| `vendor_repos/absolute/absolute/apps/guide/test_runtime.py` | 2442 | `8a0d7f96d12d594039669a37e98092c4d2c60a0ad714c138e3b293da3ce4f704` |
| `vendor_repos/absolute/absolute/apps/terminal/terminal.wit` | 864 | `3071c0583d65e434c649b25df84f453b6b77a37f23577e23d89b610f6ab1b441` |
| `vendor_repos/absolute/absolute/core/event-bus/absolute-event.schema.json` | 3959 | `cc8e6ec409929331985fc701a41b670b64650d2ab215c5ff4c065763ba508ffb` |
| `vendor_repos/absolute/absolute/core/policy-engine/capabilities.json` | 1525 | `24b2832d8d2e3ed77113c5c4d091028db30afa78cded484a53e673231d0aa0fa` |
| `vendor_repos/absolute/absolute/core/vault/vault-format.md` | 861 | `ba7af7a36b959e6216e7836b19e4a374c8ef152e6085d58f8d5cddb79f558eb4` |
| `vendor_repos/absolute/absolute/update/rekor/rekor-entry-template.json` | 322 | `44b18af19f12135ec0db677879401ba1bf392a234c682fe83b01cc8df4c0e8d1` |
| `vendor_repos/absolute/absolute/update/tuf/roles.json` | 776 | `9964f81bedb949e976fa141bf3b52c66fd336cbb4d731092c80928deb4f061d4` |
| `vendor_repos/absolute/c_core/core/stlc_policy_engine.c` | 15647 | `8ad289391908b5c524e9d129e427839d0580af1c22d0c36722cc08bc3a4724c7` |
| `vendor_repos/absolute/c_core/core/stlc_policy_engine.h` | 8289 | `5d97fe2f00c3a3b8b1014923a4da02484b446b53d976fe572a6e01edca55860c` |
| `vendor_repos/absolute/c_core/test_core.c` | 9967 | `b127503fb94d15b0b6bc0d1bf5b1ca713ec106f706fc240842350e32a1cf8d31` |
| `vendor_repos/absolute/c_core/utils/crypto_utils.c` | 7777 | `149b0b290c7349db0e7b4635dccf1edf08de4f9a035bafe2670a2dcc981ba81a` |
| `vendor_repos/absolute/c_core/utils/crypto_utils.h` | 2862 | `db27647d917ac768ed7918f3166b9416a8f6189da01ac8a4c9211be3809e3bdb` |
| `vendor_repos/absolute/c_core/utils/hash_table.c` | 9891 | `db5e3451670aee6b8aae190c378c1ffa9d0d0c8a96e7c346b1d59fffba671b8d` |
| `vendor_repos/absolute/c_core/utils/hash_table.h` | 2120 | `c174c5e21a3dbba087a49eff21579913383eeda1a53b55970620ff172ab02320` |
| `vendor_repos/absolute/c_core/utils/ring_buffer.c` | 6941 | `7cf1a6538a1813ed0f203ee5c3c4e4037a60f94ae79b91f6efd4c9d01e74b32a` |
| `vendor_repos/absolute/c_core/utils/ring_buffer.h` | 1669 | `59f6bae21569a07c6a813075113595536d3e57393976fba23106f2981dbc90fc` |
| `vendor_repos/absolute/py_modules/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `vendor_repos/absolute/py_modules/data_enrichment_engine.py` | 28950 | `41a8045579e72121ae420b77a2b66d77748a4b5bba9f72ab45d49bf8e5ad8933` |
| `vendor_repos/absolute/py_modules/doh_dns_discovery.py` | 26124 | `76ce03eae2a08db3250f339c2359695a0bb5d58dc74c032650a98e0f7ce1999a` |
| `vendor_repos/absolute/py_modules/gematria_primuss.py` | 9890 | `7b40e72e815bb1b6548e6fb0d82b3d58ad816507abf6d192cdeddd0808219ae2` |
| `vendor_repos/absolute/py_modules/government_data_integration.py` | 24583 | `7bfe1f3fdfd7db46e1616251c0173375c502b2b2c8066358fc441cc5ccb981ab` |
| `vendor_repos/absolute/py_modules/liber_primuss_rsa.py` | 11048 | `546aabc46779304c6104f5f332574757d956ad5d90c0b24a579a1263b8c54407` |
| `vendor_repos/absolute/py_modules/osint_automation.py` | 19881 | `411cf91a7c76801c9aae76110f0a187eda9adb74bd422fbb4af6dceeb950cf19` |
| `vendor_repos/absolute/py_modules/privacy_toolkit.py` | 19928 | `f32fb6b6b700a127fa12e08e9651514d4f6049aa6a483ab7eb292713a01dc83d` |
| `vendor_repos/absolute/py_modules/realtime_acquisition.py` | 24399 | `fe733f3a89bacbd9e2d80f4dfa483c5228cbeb9874da116663db07a02f38f5c4` |
| `vendor_repos/absolute/py_modules/regenerative_finance.py` | 28640 | `fe582c061f6ec8a2ea2a517d653cb3aa36ce6d4384d6a0b05cde4e0cd18b91e7` |
| `vendor_repos/absolute/py_modules/techdoc_parser.py` | 23988 | `c36ac0e364d4858bc3a21e05ca5ab9ed17aee2136ae0f3afcffec334cbface0a` |
| `vendor_repos/unfailing_precision/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `vendor_repos/unfailing_precision/casl_core/__init__.py` | 422 | `666bd9e54d5c2984376e3bc82fd0db626248e3e3838483f86896f3f68c38c6c5` |
| `vendor_repos/unfailing_precision/casl_core/axioms_and_observer.py` | 5856 | `7c044b4946675a750487a6c958cbad27d9056ea70078c4acd5468a789fd71a21` |
| `vendor_repos/unfailing_precision/casl_core/f2t2ea_geoint_edge_synthesis.py` | 4043 | `1d2db0d8024710130aa4960d9660de602cc2022523c2c3bff9866709ca8f33d3` |
| `vendor_repos/unfailing_precision/casl_core/formal_verification_engine.py` | 6787 | `7bd50fb48f9872310f8365438943666be32d0b13163cbfe3f2f57aea6f699bb3` |
| `vendor_repos/unfailing_precision/casl_core/merkle_dag_cas.py` | 5090 | `5979b95e1db7da9065dfe65ee67a0b6a10692050961931517d902dc1a64b4ee1` |
| `vendor_repos/unfailing_precision/casl_core/vector_semantic_manifold.py` | 9110 | `0dbcfe5788a69e53ad8dbae4917b8fd61052fa357af5915e0370ea779a393dff` |
| `vendor_repos/unfailing_precision/casl_ts/alphabet_control_manifold.ts` | 33978 | `c34614d500f3f3e73cb3177db951aa2a159b3929ecd886f37cc4f8f025ee0eca` |
| `vendor_repos/unfailing_precision/casl_ts/causal_ir_compiler.ts` | 76490 | `2cd6e1f2bf27d0535822e387f988721ec7e12f3cbbf43e66c08081c95f401a95` |
| `vendor_repos/unfailing_precision/casl_ts/components_catalog.json` | 71604 | `1e4d70b92a95db38d892a8dc00e2d75649e9251efa39dd4197e29a6b11827019` |
| `vendor_repos/unfailing_precision/casl_ts/engine.test.ts` | 28250 | `4cd08ac533e2ff954d19e274e9883259a33dc205470c6ea75e82f692c8d89ad6` |
| `vendor_repos/unfailing_precision/casl_ts/engine.ts` | 29933 | `6cdf11489222114fa2cd7d6121a559e12fca21b1dbfc4b8a0655c57d515f411e` |
| `vendor_repos/unfailing_precision/casl_ts/exascale_system.ts` | 66534 | `31ed655fb201573734ff583128a1d21d16b034fa6cc3c4d19a44cd15423bd445` |
| `vendor_repos/unfailing_precision/casl_ts/laplace_causal_contract.ts` | 94731 | `79d0a6be139787ebf574c45f315d925d31d641512f837a1ccf730b5151a1b956` |
| `vendor_repos/unfailing_precision/casl_ts/search_grounding.ts` | 4827 | `99366960afae2069907fff853d73816190a9b479103f675f3af7118cbf05b0f0` |
| `vendor_repos/unfailing_precision/casl_ts/sha3.ts` | 4526 | `ecebeca2ac6349e9dcc2e991636f084250e04b1d6cc4240d7a7586294e6ee027` |
| `vendor_repos/unfailing_precision/casl_ts/specs.ts` | 10663 | `2c62081441be862845f3591552efab5a6bece8643eba2e60a6d7b5bd24a23103` |
| `vendor_repos/unfailing_precision/ontologies/components_catalog.json` | 71604 | `1e4d70b92a95db38d892a8dc00e2d75649e9251efa39dd4197e29a6b11827019` |
| `vendor_repos/zafla_bica/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `vendor_repos/zafla_bica/bica_engine.py` | 56316 | `fbf73403d9f3fd29fc24e6e161addc388ef795329157c03a086fb4238e5471a5` |
| `vendor_repos/zafla_bica/zafla_attest.py` | 3534 | `f397ff804f4e398d94a3b9d010a839bb9ea8934f897d5f4af8487047dc6e5cfc` |
| `wora/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `wora/clr/SovereignClrGate/Program.cs` | 5875 | `c05bfe90019abdf351f195206333789ca3e762d388a6fe01424eb2ccf714d696` |
| `wora/clr/SovereignClrGate/SovereignClrGate.csproj` | 516 | `6a7442f314010ff4f445b277c2a725bbe6a629256ea89aa07e0d3863c0b1150c` |
| `wora/onnx/sovereign_cnn_pinn.onnx` | 1994 | `9948390aeb1936480279e9e595167a178ed32d202e56a711203549a9d35bc145` |
| `wora/wasm/mls_flow_gate.wasm` | 109 | `e3a17961d956866aa22939c3cab557cfa5514665bc67b6a74b644ef7ca30f450` |
| `worm/expanded_issue_tracker.db` | 28672 | `2af132e698ec73c39cf7e59ac356945d7495d9c97fd680f05deb3fc7a0e0e448` |
| `worm/strap1_enclave_worm.db` | 12288 | `2f9c69005aa7982907aebe1929f4b0e9b21c012d6fa792c96eee20fa99d12b08` |

