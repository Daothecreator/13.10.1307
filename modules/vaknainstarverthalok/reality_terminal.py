#!/usr/bin/env python3
"""
Open Digital Reality & Subsea Optical Telemetry Terminal (M0 .. M7 Closed Organism).
Runs on Python 3 standard library HTTP server (no external web framework required),
mounting the full M1..M7 causal reconstruction pipeline with graceful stdlib fallback.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, Optional
import urllib.parse
import urllib.request

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from reality_core.m4_digital_twin_biometrics import PredicateViolationError
    from reality_core.pipeline_orchestrator import RealityOrganismOrchestrator
    _HAS_REALITY_CORE = True
except Exception:
    PredicateViolationError = PermissionError  # type: ignore[misc,assignment]
    RealityOrganismOrchestrator = None  # type: ignore[misc,assignment]
    _HAS_REALITY_CORE = False


HTML_INTERFACE = """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Открытый инструментальный терминал прямой причинно-следственной сверки с цифровой и физической средой (M0–M7).">
<title>Терминал сверки с цифровой реальностью</title>
<style>
  :root {
    --bg: #f6f6f4;
    --surface: #ffffff;
    --surface-subtle: #fafaf8;
    --text: #1c1c1a;
    --muted: #64645e;
    --border: #dcdcd5;
    --border-soft: #eaeae4;
    --accent: #2c3e50;
    --accent-hover: #1f2e3d;
    --warn: #8a2c2c;
    --ok: #265938;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    padding: 32px 18px 44px;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, "Helvetica Neue", Arial, sans-serif;
    font-size: 14px;
    line-height: 1.55;
    -webkit-font-smoothing: antialiased;
  }
  .container {
    max-width: 920px;
    margin: 0 auto;
    background: var(--surface);
    border: 1px solid var(--border);
    box-shadow: 0 1px 3px rgba(28, 28, 26, 0.035);
    padding: 34px 38px 26px;
  }
  header {
    margin-bottom: 24px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--border-soft);
  }
  h1 {
    font-size: 19px;
    font-weight: 600;
    margin: 0 0 6px 0;
    letter-spacing: -0.012em;
    color: var(--text);
  }
  .subtitle {
    font-size: 13px;
    color: var(--muted);
    margin: 0;
  }
  .grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
  }
  .full { grid-column: 1 / -1; }
  label {
    display: block;
    font-size: 13px;
    font-weight: 500;
    margin-bottom: 6px;
  }
  .req {
    color: var(--warn);
    font-weight: 600;
  }
  .opt {
    color: var(--muted);
    font-weight: 400;
    font-size: 12px;
  }
  input, textarea {
    width: 100%;
    padding: 10px 12px;
    border: 1px solid var(--border);
    background: #fcfcfa;
    color: var(--text);
    font-family: inherit;
    font-size: 14px;
    border-radius: 2px;
    transition: border-color 0.14s ease, background-color 0.14s ease;
  }
  input:focus, textarea:focus {
    outline: none;
    border-color: var(--accent);
    background: var(--surface);
  }
  textarea {
    min-height: 92px;
    resize: vertical;
  }
  details.forensic-extra {
    margin-top: 14px;
    border: 1px solid var(--border-soft);
    background: var(--surface-subtle);
    padding: 10px 14px;
    border-radius: 2px;
  }
  details.forensic-extra summary {
    cursor: pointer;
    font-size: 12.5px;
    color: var(--muted);
    user-select: none;
  }
  .extra-grid {
    margin-top: 12px;
    display: grid;
    grid-template-columns: 1fr 1fr 1fr;
    gap: 12px;
  }
  .actions {
    margin-top: 20px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
  }
  .btn-row {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }
  button {
    padding: 10px 20px;
    background: var(--accent);
    color: #ffffff;
    border: 1px solid var(--accent);
    border-radius: 2px;
    font-size: 13.5px;
    font-weight: 500;
    cursor: pointer;
    transition: background-color 0.14s ease, opacity 0.14s ease;
  }
  button:hover:not(:disabled) {
    background: var(--accent-hover);
  }
  button.secondary {
    background: var(--surface);
    color: var(--text);
    border: 1px solid var(--border);
  }
  button.secondary:hover:not(:disabled) {
    background: var(--surface-subtle);
  }
  button:disabled {
    opacity: 0.55;
    cursor: default;
  }
  .hint {
    font-size: 12px;
    color: var(--muted);
  }
  .error {
    color: var(--warn);
    font-size: 13px;
    margin-top: 12px;
  }
  .output {
    margin-top: 28px;
    padding-top: 22px;
    border-top: 1px solid var(--border);
    display: none;
  }
  .tabs {
    display: flex;
    gap: 6px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 18px;
    flex-wrap: wrap;
  }
  .tab-btn {
    padding: 8px 14px;
    background: transparent;
    color: var(--muted);
    border: 1px solid transparent;
    border-bottom: none;
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
    margin-bottom: -1px;
  }
  .tab-btn.active {
    background: var(--surface);
    color: var(--text);
    border-color: var(--border);
    border-bottom: 1px solid var(--surface);
  }
  .tab-btn:hover:not(.active) {
    background: var(--surface-subtle);
    color: var(--text);
  }
  .section-block {
    border: 1px solid var(--border-soft);
    background: var(--surface-subtle);
    padding: 14px 16px;
    margin-bottom: 12px;
  }
  .section-block h3 {
    font-size: 13.5px;
    font-weight: 600;
    margin: 0 0 8px 0;
    color: var(--text);
  }
  .kv-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12.5px;
  }
  .kv-table th, .kv-table td {
    text-align: left;
    padding: 5px 8px;
    border-bottom: 1px solid var(--border-soft);
    vertical-align: top;
  }
  .kv-table th {
    width: 32%;
    color: var(--muted);
    font-weight: 500;
  }
  .mono {
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 12px;
    word-break: break-all;
  }
  pre {
    background: #f9f9f7;
    border: 1px solid var(--border);
    padding: 14px;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 12px;
    white-space: pre-wrap;
    word-break: break-word;
    margin: 0;
    max-height: 560px;
    overflow: auto;
  }
  footer {
    margin-top: 34px;
    padding-top: 12px;
    border-top: 1px solid var(--border-soft);
    font-size: 11px;
    color: #84847c;
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }
  @media (max-width: 680px) {
    .container { padding: 22px 18px; }
    .grid, .extra-grid { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<main class="container">
  <header>
    <h1>Прямой запрос в цифровую среду</h1>
    <p class="subtitle">Открытый интерфейс без регистрации, учётных записей и закрытых шлюзов. Сверка проходит через симметричную самофиксацию (M1), оптические магистрали (M2), физическую геосетку H3/S2 и спутниковые потоки (M3), ZK-мост биоповедения (M4), граф реестров и разрывов (M5), битемпоральный WORM-реестр (M6) и вычислительное ядро (M7).</p>
  </header>

  <form id="queryForm" novalidate>
    <div class="grid">
      <div class="full">
        <label for="eventInput">Что именно произошло (событие) <span class="req">* обязательно</span></label>
        <input id="eventInput" name="event" type="text" required placeholder="Например: изменение маршрута судна, отключение узла связи, финансовая проводка, работы на закрытом участке">
      </div>

      <div class="full">
        <label for="suspicionInput">Описание предмета подозрения <span class="req">* обязательно</span></label>
        <textarea id="suspicionInput" name="suspicion" required placeholder="Укажите конкретную деталь, противоречие между документом и физикой, идентификатор (LEI, CIK, ASN) или след, от которого строится поиск"></textarea>
      </div>

      <div>
        <label for="datetimeInput">Дата и время <span class="opt">(необязательно)</span></label>
        <input id="datetimeInput" name="datetime" type="text" placeholder="2026-11-30 или 2026-11-30T14:20:00">
      </div>

      <div>
        <label for="locationInput">Место или координаты <span class="opt">(необязательно)</span></label>
        <input id="locationInput" name="location" type="text" placeholder="Город, адрес или 36.8529, -75.9780">
      </div>

      <div class="full">
        <label for="objectInput">Объект (здание, судно, инфраструктурный узел или местность) <span class="opt">(необязательно)</span></label>
        <input id="objectInput" name="object_desc" type="text" placeholder="Кабельная станция MAREA, порт, кадастровый участок, корпоративный узел">
      </div>
    </div>

    <details class="forensic-extra" id="forensicExtraDetails">
      <summary>Дополнительные инструментальные параметры сверки разрывов (AIS / осадка / спектр, необязательно)</summary>
      <div class="extra-grid">
        <div>
          <label for="aisGapInput">Пауза транспондера AIS (мин)</label>
          <input id="aisGapInput" type="number" step="1" placeholder="Например: 95">
        </div>
        <div>
          <label for="draftDeltaInput">Изменение осадки судна SAR (м)</label>
          <input id="draftDeltaInput" type="number" step="0.01" placeholder="Например: 1.45">
        </div>
        <div>
          <label for="insarPhaseInput">Фазовый сдвиг InSAR (рад)</label>
          <input id="insarPhaseInput" type="number" step="0.01" placeholder="Например: 1.85">
        </div>
      </div>
    </details>

    <div class="actions">
      <div class="btn-row">
        <button type="submit" id="submitBtn">Направить в среду данных</button>
        <button type="button" class="secondary" id="inspectWormBtn">Открытый журнал самофиксации (WORM)</button>
      </div>
      <span class="hint">Достаточно заполнить событие и предмет подозрения.</span>
    </div>
    <div id="errorBox" class="error" role="alert"></div>
  </form>

  <section id="outputBox" class="output" aria-live="polite">
    <div class="tabs">
      <button type="button" class="tab-btn active" id="tabSummaryBtn">Сводка контуров M1–M7</button>
      <button type="button" class="tab-btn" id="tabJsonBtn">Проверяемый JSON</button>
      <button type="button" class="tab-btn" id="tabWormBtn">Журнал запросов WORM</button>
    </div>

    <div id="paneSummary"></div>
    <div id="paneJson" style="display:none;"><pre id="resultPre"></pre></div>
    <div id="paneWorm" style="display:none;"><pre id="wormPre"></pre></div>
  </section>

  <footer>
    <span>Открытая среда без собственности и контроля доступа</span>
    <span>Author / Developer: Davyd Kochuhur (Zero Azimuth) · raresoundbox@gmail.com · FLA-POL-2026-ZA01</span>
  </footer>
</main>

<script>
(() => {
  const form = document.getElementById('queryForm');
  const submitBtn = document.getElementById('submitBtn');
  const inspectWormBtn = document.getElementById('inspectWormBtn');
  const errBox = document.getElementById('errorBox');
  const outBox = document.getElementById('outputBox');
  const paneSummary = document.getElementById('paneSummary');
  const paneJson = document.getElementById('paneJson');
  const paneWorm = document.getElementById('paneWorm');
  const resPre = document.getElementById('resultPre');
  const wormPre = document.getElementById('wormPre');

  const tabBtns = {
    summary: document.getElementById('tabSummaryBtn'),
    json: document.getElementById('tabJsonBtn'),
    worm: document.getElementById('tabWormBtn')
  };

  function activateTab(which) {
    Object.keys(tabBtns).forEach(k => tabBtns[k].classList.toggle('active', k === which));
    paneSummary.style.display = which === 'summary' ? 'block' : 'none';
    paneJson.style.display = which === 'json' ? 'block' : 'none';
    paneWorm.style.display = which === 'worm' ? 'block' : 'none';
  }
  tabBtns.summary.addEventListener('click', () => activateTab('summary'));
  tabBtns.json.addEventListener('click', () => activateTab('json'));
  tabBtns.worm.addEventListener('click', () => activateTab('worm'));

  // Low-level M1 sensor telemetry capture (ephemeral, zero accounts)
  let composeStartMs = performance.now();
  let keyDownMap = new Map();
  let lastKeyUpMs = null;
  let dwellMs = [];
  let flightMs = [];
  let backspaces = 0;
  let totalKeys = 0;
  let pointerSamples = [];
  let ephemeralPubHex = '';

  if (window.crypto && window.crypto.subtle) {
    window.crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign', 'verify'])
      .then(kp => window.crypto.subtle.exportKey('raw', kp.publicKey))
      .then(raw => {
        ephemeralPubHex = Array.from(new Uint8Array(raw)).map(b => b.toString(16).padStart(2, '0')).join('');
      })
      .catch(() => {});
  }

  form.addEventListener('keydown', (e) => {
    const now = performance.now();
    totalKeys += 1;
    if (e.key === 'Backspace' || e.key === 'Delete') backspaces += 1;
    if (!keyDownMap.has(e.code)) keyDownMap.set(e.code, now);
    if (lastKeyUpMs !== null) {
      const fl = now - lastKeyUpMs;
      if (fl >= 0 && fl < 5000 && flightMs.length < 256) flightMs.push(Number(fl.toFixed(2)));
    }
  });

  form.addEventListener('keyup', (e) => {
    const now = performance.now();
    if (keyDownMap.has(e.code)) {
      const dw = now - keyDownMap.get(e.code);
      keyDownMap.delete(e.code);
      if (dw >= 0 && dw < 2000 && dwellMs.length < 256) dwellMs.push(Number(dw.toFixed(2)));
    }
    lastKeyUpMs = now;
  });

  document.addEventListener('pointermove', (e) => {
    if (pointerSamples.length >= 160) pointerSamples.shift();
    pointerSamples.push({
      t_ms: Number(performance.now().toFixed(2)),
      x: Math.round(e.clientX),
      y: Math.round(e.clientY),
      pressure: Number((e.pressure || 0.5).toFixed(3)),
      area: Number(((e.width || 1) * (e.height || 1)).toFixed(2))
    });
  }, { passive: true });

  function esc(val) {
    const div = document.createElement('div');
    div.textContent = val == null ? '—' : String(val);
    return div.innerHTML;
  }

  function renderSummary(data) {
    const m = data.modules || {};
    const m1 = m.M1_self_attestation || {};
    const m2 = m.M2_subsea_and_global_routing || {};
    const m3 = m.M3_spatiotemporal_and_physics || {};
    const m4 = m.M4_digital_twin_zk_bridge || {};
    const m5 = m.M5_entity_graph_and_negative_space || {};
    const m6 = m.M6_bitemporal_worm_and_lakehouse || {};
    const m7 = m.M7_unified_repository_core || {};

    const sp = m3.spatial_anchor || data.spatial_resolution || {};
    const dggs = sp.dggs || {};
    const ch = m3.chronometry || {};
    const bgp = (m2.bgp_backbone_as12956 || {});
    const stac = (m3.sentinel_sar_and_msi_stac || {});
    const seis = (m3.seismic_infrasonic_usgs || {});
    const reg = (m5.live_primary_registries || {});
    const zafla = (m5.mandate_vs_reality_zafla_272 || {});
    const snap = (m6.lakehouse_snapshot || {});
    const cir = ((m7.unfailing_precision_casl || {}).causal_ir_6core || {});

    const stations = ((m2.subsea_optical_topology || {}).nearest_landing_stations || [])
      .map(s => `${s.cable}: ${s.station} (${s.distance_km} км, RTT ~${s.theoretical_fiber_rtt_ms} мс)`).join('; ') || 'Глобальный контур (6 магистралей: MAREA, BRUSA, TELXIUS, Dunant, Grace Hopper, 2Africa)';

    const zaflaRows = (zafla.top_matches || []).slice(0, 3).map(z =>
      `<div style="margin-bottom:8px;padding-bottom:6px;border-bottom:1px solid #ecece6;">
        <strong>${esc(z.definition_id)} · ${esc(z.cluster_name)}</strong><br>
        <span style="color:#64645e;">Декларация:</span> ${esc(z.declared_mandate)}<br>
        <span style="color:#1c1c1a;">Документированный факт:</span> ${esc(z.documented_reality)}<br>
        <span class="mono" style="color:#64645e;">Источник: ${esc(z.primary_source_citation)}</span>
      </div>`
    ).join('') || 'Совпадений в корпусе не найдено.';

    paneSummary.innerHTML = `
      <div class="section-block">
        <h3>M1 · Симметричная самофиксация обращения (Read = Sensor-Attested Write)</h3>
        <table class="kv-table">
          <tr><th>Квитанция WORM</th><td class="mono">${esc(m1.receipt_id)} · класс: ${esc(m1.intent_transparency_class)}</td></tr>
          <tr><th>Эфемерный ключ Ed25519</th><td class="mono">${esc(m1.ephemeral_ed25519_pubkey)}</td></tr>
          <tr><th>Кинематический слепок</th><td>Нажатий: ${esc((m1.kinematic_imprint || {}).keystroke_count)}, энтропия пауз: ${esc((m1.kinematic_imprint || {}).flight_timing_entropy_bits)} бит, тремор 4–12 Гц: ${esc(((m1.kinematic_imprint || {}).pointer_tremor || {}).tremor_4_12hz_ratio)}</td></tr>
          <tr><th>SHA-256 / BLAKE3 листа</th><td class="mono">${esc(m1.worm_leaf_sha256)}<br>${esc(m1.worm_leaf_blake3)}</td></tr>
        </table>
      </div>

      <div class="section-block">
        <h3>M3 · Дискретная геосетка DGGS, хронометрия UTC/TAI/GPS и дистанционная физика</h3>
        <table class="kv-table">
          <tr><th>Привязка места</th><td>${esc(sp.display_name || sp.status)} ${sp.lat != null ? `(${sp.lat}, ${sp.lon})` : ''}</td></tr>
          <tr><th>Индексы H3 / S2 / MGRS / OLC</th><td class="mono">H3 r9: ${esc((dggs.uber_h3 || {}).r9)} · H3 r15: ${esc((dggs.uber_h3 || {}).r15)} · S2 L16: ${esc(((dggs.google_s2 || {}).level_16 || {}).id_uint64)} · MGRS: ${esc(dggs.mgrs_1m)} · PlusCode: ${esc(dggs.olc_plus_code)}</td></tr>
          <tr><th>Шкала времени</th><td class="mono">UTC: ${esc(ch.utc_iso)} · TAI: ${esc(ch.tai_iso)} · GPS Week ${esc(ch.gps_week)} (TOW ${esc(ch.gps_tow_sec)} с)</td></tr>
          <tr><th>Спутники SAR / MSI (STAC)</th><td>Сцен Sentinel-1/2 в точке: ${esc(stac.scenes_matched ?? 0)} ${(stac.scenes || []).slice(0, 2).map(s => `[${esc(s.collection)}: ${esc(s.scene_id)}]`).join(' ')}</td></tr>
          <tr><th>Сейсмика / атмосфера</th><td>Событий USGS/IRIS: ${esc(seis.events_found ?? 0)} · Давление: ${esc((m3.surface_barometric_radiative || {}).surface_pressure_hpa)} гПа · Радиация: ${esc((m3.surface_barometric_radiative || {}).shortwave_radiation_w_m2)} Вт/м²</td></tr>
        </table>
      </div>

      <div class="section-block">
        <h3>M2 · Подводные оптические магистрали, маршрутизация BGP, DoH, CT и потоки</h3>
        <table class="kv-table">
          <tr><th>Оптические кабели и CLS</th><td>${esc(stations)}</td></tr>
          <tr><th>Пульс BGP (RIPEstat)</th><td>AS12956 RIS-пиров IPv4: ${esc(bgp.visibility_v4_ris_peers)}, префиксов IPv4: ${esc(bgp.announced_v4_prefixes)}</td></tr>
          <tr><th>DoH DNS / TLS JA4S / CT</th><td class="mono">Домен: ${esc((m2.doh_dns_resolution || {}).domain)} · CT-сертификатов: ${esc((m2.certificate_transparency || {}).issuances_found)} · JA4S: ${esc((m2.tls_ja4s_probe || {}).ja4s_fingerprint)}</td></tr>
          <tr><th>Открытые архивы и ленты</th><td>GDELT: ${esc((((m2.open_streams || {}).gdelt_global_stream) || {}).matched_records)} · Federal Register: ${esc((((m2.open_streams || {}).federal_register_records) || {}).matched_records)} · NARA: ${esc((((m2.open_streams || {}).nara_archival_records) || {}).matched_records)}</td></tr>
        </table>
      </div>

      <div class="section-block">
        <h3>M4 & M5 · Мост ZK-предикатов, реестры (GLEIF / SEC / USAspending), разрывы и матрица ZAFLA-272</h3>
        <table class="kv-table">
          <tr><th>Режим цифровых двойников (M4)</th><td>${esc(m4.architecture_mode)} · централизованных досье: ${esc(m4.central_dossier_storage)} · проверено анклавов: ${esc(m4.enclaves_evaluated)}</td></tr>
          <tr><th>Живые первичные реестры (M5)</th><td>Селектор: <strong>${esc(m5.resolved_search_selector)}</strong> · GLEIF LEI: ${esc(((reg.gleif_lei_ubo || {}).records || []).length)} · SEC EDGAR: ${esc((reg.sec_edgar_filings || {}).total_sec_hits ?? 0)} · USAspending: ${esc(((reg.usaspending_federal_awards || {}).awards || []).length)} · Цепочек графа: ${esc((m5.multi_hop_ownership_and_evidence_chains || []).length)}</td></tr>
          <tr><th>Отрицательное пространство и SCM</th><td>Аномалий разрыва: ${esc(((m5.negative_space_and_scm || {}).negative_space_anomalies_count))} · PNS (do-calculus): ${esc((((m5.negative_space_and_scm || {}).scm_do_calculus) || {}).probability_of_necessity_and_sufficiency)}</td></tr>
          <tr><th>Матрица ZAFLA-WP-2026-1130-REV1 (22 кластера / 272 определения)</th><td>${zaflaRows}</td></tr>
        </table>
      </div>

      <div class="section-block">
        <h3>M6 & M7 · Битемпоральный WORM-реестр, озеро GeoParquet/DuckDB и ядро 3 репозиториев</h3>
        <table class="kv-table">
          <tr><th>Снимок WORM / GeoParquet</th><td class="mono">Snapshot #${esc(snap.snapshot_id)} · Merkle Root: ${esc(snap.merkle_root_sha256)} · Фактов: ${esc(snap.fact_count)}, CAS-захватов: ${esc(snap.capture_count)}</td></tr>
          <tr><th>Активные репозитории M7</th><td class="mono">${esc((m7.repositories_mounted || []).join(' · '))}</td></tr>
          <tr><th>CausalIR 6-Core & ABSOLUTE C11</th><td class="mono">${esc(cir.ir_version)} · класс: ${esc(cir.task_class)} · Datalog фактов: ${esc(cir.mech3_datalog_derived_facts)} · ABSOLUTE C11 STLC: ${esc((m7.absolute_sovereign_core || {}).c11_stlc_crypto_ringbuf_verified)} · Время сверки: ${esc(data.execution_elapsed_ms)} мс</td></tr>
        </table>
      </div>
    `;
  }

  async function loadWormLedger() {
    const resp = await fetch('/api/worm/ledger');
    const data = await resp.json();
    outBox.style.display = 'block';
    wormPre.textContent = JSON.stringify(data, null, 2);
    activateTab('worm');
  }

  inspectWormBtn.addEventListener('click', () => {
    loadWormLedger().catch(err => { errBox.textContent = 'Ошибка чтения журнала WORM: ' + err.message; });
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    errBox.textContent = '';
    const eventVal = document.getElementById('eventInput').value.trim();
    const suspVal = document.getElementById('suspicionInput').value.trim();
    if (!eventVal || !suspVal) {
      errBox.textContent = 'Необходимо заполнить оба обязательных поля: событие и описание предмета подозрения.';
      return;
    }

    const crossModal = {};
    const aisGap = document.getElementById('aisGapInput').value.trim();
    const draftDelta = document.getElementById('draftDeltaInput').value.trim();
    const insarPhase = document.getElementById('insarPhaseInput').value.trim();
    if (aisGap !== '') crossModal.ais_gap_minutes = Number(aisGap);
    if (draftDelta !== '') crossModal.hull_draft_delta_m = Number(draftDelta);
    if (insarPhase !== '') {
      crossModal.insar_phase_rad = Number(insarPhase);
      crossModal.declared_zero_activity = true;
    }

    const payload = {
      event: eventVal,
      suspicion: suspVal,
      datetime: document.getElementById('datetimeInput').value.trim(),
      location: document.getElementById('locationInput').value.trim(),
      object_desc: document.getElementById('objectInput').value.trim(),
      sensor_telemetry: {
        client_ephemeral_pubkey: ephemeralPubHex,
        keystroke_dwell_ms: dwellMs.slice(-128),
        keystroke_flight_ms: flightMs.slice(-128),
        backspace_count: backspaces,
        total_keystrokes: totalKeys,
        pointer_samples: pointerSamples.slice(-120),
        compose_duration_ms: Number((performance.now() - composeStartMs).toFixed(2))
      },
      cross_modal_evidence: Object.keys(crossModal).length ? crossModal : undefined
    };

    submitBtn.disabled = true;
    submitBtn.textContent = 'Сверка потоков и реестров...';
    try {
      const resp = await fetch('/api/query', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await resp.json();
      if (!resp.ok) {
        errBox.textContent = data.error || 'Запрос отклонён контуром проверки.';
      } else {
        outBox.style.display = 'block';
        resPre.textContent = JSON.stringify(data, null, 2);
        renderSummary(data);
        activateTab('summary');
      }
    } catch (err) {
      errBox.textContent = 'Сбой соединения с локальным терминалом: ' + err.message;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = 'Направить в среду данных';
      composeStartMs = performance.now();
    }
  });
})();
</script>
</body>
</html>
"""


def _stdlib_fallback_query(data: Dict[str, Any]) -> Dict[str, Any]:
    """Pure Python 3 stdlib fallback if reality_terminal.py is copied outside the repository."""
    event = str(data.get("event", "")).strip()
    suspicion = str(data.get("suspicion", "")).strip()
    dt_str = str(data.get("datetime", "")).strip()
    location = str(data.get("location", "")).strip()
    object_desc = str(data.get("object_desc", "")).strip()

    now_utc = datetime.now(timezone.utc).isoformat()
    vec = {
        "event": event,
        "suspicion_subject": suspicion,
        "datetime_filter": dt_str or None,
        "location_filter": location or None,
        "object_filter": object_desc or None,
        "observed_at_utc": now_utc,
    }
    digest = hashlib.sha256(json.dumps(vec, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

    bgp_state: Dict[str, Any] = {"asn": "AS12956"}
    try:
        req = urllib.request.Request(
            "https://stat.ripe.net/data/routing-status/data.json?resource=AS12956",
            headers={"User-Agent": "OpenDigitalRealityTerminal/2.0 (contact: raresoundbox@gmail.com)"},
        )
        with urllib.request.urlopen(req, timeout=5.0) as r:
            d = json.loads(r.read().decode("utf-8"))["data"]
            bgp_state = {
                "asn": "AS12956",
                "visibility_v4_ris_peers": d.get("visibility", {}).get("v4", {}).get("ris_peers_seeing"),
                "announced_v4_prefixes": d.get("announced_space", {}).get("v4", {}).get("prefixes"),
            }
    except Exception:
        pass

    return {
        "causal_vector": vec,
        "vector_sha256": digest,
        "subsea_optical_coupling": {"cables": ["MAREA", "BRUSA", "TELXIUS"], "transit_telemetry": bgp_state},
        "spatial_resolution": {"status": "stdlib_fallback", "raw_location": location},
        "open_digital_stream_matches": {"stream": "STDLIB_FALLBACK", "matched_records": 0, "items": []},
    }


def create_reality_terminal_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    worm_db_path: Optional[Path] = None,
) -> ThreadingHTTPServer:
    orchestrator = (
        RealityOrganismOrchestrator(worm_db_path=worm_db_path)
        if _HAS_REALITY_CORE and RealityOrganismOrchestrator is not None
        else None
    )

    class RealityTerminalHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, status_code: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/":
                body = HTML_INTERFACE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if parsed.path == "/api/health":
                self._send_json(200, {
                    "status": "ok",
                    "full_organism_active": orchestrator is not None,
                    "modules": ["M0", "M1", "M2", "M3", "M4", "M5", "M6", "M7"] if orchestrator else ["M0_STDLIB"],
                })
                return

            if parsed.path == "/api/worm/ledger":
                if orchestrator is None:
                    self._send_json(200, {"mode": "stdlib_only", "records": []})
                    return
                self._send_json(200, {
                    "worm_integrity": orchestrator.m6_worm.verify_worm_integrity(),
                    "public_self_attestations": orchestrator.m6_worm.list_public_self_attestations(limit=30),
                })
                return

            if parsed.path == "/api/corpora/zafla-272":
                if orchestrator is None:
                    self._send_json(404, {"error": "Corpus unavailable in bare mode"})
                    return
                qs = urllib.parse.parse_qs(parsed.query)
                q_term = qs.get("q", ["Telxius"])[0]
                self._send_json(200, orchestrator.m5_entities.match_zafla_272_definitions(q_term, top_k=10))
                return

            self._send_json(404, {"error": "Endpoint not found"})

        def do_POST(self) -> None:
            if self.path != "/api/query":
                self._send_json(404, {"error": "Endpoint not found"})
                return

            content_length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(content_length).decode("utf-8", errors="replace")
            try:
                data = json.loads(raw_body)
            except json.JSONDecodeError:
                self._send_json(400, {"error": "Некорректный формат JSON."})
                return

            event = str(data.get("event", "")).strip()
            suspicion = str(data.get("suspicion", "")).strip()
            if not event or not suspicion:
                self._send_json(
                    400,
                    {"error": "Обязательные поля: событие (event) и предмет подозрения (suspicion)."},
                )
                return

            if orchestrator is None:
                self._send_json(200, _stdlib_fallback_query(data))
                return

            try:
                result = orchestrator.execute_closed_loop(
                    event=event,
                    suspicion=suspicion,
                    datetime_window=str(data.get("datetime", "")),
                    spatial_anchor=str(data.get("location", "")),
                    object_context=str(data.get("object_desc", "")),
                    sensor_telemetry=data.get("sensor_telemetry"),
                    scene_enclave_telemetry=data.get("scene_enclave_telemetry"),
                    cross_modal_evidence=data.get("cross_modal_evidence"),
                )
                self._send_json(200, result)
            except PredicateViolationError as exc:
                self._send_json(403, {
                    "error": str(exc),
                    "note": "Факт попытки массового/персонального запроса без каузального предиката уже зафиксирован в открытом WORM-реестре M1/M6.",
                })
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})

    server = ThreadingHTTPServer((host, port), RealityTerminalHandler)
    server.orchestrator = orchestrator  # type: ignore[attr-defined]
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Терминал сверки с цифровой реальностью (M0–M7)")
    parser.add_argument("--host", default=os.environ.get("REALITY_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("REALITY_PORT", "8080")))
    args = parser.parse_args()

    server = create_reality_terminal_server(host=args.host, port=args.port)
    print(f"Терминал запущен: http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()
