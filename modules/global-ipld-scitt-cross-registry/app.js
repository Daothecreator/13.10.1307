async function api(url, method = "GET", body = null) {
  const opts = { method, headers: {} };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

let currentUniverses = [];
let presetsCache = [];

function setupTabs() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });
}

async function refreshState() {
  const [uData, meshData, pData] = await Promise.all([
    api("/api/universes"),
    api("/api/p2p/mesh"),
    api("/api/presets"),
  ]);
  currentUniverses = uData.universes || [];
  presetsCache = pData.presets || [];
  document.getElementById("node-badge").textContent =
    `${meshData.node_id} | CAS: ${meshData.block_count} blk (${meshData.cas_total_bytes} B) | Lamport: ${meshData.lamport}`;

  const selects = ["spatial-universe", "semantic-universe", "dag-root-select"];
  selects.forEach((id) => {
    const el = document.getElementById(id);
    const prev = el.value;
    el.innerHTML = "";
    currentUniverses.forEach((u) => {
      const opt = document.createElement("option");
      opt.value = u.cid;
      opt.textContent = `${u.name} v${u.version} (${u.cid.slice(0, 26)}...)`;
      el.appendChild(opt);
    });
    if (prev && [...el.options].some((o) => o.value === prev)) el.value = prev;
  });

  document.getElementById("mesh-output").textContent = JSON.stringify(meshData, null, 2);
}

