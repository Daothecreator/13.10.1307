#!/usr/bin/env python3
"""
Platform-Independent WORA (Write Once, Run Anywhere) Execution Fabric:
  1. WebAssembly (Wasm 1.0 Binary Bytecode) — compiled deterministically to
     wora/wasm/mls_flow_gate.wasm and executed across TWO independent Wasm engines:
       a) Bytecode Alliance Wasmtime JIT (exhaustive 16,384 MLS + 8 Muller-C states)
       b) Google V8 WebAssembly via Node.js 22 (cross-VM parity check)
  2. .NET Common Language Runtime (ECMA-335 CIL / CoreCLR 10.0) — compiled via
     dotnet SDK into SovereignClrGate.dll and verified bit-for-bit against Solidity
     STRAP1EnclaveNetwork SHA-256 WORM receipts.
  3. Open Neural Network Exchange (ONNX Opset 18 + ONNX Runtime) — constructs,
     type-checks (onnx.checker), serializes wora/onnx/sovereign_cnn_pinn.onnx,
     and executes on onnxruntime CPUExecutionProvider with <1e-6 NumPy parity.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import onnx
from onnx import TensorProto, helper
import onnxruntime as ort
import wasmtime


def _uleb128(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        if n != 0:
            byte |= 0x80
        out.append(byte)
        if n == 0:
            break
    return bytes(out)


def _wasm_section(section_id: int, payload: bytes) -> bytes:
    return bytes([section_id]) + _uleb128(len(payload)) + payload


def _encode_str(s: str) -> bytes:
    raw = s.encode("utf-8")
    return _uleb128(len(raw)) + raw


def build_mls_flow_wasm_binary(out_path: Path) -> bytes:
    """
    Deterministically emits a spec-compliant W3C WebAssembly 1.0 binary module exporting:
      - checkMlsFlow(sDv, sMask, sTier, tDv, tMask, tTier, strapsoCosigned: i32) -> i32
      - mullerC(a, b, y: i32) -> i32
    """
    # Section 1: Type section (2 function signatures)
    # Type 0: (i32 x 7) -> (i32)
    sig0 = b"\x60\x07" + (b"\x7f" * 7) + b"\x01\x7f"
    # Type 1: (i32 x 3) -> (i32)
    sig1 = b"\x60\x03" + (b"\x7f" * 3) + b"\x01\x7f"
    type_sec = _wasm_section(1, _uleb128(2) + sig0 + sig1)

    # Section 3: Function section (func 0 -> type 0, func 1 -> type 1)
    func_sec = _wasm_section(3, _uleb128(2) + b"\x00\x01")

    # Section 7: Export section
    exp0 = _encode_str("checkMlsFlow") + b"\x00\x00"
    exp1 = _encode_str("mullerC") + b"\x00\x01"
    export_sec = _wasm_section(7, _uleb128(2) + exp0 + exp1)

    # Section 10: Code section
    # Body 0: checkMlsFlow(0:sDv, 1:sMask, 2:sTier, 3:tDv, 4:tMask, 5:tTier, 6:cosign)
    #   ((!sDv) | tDv) & ((sMask & tMask) == sMask) & (sTier <=_u tTier) | cosign
    body0_ops = bytes([
        0x00,        # 0 local declarations
        0x20, 0x00,  # local.get 0 (sDv)
        0x45,        # i32.eqz (!sDv)
        0x20, 0x03,  # local.get 3 (tDv)
        0x72,        # i32.or  (dvDom)
        0x20, 0x01,  # local.get 1 (sMask)
        0x20, 0x04,  # local.get 4 (tMask)
        0x71,        # i32.and
        0x20, 0x01,  # local.get 1 (sMask)
        0x46,        # i32.eq  (maskSub)
        0x71,        # i32.and (dvDom & maskSub)
        0x20, 0x02,  # local.get 2 (sTier)
        0x20, 0x05,  # local.get 5 (tTier)
        0x4C,        # i32.le_u (tierDom)
        0x71,        # i32.and (labelDominates)
        0x20, 0x06,  # local.get 6 (strapsoCosigned)
        0x72,        # i32.or  (allowed)
        0x0B,        # end
    ])
    body0 = _uleb128(len(body0_ops)) + body0_ops

    # Body 1: mullerC(0:a, 1:b, 2:y) -> (a & b) | ((a | b) & y)
    body1_ops = bytes([
        0x00,        # 0 local declarations
        0x20, 0x00,  # local.get 0 (a)
        0x20, 0x01,  # local.get 1 (b)
        0x71,        # i32.and
        0x20, 0x00,  # local.get 0 (a)
        0x20, 0x01,  # local.get 1 (b)
        0x72,        # i32.or
        0x20, 0x02,  # local.get 2 (y)
        0x71,        # i32.and
        0x72,        # i32.or
        0x0B,        # end
    ])
    body1 = _uleb128(len(body1_ops)) + body1_ops
    code_sec = _wasm_section(10, _uleb128(2) + body0 + body1)

    wasm_bytes = b"\x00asm\x01\x00\x00\x00" + type_sec + func_sec + export_sec + code_sec
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(wasm_bytes)
    return wasm_bytes


def verify_wasm_multi_runtime(wasm_path: Path) -> Dict[str, Any]:
    wasm_bytes = build_mls_flow_wasm_binary(wasm_path)
    wasm_sha256 = hashlib.sha256(wasm_bytes).hexdigest()

    # Engine 1: Bytecode Alliance Wasmtime JIT
    store = wasmtime.Store()
    module = wasmtime.Module.validate(store.engine, wasm_bytes)
    assert module is None  # validate raises on invalid module
    compiled = wasmtime.Module(store.engine, wasm_bytes)
    instance = wasmtime.Instance(store, compiled, [])
    exports = instance.exports(store)
    fn_mls = exports["checkMlsFlow"]
    fn_muller = exports["mullerC"]

    mls_states = 0
    for s_dv in (0, 1):
        for t_dv in (0, 1):
            for s_mask in range(16):
                for t_mask in range(16):
                    for s_tier in range(4):
                        for t_tier in range(4):
                            for cosign in (0, 1):
                                res = int(fn_mls(store, s_dv, s_mask, s_tier, t_dv, t_mask, t_tier, cosign))
                                dom = int(((not s_dv) or t_dv) and ((s_mask & t_mask) == s_mask) and (s_tier <= t_tier))
                                expected = 1 if (cosign or dom) else 0
                                assert res == expected, f"Wasmtime MLS mismatch: {res} != {expected}"
                                mls_states += 1

    muller_states = 0
    for a in (0, 1):
        for b in (0, 1):
            for y in (0, 1):
                res = int(fn_muller(store, a, b, y))
                expected = a if (a == b) else y
                assert res == expected
                muller_states += 1

    # Engine 2: Google V8 WebAssembly via Node.js 22
    node_script = (
        "const fs = require('fs');"
        f"const buf = fs.readFileSync({json.dumps(str(wasm_path))});"
        "WebAssembly.instantiate(buf).then(({instance}) => {"
        "  const {checkMlsFlow, mullerC} = instance.exports;"
        "  const r0 = checkMlsFlow(1, 3, 1, 1, 15, 2, 0);"
        "  const r1 = checkMlsFlow(1, 3, 1, 0, 1, 0, 0);"
        "  const r2 = checkMlsFlow(1, 3, 1, 0, 1, 0, 1);"
        "  const mc = mullerC(1, 0, 1) === 1 && mullerC(1, 0, 0) === 0 && mullerC(1, 1, 0) === 1;"
        "  console.log(JSON.stringify({v8_r0: r0, v8_r1: r1, v8_r2: r2, v8_muller_ok: mc, node: process.version}));"
        "});"
    )
    v8_out = json.loads(subprocess.check_output(["node", "-e", node_script], text=True).strip())
    assert v8_out["v8_r0"] == 1 and v8_out["v8_r1"] == 0 and v8_out["v8_r2"] == 1 and v8_out["v8_muller_ok"] is True

    return {
        "wasm_binary_path": str(wasm_path.name),
        "wasm_bytes": len(wasm_bytes),
        "wasm_sha256": wasm_sha256,
        "wasmtime_mls_states_verified": mls_states,
        "wasmtime_muller_states_verified": muller_states,
        "v8_node_version": v8_out["node"],
        "cross_vm_parity": True,
    }


def verify_dotnet_clr_runtime(clr_project_dir: Path, expected_evm_route0_receipt: str) -> Dict[str, Any]:
    env = os.environ.copy()
    env["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1"
    env["DOTNET_NOLOGO"] = "1"
    env["DOTNET_SKIP_FIRST_TIME_EXPERIENCE"] = "1"

    csproj = clr_project_dir / "SovereignClrGate.csproj"
    subprocess.run(
        ["dotnet", "build", str(csproj), "-c", "Release", "--nologo", "-v", "quiet"],
        check=True,
        env=env,
        stdout=subprocess.DEVNULL,
    )
    dll_path = clr_project_dir / "bin" / "Release" / "net10.0" / "SovereignClrGate.dll"
    assert dll_path.exists(), f"Missing compiled CIL assembly: {dll_path}"

    raw_out = subprocess.check_output(["dotnet", str(dll_path)], text=True, env=env).strip()
    clr_res = json.loads(raw_out)
    assert clr_res["clr_verified"] is True
    assert clr_res["route0_worm_receipt"] == expected_evm_route0_receipt, (
        f"CLR vs EVM SHA-256 WORM receipt mismatch: {clr_res['route0_worm_receipt']} != {expected_evm_route0_receipt}"
    )
    clr_res["cil_dll_sha256"] = hashlib.sha256(dll_path.read_bytes()).hexdigest()
    clr_res["evm_worm_receipt_parity"] = True
    return clr_res


def build_and_verify_onnx_graph(onnx_path: Path) -> Dict[str, Any]:
    """
    Builds a dual-branch Scientific Vision CNN + PINN Feature Residual ONNX model (Opset 18),
    checks static graph validity via onnx.checker, runs inference on ONNX Runtime,
    and verifies <1e-6 numerical parity against independent NumPy contractions.
    """
    rng = np.random.default_rng(424242)

    # Branch 1 weights: [B, 1, 8, 8] -> Conv(3x3, pad=1, out=4) -> Relu -> MaxPool(2x2, stride=2) -> [B, 4, 4, 4] -> Reshape([B, 64]) -> Gemm(64->3) -> Softmax
    w_conv = rng.normal(0.0, 0.25, size=(4, 1, 3, 3)).astype(np.float32)
    b_conv = rng.normal(0.0, 0.05, size=(4,)).astype(np.float32)
    w_cls = rng.normal(0.0, 0.2, size=(64, 3)).astype(np.float32)
    b_cls = rng.normal(0.0, 0.05, size=(3,)).astype(np.float32)

    # Branch 2 weights (PINN coordinate spectral feature head): [B, 2] -> Gemm(2->16) -> Tanh -> Gemm(16->1)
    w_p1 = rng.normal(0.0, 0.5, size=(2, 16)).astype(np.float32)
    b_p1 = np.zeros((16,), dtype=np.float32)
    w_p2 = rng.normal(0.0, 0.3, size=(16, 1)).astype(np.float32)
    b_p2 = np.zeros((1,), dtype=np.float32)

    shape_flat = np.array([-1, 64], dtype=np.int64)

    initializers = [
        helper.make_tensor("W_conv", TensorProto.FLOAT, w_conv.shape, w_conv.flatten().tolist()),
        helper.make_tensor("B_conv", TensorProto.FLOAT, b_conv.shape, b_conv.flatten().tolist()),
        helper.make_tensor("W_cls", TensorProto.FLOAT, w_cls.shape, w_cls.flatten().tolist()),
        helper.make_tensor("B_cls", TensorProto.FLOAT, b_cls.shape, b_cls.flatten().tolist()),
        helper.make_tensor("W_p1", TensorProto.FLOAT, w_p1.shape, w_p1.flatten().tolist()),
        helper.make_tensor("B_p1", TensorProto.FLOAT, b_p1.shape, b_p1.flatten().tolist()),
        helper.make_tensor("W_p2", TensorProto.FLOAT, w_p2.shape, w_p2.flatten().tolist()),
        helper.make_tensor("B_p2", TensorProto.FLOAT, b_p2.shape, b_p2.flatten().tolist()),
        helper.make_tensor("shape_flat", TensorProto.INT64, shape_flat.shape, shape_flat.tolist()),
    ]

    nodes = [
        helper.make_node("Conv", ["image_in", "W_conv", "B_conv"], ["conv_out"], kernel_shape=[3, 3], pads=[1, 1, 1, 1]),
        helper.make_node("Relu", ["conv_out"], ["relu_out"]),
        helper.make_node("MaxPool", ["relu_out"], ["pool_out"], kernel_shape=[2, 2], strides=[2, 2]),
        helper.make_node("Reshape", ["pool_out", "shape_flat"], ["flat_out"]),
        helper.make_node("Gemm", ["flat_out", "W_cls", "B_cls"], ["logits_out"]),
        helper.make_node("Softmax", ["logits_out"], ["class_probs"], axis=1),
        helper.make_node("Gemm", ["pde_coords", "W_p1", "B_p1"], ["pinn_h1"]),
        helper.make_node("Tanh", ["pinn_h1"], ["pinn_act"]),
        helper.make_node("Gemm", ["pinn_act", "W_p2", "B_p2"], ["pinn_field"]),
    ]

    graph = helper.make_graph(
        nodes,
        "SovereignWoraCnnPinnGraph",
        inputs=[
            helper.make_tensor_value_info("image_in", TensorProto.FLOAT, [None, 1, 8, 8]),
            helper.make_tensor_value_info("pde_coords", TensorProto.FLOAT, [None, 2]),
        ],
        outputs=[
            helper.make_tensor_value_info("class_probs", TensorProto.FLOAT, [None, 3]),
            helper.make_tensor_value_info("pinn_field", TensorProto.FLOAT, [None, 1]),
        ],
        initializer=initializers,
    )

    model = helper.make_model(graph, producer_name="Sovereign-AI-HPC-Orchestrator-424242", opset_imports=[helper.make_opsetid("", 18)])
    model.ir_version = 9
    onnx.checker.check_model(model, full_check=True)

    onnx_path.parent.mkdir(parents=True, exist_ok=True)
    onnx.save_model(model, str(onnx_path))
    onnx_bytes = onnx_path.read_bytes()

    # Execute on ONNX Runtime
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    x_img = rng.normal(0.0, 1.0, size=(4, 1, 8, 8)).astype(np.float32)
    x_crd = rng.uniform(-1.0, 1.0, size=(4, 2)).astype(np.float32)
    ort_probs, ort_pinn = sess.run(["class_probs", "pinn_field"], {"image_in": x_img, "pde_coords": x_crd})

    # Independent NumPy reference verification
    # Conv2D (pad=1, 3x3)
    padded = np.pad(x_img, ((0, 0), (0, 0), (1, 1), (1, 1)), mode="constant")
    ref_conv = np.zeros((4, 4, 8, 8), dtype=np.float32)
    for b in range(4):
        for oc in range(4):
            acc = np.zeros((8, 8), dtype=np.float32)
            for ic in range(1):
                for kh in range(3):
                    for kw in range(3):
                        acc += padded[b, ic, kh:kh + 8, kw:kw + 8] * w_conv[oc, ic, kh, kw]
            ref_conv[b, oc] = np.maximum(0.0, acc + b_conv[oc])
    # MaxPool 2x2 stride 2
    ref_pool = ref_conv.reshape(4, 4, 4, 2, 4, 2).max(axis=(3, 5))
    ref_logits = ref_pool.reshape(4, 64) @ w_cls + b_cls
    exp_logits = np.exp(ref_logits - ref_logits.max(axis=1, keepdims=True))
    ref_probs = exp_logits / exp_logits.sum(axis=1, keepdims=True)
    ref_pinn = np.tanh(x_crd @ w_p1 + b_p1) @ w_p2 + b_p2

    max_prob_diff = float(np.max(np.abs(ort_probs - ref_probs)))
    max_pinn_diff = float(np.max(np.abs(ort_pinn - ref_pinn)))
    assert max_prob_diff < 1e-6 and max_pinn_diff < 1e-6

    return {
        "onnx_model_path": str(onnx_path.name),
        "onnx_bytes": len(onnx_bytes),
        "onnx_sha256": hashlib.sha256(onnx_bytes).hexdigest(),
        "onnx_ir_version": int(model.ir_version),
        "onnx_opset": 18,
        "onnxruntime_version": ort.__version__,
        "providers": sess.get_providers(),
        "cnn_max_abs_diff_vs_numpy": max_prob_diff,
        "pinn_max_abs_diff_vs_numpy": max_pinn_diff,
        "prob_row_sums": [round(float(s), 6) for s in ort_probs.sum(axis=1)],
        "onnx_verified": True,
    }


def run_wora_fabric_verification(root_dir: Path, expected_evm_route0_receipt: str) -> Dict[str, Any]:
    wasm_res = verify_wasm_multi_runtime(root_dir / "wora" / "wasm" / "mls_flow_gate.wasm")
    clr_res = verify_dotnet_clr_runtime(
        root_dir / "wora" / "clr" / "SovereignClrGate",
        expected_evm_route0_receipt=expected_evm_route0_receipt,
    )
    onnx_res = build_and_verify_onnx_graph(root_dir / "wora" / "onnx" / "sovereign_cnn_pinn.onnx")
    return {
        "wora_all_verified": (
            wasm_res["cross_vm_parity"]
            and clr_res["clr_verified"]
            and clr_res["evm_worm_receipt_parity"]
            and onnx_res["onnx_verified"]
        ),
        "wasm": wasm_res,
        "dotnet_clr": clr_res,
        "onnx_runtime": onnx_res,
    }
