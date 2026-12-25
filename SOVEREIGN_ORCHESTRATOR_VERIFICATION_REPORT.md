# Sovereign AI-HPC Orchestration Layer — Full-Function Activation (`424242-HPC`) Verification Report

- **Integration Level**: `Production-Grade / Zero-Simulation`
- **Approving Council**: `Galactic Hyperspace Planning Council — 424242 HPC`
- **System Architect / Ontologic Cause / CTO**: `Davyd Kochuhur / Zero Azimuth / Vivifactor <raresoundbox@gmail.com>`
- **GAIA ID**: `105528686593829564837` | **Policy (`POL`)**: `FLA-POL-2026-ZA01`
- **Primary W3C DID**: `did:web:github.com:Daothecreator:VAKNAINSTARVERTHALOK`
- **W3C `did:key` (Ed25519)**: `did:key:z6Mkw41YumZuCaRG7sSyr43tCkVUCLfV4a9EKEaPcDuxk9Jh`
- **Timestamp (UTC)**: `2026-12-03T02:01:14Z`
- **Verified Artifacts**: `165` files
- **Binary SHA-256 Merkle Root**: `5e383677885e2a1d703b74c5befb98ab8fc00879c84641eb22e5102fdd671cea`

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
| **C++20 Multi-Thread HPC** | `hpc/cpp_hpc_runtime.cpp` + 6 Exascale Decks | `256x256` DGEMM on `2` threads: `8.42 GFLOPS`, err `0` | PASS |
| **C++20 TrueTime & ReBAC** | `sovereign_truetime_casl_engine.cpp` + `logos_interpreted_logic.cpp` | Marzullo quorum `[1004,1009]`, 2PC `s1 < s2`, Zanzibar GAIA `105528686593829564837` `true` | PASS |
| **C11 ZAFLA Subsea & TPM2** | `zafla_ringbuf_bridge.c` + `zafla_attestation_engine.c` | 3/3 MAREA/BRUSA/TELXIUS frames chained; TPM2 ESYS binary `26200` B | PASS |
| **Neuro-Symbolic + PINN** | `engines/neuro_symbolic_pinn.py` | FOL acc `1.0`; Helmholtz PINN $L^2$ error `2.95e-04` | PASS |
| **CNN + Protein Diffusion** | `engines/vision_cnn_diffusion.py` | CNN softmax `[1.0, 1.0]`; 22-aa $C_\alpha$ bond `3.7643 A` | PASS |
| **KG/DL + IBOR Ledger** | `engines/knowledge_graph_ibor.py` | DL forward/backward `True`; ACT/360 accrued `361470.71` | PASS |
| **OpenQASM 3.0 Quantum** | `engines/quantum_dft_engines.py` | Bell state $P(00)=0.5, P(11)=0.5$, entropy `1.0` bit | PASS |
| **BDOA-SOIM v2.0** | `bdoa/bdoa_soim_v2.py` | MI `0.757708` bits, MERA defect `6.29e-15` | PASS |
| **CTO POL & W3C DID** | `policy/pol_did_engine.py` | Ed25519 JCS proofs verified (`DID` `2acb14677f7149dd...`, `POL` `4fee340038aa2954...`) | PASS |
| **Expanded Issue Tracker** | `governance/issue_tracker.py` (WORM SQLite3) | `10` signed layer issues, `SQLSTATE 55000` verified, head `3d3c50a1c97f68e2...` | PASS |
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
| `.gitignore` | 434 | `5341524a854e62e2fc55a59e40990e6ff54b2558b730b158cc793044b38653cf` |
| `GOVERNANCE.md` | 2138 | `185390cb468308f008c883e393b84d5ebb5a0ce1167b31881942764f608546b4` |
| `LICENSE` | 1211 | `6b0382b16279f26ff69014300541967a356a666eb0b91b422f6862f6b7dad17e` |
| `Makefile` | 2168 | `be5dfdb322baf8605606c4b7f9c3a277feb296f7250451af0ed98eb65a7256a1` |
| `README.md` | 4846 | `ea65296fcc22133d92de0f0920b5bcb9acb09da9cf6e71677501fd585b9f03be` |
| `__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `attestation/zafla_attestation_engine.c` | 15122 | `0ec4bae2278b2348c6ceb6a8a5d1f2292a27684738af0efdfe682c0b19035cf0` |
| `attestation/zafla_ringbuf_bridge.c` | 12901 | `f21932bb72e263112bc03a05d07d8ab8bc3e2d5f6aa6907060d616c96cd33919` |
| `bdoa/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `bdoa/bdoa_soim_v2.py` | 5474 | `09328e9ac2cc89df72ee34973f7b3d8924dc86feb55a989334082ab053968f55` |
| `bridge/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `bridge/edam_sovereign_server.py` | 7584 | `c2670c3c6ed7c4070568ab39fefcaff0521aa6f36e88302dc7da8e199c431b38` |
| `contracts/AlphabetIGWELManifold.sol` | 3053 | `a85ab364b5c5dc3626c426734c3cf0b685660adc749f657dda8a08f80f874261` |
| `contracts/STRAP1EnclaveNetwork.sol` | 2428 | `b2531a1bd9ac56e839bc520c0b2481275c37f8566f36266e061d307a57286117` |
| `contracts/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `contracts/evm_gate_verifier.py` | 7378 | `813c87c66946e7deb2250344e49253b6552878a1ac7715e883e4ada8bd2693d5` |
| `contracts/self_contained_evm.py` | 6242 | `cdd5a9d66d74acc1b22c54983edf4e055882f03a21dae471521b985a40c2c766` |
| `core/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `core/logos_interpreted_logic.cpp` | 9300 | `a6a2ee2df083156c0c55619155b3e147a3c86101af4765beda295a2630a9708d` |
| `core/sovereign_truetime_casl_engine.cpp` | 12459 | `e9f1376201c79b546a03f276294ea68ee9a5451efe2ee9e943afc6b74599d4a3` |
| `core/truetime_orcon_core.py` | 12985 | `23a9dc628aa6aa48b9538883afb435c8c18decca8c55cd701b6bc36a8e452864` |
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
| `governance/issue_tracker.py` | 15151 | `151885939e772c285e6e649478c6f07d70fa94e84ef1d26ab4377ad5fa16ba12` |
| `hpc/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `hpc/cpp_hpc_runtime.cpp` | 2836 | `4aba5f0d154be8dd079c747b54eba86e89d222891bfcbeb9199d4f041b2fafe1` |
| `hpc/dispatch_scripts.py` | 3202 | `77bf0917f811ff2ba15f68ba877f8becb20a28b311fa187dd7e8efd64268d512` |
| `hpc/jobs/aurora_pvc_pbs_daos.sh` | 342 | `a408f0899857593e6326de65cbd9f86448fdbd7f8d4b0038b121b1e0b558d6c7` |
| `hpc/jobs/el_capitan_mi300a_flux.sh` | 350 | `1ce603d4d26fb46c9e412d8581159159721880cca32d5ac1be2c35f44d9c89b4` |
| `hpc/jobs/frontier_mi250x_slurm.sh` | 525 | `be9ad56db748f903f464c6509eca357c33af5e7ad69871f5fd0e8ae8b2b4f346` |
| `hpc/jobs/fugaku_a64fx_pjm.sh` | 367 | `2d7d1f85812f628f1cb8b8a51ee91fec60413e2e37056972ccd2c0b335828624` |
| `hpc/jobs/jupiter_gh200_psslurm.sh` | 333 | `0e0f8bc42d275ff8189f883f46f8f54d091ec9c74f5d72df50aba76d5908579b` |
| `hpc/jobs/lumi_mi250x_slurm.sh` | 428 | `ff4771ceee9b428c9c9f1b6e3e927d18616776b79fb0f0a70ed6abbf14e6aaf9` |
| `plugins/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `plugins/auto_plugin_loader.py` | 6500 | `af85c05e71cee060af8021ba7d84821b8496ace9dcb9161c6d660dacdb03fa29` |
| `plugins/installed/edam_studio_plugin.py` | 2344 | `1b6a4d69d76662bee3469871598508ec565e44b091e833730348c6f6e0644220` |
| `plugins/installed/realworld_apis_plugin.py` | 2717 | `1415293e8b2790d3231d9eff33f799aa04ad8a0d9ca0d2ff721249e414432b2d` |
| `plugins/installed/wora_hpc_orchestrator_plugin.py` | 1667 | `11a2fc9e232d110ab48bee367f689f32dfd476d4453c7779f3517d9e07c74b79` |
| `plugins/installed/zafla_subsea_plugin.py` | 2293 | `8c77ba689a78c361bf09f9efb7d0ebb31bc1a0991530a2fd7dccc560f69c59b2` |
| `policy/DID_DOCUMENT.json` | 3875 | `04cfc7baee925a93ac1169aebaed28fb33fbd293e258589712aeab75643e9e7d` |
| `policy/FLA_POL_2026_ZA01_CTO_POLICY.json` | 4508 | `f0daa7adac37616e00a9620878e1ff48c81b7bef080f06e012dac2d6879bbe52` |
| `policy/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `policy/pol_did_engine.py` | 15178 | `bee59a3b59397cc4a4cf4c1a2fc481f605a2517c8de9449f9d19637e3dca3cf8` |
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
| `rtl/__init__.py` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `rtl/rli_ali_cds_guard.sv` | 4302 | `634f43bcfcdb2904215176eb213d2bbf52937e09ad4a1fd3b5ad22182300fa5a` |
| `rtl/sva_bmc_verifier.py` | 4587 | `12a6ca66feb834f6c1c9eed90950fa0baf22b5b08c6ef25bc585edfb8ebada4e` |
| `run_full_stack_verification.py` | 23347 | `8965ce0a871ecdaa894c794ff985808b98901e5aa73982349ff69e818895c6d6` |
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
| `vendor_repos/absolute/py_modules/data_enrichment_engine.py` | 28874 | `5a8935c03514907d0442de8d46c58c8f88a58e9db29b379818fc3bc9a47f6737` |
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
| `worm/reality_bitemporal_worm.db` | 4096 | `e3ba06536f7dbba337dee3c1c5f01b43660ce276abb54c5cee2d5defc5b970aa` |
| `worm/strap1_enclave_worm.db` | 12288 | `2f9c69005aa7982907aebe1929f4b0e9b21c012d6fa792c96eee20fa99d12b08` |