async function renderSpatialTile() {
  const cid = document.getElementById("spatial-universe").value;
  if (!cid) return;
  const cx = document.getElementById("coord-cx").value.trim();
  const cy = document.getElementById("coord-cy").value.trim();
  const zoom = document.getElementById("coord-zoom").value.trim();
  const maxIter = parseInt(document.getElementById("coord-iter").value || "220", 10);
  const size = parseInt(document.getElementById("coord-res").value || "256", 10);

  document.getElementById("precision-badge").textContent = "synthesizing...";
  const res = await api("/api/synthesize/tile", "POST", {
    cid, cx, cy, zoom, width: size, height: size, max_iter: maxIter,
  });
  document.getElementById("precision-badge").textContent = res.precision_mode;

  const canvas = document.getElementById("fractal-canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  const img = new Image();
  img.onload = () => ctx.drawImage(img, 0, 0);
  img.src = `data:image/png;base64,${res.png_base64}`;

  const t = res.compression_telemetry;
  document.getElementById("synth-telemetry").textContent =
    `Generator CID: ${res.generator_cid}\n` +
    `Precision Mode: ${res.precision_mode}\n` +
    `Tile SHA-256: ${res.tile_sha256}\n` +
    `Stored Rule Bytes: ${t.stored_rule_bytes} B\n` +
    `Synthesized Raw Bytes: ${t.synthesized_raw_bytes} B (${t.compression_ratio}x)\n` +
    `Naive Pyramid Size: ~10^${t.naive_pyramid_log10_bytes} B`;
}

function bindSpatialEvents() {
  document.getElementById("btn-synth").addEventListener("click", () => renderSpatialTile().catch(alert));
  document.getElementById("btn-zoom-in").addEventListener("click", () => {
    const z = parseFloat(document.getElementById("coord-zoom").value || "1") * 5;
    document.getElementById("coord-zoom").value = z.toString();
    renderSpatialTile().catch(alert);
  });
  document.getElementById("btn-deep-zoom").addEventListener("click", () => {
    document.getElementById("coord-cx").value = "-0.743643887037158704752191506114774";
    document.getElementById("coord-cy").value = "0.131825904205311970493132056385139";
    document.getElementById("coord-zoom").value = "1e13";
    document.getElementById("coord-iter").value = "3200";
    renderSpatialTile().catch(alert);
  });
  document.getElementById("btn-reset-coord").addEventListener("click", () => {
    document.getElementById("coord-cx").value = "-0.5";
    document.getElementById("coord-cy").value = "0.0";
    document.getElementById("coord-zoom").value = "1.0";
    document.getElementById("coord-iter").value = "220";
    renderSpatialTile().catch(alert);
  });
  document.getElementById("fractal-canvas").addEventListener("click", (ev) => {
    const canvas = ev.target;
    const rect = canvas.getBoundingClientRect();
    const nx = (ev.clientX - rect.left) / rect.width - 0.5;
    const ny = (ev.clientY - rect.top) / rect.height - 0.5;
    const zoom = parseFloat(document.getElementById("coord-zoom").value || "1");
    const span = 3.0 / zoom;
    const cx = parseFloat(document.getElementById("coord-cx").value || "0") + nx * span;
    const cy = parseFloat(document.getElementById("coord-cy").value || "0") + ny * span;
    document.getElementById("coord-cx").value = cx.toPrecision(15);
    document.getElementById("coord-cy").value = cy.toPrecision(15);
    document.getElementById("coord-zoom").value = (zoom * 4).toPrecision(8);
    renderSpatialTile().catch(alert);
  });
}

function bindOntologyEvents() {
  document.getElementById("btn-load-valid-preset").addEventListener("click", () => {
    if (presetsCache.length) {
      document.getElementById("universe-json").value = JSON.stringify(presetsCache[0], null, 2);
    }
  });
  document.getElementById("btn-load-bad-preset").addEventListener("click", () => {
    const broken = {
      name: "broken-contradictory-universe",
      axioms: ["obligatory(verify_cid)", "forbidden(verify_cid)"],
      invariants: { symbolic: [] },
      generative_principles: [
        {
          name: "divergent_ifs",
          type: "ifs_attractor",
          operators: [{ matrix: [[1.25, 0], [0, 1.25]], offset: [0, 0], p: 1.0 }],
        },
      ],
      inference_rules: [],
    };
    document.getElementById("universe-json").value = JSON.stringify(broken, null, 2);
  });
  document.getElementById("btn-verify-universe").addEventListener("click", async () => {
    try {
      const payload = JSON.parse(document.getElementById("universe-json").value);
      const rep = await api("/api/universes/verify", "POST", payload);
      document.getElementById("ontology-output").textContent = JSON.stringify(rep, null, 2);
    } catch (e) {
      document.getElementById("ontology-output").textContent = `ERROR: ${e.message}`;
    }
  });
  document.getElementById("btn-commit-universe").addEventListener("click", async () => {
    try {
      const payload = JSON.parse(document.getElementById("universe-json").value);
      const res = await api("/api/universes", "POST", payload);
      document.getElementById("ontology-output").textContent = JSON.stringify(res, null, 2);
      await refreshState();
    } catch (e) {
      document.getElementById("ontology-output").textContent = `REJECTED:\n${e.message}`;
    }
  });
  document.getElementById("btn-evolve-universe").addEventListener("click", async () => {
    try {
      const cid = document.getElementById("spatial-universe").value;
      const res = await api(`/api/universes/${cid}/evolve`, "POST", {});
      document.getElementById("ontology-output").textContent = JSON.stringify(res, null, 2);
      await refreshState();
    } catch (e) {
      document.getElementById("ontology-output").textContent = `ERROR: ${e.message}`;
    }
  });
}

function drawSemanticGraph(data) {
  const canvas = document.getElementById("semantic-canvas");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const nodes = data.nodes || [];
  const edges = data.edges || [];
  if (!nodes.length) return;

  const xs = nodes.map((n) => n.spatial_coord.x);
  const ys = nodes.map((n) => n.spatial_coord.y);
  const minX = Math.min(...xs) - 0.3, maxX = Math.max(...xs) + 0.3;
  const minY = Math.min(...ys) - 0.3, maxY = Math.max(...ys) + 0.3;
  const span = Math.max(maxX - minX, maxY - minY, 0.5);
  const mapX = (x) => ((x - minX) / span) * (canvas.width - 50) + 25;
  const mapY = (y) => ((y - minY) / span) * (canvas.height - 50) + 25;
  const byPath = Object.fromEntries(nodes.map((n) => [n.path, n]));

  ctx.strokeStyle = "#334155";
  ctx.lineWidth = 1.3;
  edges.forEach((e) => {
    const a = byPath[e.from], b = byPath[e.to];
    if (!a || !b) return;
    ctx.beginPath();
    ctx.moveTo(mapX(a.spatial_coord.x), mapY(a.spatial_coord.y));
    ctx.lineTo(mapX(b.spatial_coord.x), mapY(b.spatial_coord.y));
    ctx.stroke();
  });

  nodes.forEach((n) => {
    const px = mapX(n.spatial_coord.x);
    const py = mapY(n.spatial_coord.y);
    ctx.fillStyle = n.depth === 0 ? "#f59e0b" : "#38bdf8";
    ctx.beginPath();
    ctx.arc(px, py, Math.max(3, 7 - n.depth), 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "10px monospace";
    ctx.fillText(n.path, px + 6, py + 3);
  });
}

function bindSemanticEvents() {
  document.getElementById("btn-unfold-sem").addEventListener("click", async () => {
    try {
      const cid = document.getElementById("semantic-universe").value;
      const start_path = document.getElementById("sem-path").value.trim();
      const rel_depth = parseInt(document.getElementById("sem-depth").value || "2", 10);
      const data = await api("/api/synthesize/semantic", "POST", { cid, start_path, rel_depth });
      document.getElementById("sem-cap-badge").textContent =
        `Unfolded: ${data.unfolded_node_count} | Virtual Cap: ${data.virtual_tree_capacity_to_depth} | Rule: ${data.stored_rule_bytes} B`;
      document.getElementById("sem-output").textContent = JSON.stringify(data.nodes.slice(0, 6), null, 2);
      drawSemanticGraph(data);
    } catch (e) {
      document.getElementById("sem-output").textContent = `ERROR: ${e.message}`;
    }
  });
  document.getElementById("btn-search-sem").addEventListener("click", async () => {
    try {
      const cid = document.getElementById("semantic-universe").value;
      const query_vector = JSON.parse(document.getElementById("sem-qvec").value);
      const data = await api("/api/synthesize/semantic_search", "POST", {
        cid, query_vector, max_depth: 6, beam_width: 4,
      });
      document.getElementById("sem-output").textContent = JSON.stringify(data, null, 2);
    } catch (e) {
      document.getElementById("sem-output").textContent = `ERROR: ${e.message}`;
    }
  });
}

function bindPipelineAndMesh() {
  const defaultPipe = {
    name: "declarative-coordinate-router",
    stages: [
      { id: "only_valid_zoom", op: "filter", field: "zoom", cmp: ">=", value: 1 },
      {
        id: "scale_router",
        op: "route",
        routes: [
          { when: { field: "zoom", cmp: ">=", value: 1000 }, channel: "deep_mpmath" },
          { default: "standard" },
        ],
      },
      { id: "probe_deep", op: "synthesize_probe", channel: "deep_mpmath", max_iter: 120 },
      { id: "unfold_std", op: "unfold_semantic", channel: "standard" },
      { id: "invariant_check", op: "verify_invariant", channel: "*" },
    ],
  };
  document.getElementById("pipeline-json").value = JSON.stringify(defaultPipe, null, 2);

  document.getElementById("btn-run-pipe").addEventListener("click", async () => {
    try {
      const spec = JSON.parse(document.getElementById("pipeline-json").value);
      const universe_cid = document.getElementById("spatial-universe").value;
      const stream_count = parseInt(document.getElementById("pipe-count").value || "1000", 10);
      const res = await api("/api/pipeline/run", "POST", { spec, universe_cid, stream_count });
      document.getElementById("pipeline-output").textContent = JSON.stringify(res, null, 2);
    } catch (e) {
      document.getElementById("pipeline-output").textContent = `ERROR: ${e.message}`;
    }
  });

  document.getElementById("btn-connect-peer").addEventListener("click", async () => {
    try {
      const peer_url = document.getElementById("peer-url").value.trim();
      await api("/api/p2p/connect", "POST", { peer_url });
      await refreshState();
    } catch (e) {
      alert(e.message);
    }
  });

  document.getElementById("btn-sync-mesh").addEventListener("click", async () => {
    try {
      const res = await api("/api/p2p/sync", "POST", {});
      await refreshState();
      document.getElementById("dag-output").textContent = JSON.stringify(res, null, 2);
    } catch (e) {
      alert(e.message);
    }
  });

  document.getElementById("btn-inspect-dag").addEventListener("click", async () => {
    try {
      const cid = document.getElementById("dag-root-select").value;
      const res = await api(`/api/dag/${cid}`);
      document.getElementById("dag-output").textContent = JSON.stringify(res, null, 2);
    } catch (e) {
      alert(e.message);
    }
  });
}

window.addEventListener("DOMContentLoaded", async () => {
  setupTabs();
  bindSpatialEvents();
  bindOntologyEvents();
  bindSemanticEvents();
  bindPipelineAndMesh();
  await refreshState();
  if (presetsCache.length) {
    document.getElementById("universe-json").value = JSON.stringify(presetsCache[0], null, 2);
  }
  await renderSpatialTile();
});
