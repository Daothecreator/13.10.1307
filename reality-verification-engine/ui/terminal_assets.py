#!/usr/bin/env python3
"""Calm Archival Paper-Instrumental Web UI Assets (`ui/terminal_assets.py`).

Design & Constitutional Discipline (`FLA-POL-2026-ZA01`):
- Palette: Warm archival paper `#f6f6f4`, crisp sheet `#ffffff`, charcoal ink `#1c1c1a`,
  secondary ink `#5c5c56`, hairline borders `#e2e2dc`, calm slate accent `#2c3e50`.
- Zero dark/hacker/cyberpunk/matrix/neon clichés, zero accounts/logins, zero author name in header.
- 5 clean inquiry fields (only `Event` and `Subject of Suspicion` required).
- Prominent one-click `.zip` and `.tar.gz` Self-Verifying Evidence Archive downloads.
- Single understated footer attribution line:
  `Author / Developer: Davyd Kochuhur (Zero Azimuth) · raresoundbox@gmail.com · FLA-POL-2026-ZA01`
"""

from __future__ import annotations

TERMINAL_HTML = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Spatiotemporal, Physical &amp; Causal Verification Instrument — BiCA-ABSOLUTE v3.2</title>
  <meta name="description" content="Deterministic spatiotemporal, remote-sensing, corporate UBO, and structural causal verification instrument producing self-verifying cryptographic evidence archives." />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&amp;family=IBM+Plex+Sans:wght@400;500;600&amp;family=Newsreader:opsz,wght@6..72,500;6..72,600&amp;display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg-paper: #f6f6f4;
      --bg-sheet: #ffffff;
      --bg-subtle: #fafaf8;
      --ink-primary: #1c1c1a;
      --ink-secondary: #5c5c56;
      --ink-muted: #82827a;
      --line-hairline: #e2e2dc;
      --line-strong: #c8c8be;
      --accent-ink: #22303c;
      --accent-hover: #141d24;
      --status-ok-bg: #eef4f0;
      --status-ok-ink: #1f5132;
      --status-empty-bg: #f3f3ef;
      --status-empty-ink: #57574f;
      --status-auth-bg: #f8f4ea;
      --status-auth-ink: #6e5219;
      --status-err-bg: #f9eeee;
      --status-err-ink: #7a2727;
      --font-sans: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, sans-serif;
      --font-serif: 'Newsreader', Georgia, serif;
      --font-mono: 'IBM Plex Mono', ui-monospace, SFMono-Regular, monospace;
    }

    * {
      box-sizing: border-box;
    }

    html, body {
      margin: 0;
      padding: 0;
      background-color: var(--bg-paper);
      color: var(--ink-primary);
      font-family: var(--font-sans);
      font-size: 15px;
      line-height: 1.55;
      -webkit-font-smoothing: antialiased;
    }

    .page-shell {
      max-width: 1120px;
      margin: 0 auto;
      padding: 36px 24px 56px;
    }

    header.instrument-header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-end;
      gap: 16px;
      padding-bottom: 22px;
      border-bottom: 1px solid var(--line-hairline);
      margin-bottom: 28px;
    }

    .instrument-title-group h1 {
      font-family: var(--font-serif);
      font-size: 28px;
      font-weight: 500;
      letter-spacing: -0.015em;
      margin: 0 0 6px 0;
      color: var(--ink-primary);
    }

    .instrument-subtitle {
      margin: 0;
      font-size: 13.5px;
      color: var(--ink-secondary);
    }

    .protocol-strip {
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }

    .mono-tag {
      font-family: var(--font-mono);
      font-size: 11.5px;
      padding: 4px 9px;
      background: var(--bg-sheet);
      border: 1px solid var(--line-hairline);
      color: var(--ink-secondary);
      border-radius: 3px;
    }

    .btn-secondary {
      appearance: none;
      background: var(--bg-sheet);
      border: 1px solid var(--line-strong);
      color: var(--ink-primary);
      font-family: var(--font-sans);
      font-size: 12.5px;
      font-weight: 500;
      padding: 6px 12px;
      border-radius: 3px;
      cursor: pointer;
      transition: background-color 0.15s ease, border-color 0.15s ease;
    }

    .btn-secondary:hover {
      background: var(--bg-subtle);
      border-color: var(--ink-primary);
    }

    .sheet-panel {
      background: var(--bg-sheet);
      border: 1px solid var(--line-hairline);
      border-radius: 4px;
      padding: 26px 28px;
      margin-bottom: 24px;
      box-shadow: 0 1px 2px rgba(28, 28, 26, 0.025);
    }

    .section-heading {
      font-size: 12px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--ink-secondary);
      margin: 0 0 16px 0;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }

    .preset-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 18px;
      align-items: center;
    }

    .preset-label {
      font-size: 12px;
      color: var(--ink-muted);
      margin-right: 4px;
    }

    .preset-chip {
      appearance: none;
      background: var(--bg-subtle);
      border: 1px solid var(--line-hairline);
      color: var(--ink-secondary);
      font-family: var(--font-sans);
      font-size: 12px;
      padding: 4px 10px;
      border-radius: 3px;
      cursor: pointer;
      transition: border-color 0.15s ease, color 0.15s ease;
    }

    .preset-chip:hover {
      border-color: var(--ink-secondary);
      color: var(--ink-primary);
    }

    .form-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 18px 20px;
    }

    .field-full {
      grid-column: 1 / -1;
    }

    .field-group label {
      display: block;
      font-size: 13px;
      font-weight: 500;
      color: var(--ink-primary);
      margin-bottom: 6px;
    }

    .req-mark {
      color: var(--ink-muted);
      font-weight: 400;
      font-size: 11.5px;
      margin-left: 4px;
    }

    .field-group input,
    .field-group textarea {
      width: 100%;
      font-family: var(--font-sans);
      font-size: 14px;
      color: var(--ink-primary);
      background: var(--bg-subtle);
      border: 1px solid var(--line-strong);
      border-radius: 3px;
      padding: 9px 11px;
      transition: border-color 0.15s ease, background-color 0.15s ease;
    }

    .field-group input:focus,
    .field-group textarea:focus {
      outline: none;
      background: var(--bg-sheet);
      border-color: var(--accent-ink);
    }

    .form-actions {
      margin-top: 20px;
      padding-top: 18px;
      border-top: 1px solid var(--line-hairline);
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 14px;
    }

    .invariant-note {
      font-size: 12px;
      color: var(--ink-secondary);
      font-family: var(--font-mono);
    }

    .btn-primary {
      appearance: none;
      background: var(--accent-ink);
      color: #ffffff;
      border: 1px solid var(--accent-ink);
      font-family: var(--font-sans);
      font-size: 14px;
      font-weight: 500;
      padding: 10px 22px;
      border-radius: 3px;
      cursor: pointer;
      transition: background-color 0.15s ease;
    }

    .btn-primary:hover:not(:disabled) {
      background: var(--accent-hover);
    }

    .btn-primary:disabled {
      opacity: 0.6;
      cursor: wait;
    }

    .archive-banner {
      background: var(--bg-subtle);
      border: 1px solid var(--line-strong);
      border-radius: 4px;
      padding: 18px 20px;
      margin-bottom: 22px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
    }

    .archive-download-group {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
    }

    .btn-download {
      display: inline-block;
      text-decoration: none;
      background: var(--ink-primary);
      color: #ffffff;
      font-size: 13px;
      font-weight: 500;
      padding: 9px 16px;
      border-radius: 3px;
      transition: opacity 0.15s ease;
    }

    .btn-download:hover {
      opacity: 0.88;
    }

    .btn-download-alt {
      display: inline-block;
      text-decoration: none;
      background: var(--bg-sheet);
      color: var(--ink-primary);
      border: 1px solid var(--line-strong);
      font-size: 13px;
      font-weight: 500;
      padding: 8px 14px;
      border-radius: 3px;
    }

    .kv-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
      gap: 14px;
      margin-bottom: 18px;
    }

    .kv-box {
      padding: 12px 14px;
      background: var(--bg-subtle);
      border: 1px solid var(--line-hairline);
      border-radius: 3px;
    }

    .kv-label {
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--ink-muted);
      margin-bottom: 4px;
    }

    .kv-val {
      font-family: var(--font-mono);
      font-size: 12.5px;
      color: var(--ink-primary);
      word-break: break-all;
    }

    table.data-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }

    table.data-table th {
      text-align: left;
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--ink-secondary);
      padding: 9px 10px;
      border-bottom: 1px solid var(--line-strong);
      background: var(--bg-subtle);
    }

    table.data-table td {
      padding: 9px 10px;
      border-bottom: 1px solid var(--line-hairline);
      vertical-align: top;
    }

    .status-pill {
      display: inline-block;
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 500;
      padding: 2px 7px;
      border-radius: 2px;
    }

    .st-OK_DATA { background: var(--status-ok-bg); color: var(--status-ok-ink); }
    .st-OK_EMPTY { background: var(--status-empty-bg); color: var(--status-empty-ink); }
    .st-AUTH_REQUIRED { background: var(--status-auth-bg); color: var(--status-auth-ink); }
    .st-UPSTREAM_ERROR { background: var(--status-err-bg); color: var(--status-err-ink); }

    .mono-small {
      font-family: var(--font-mono);
      font-size: 11.5px;
      color: var(--ink-secondary);
      word-break: break-all;
    }

    .error-callout {
      background: var(--status-err-bg);
      color: var(--status-err-ink);
      border: 1px solid #e3c2c2;
      padding: 14px 16px;
      border-radius: 3px;
      margin-bottom: 20px;
      font-size: 13.5px;
    }

    .hidden {
      display: none !important;
    }

    footer.instrument-footer {
      margin-top: 44px;
      padding-top: 18px;
      border-top: 1px solid var(--line-hairline);
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 12px;
      font-size: 12px;
      color: var(--ink-muted);
    }

    @media (max-width: 760px) {
      .form-grid {
        grid-template-columns: 1fr;
      }
      .sheet-panel {
        padding: 18px 16px;
      }
    }
  </style>
</head>
<body>
  <div class="page-shell">
    <header class="instrument-header">
      <div class="instrument-title-group">
        <h1>Spatiotemporal, Physical &amp; Causal Verification Instrument</h1>
        <p class="instrument-subtitle">Детерминированная верификация пространственно-временных цилиндров, физической телеметрии, реестров UBO и причинно-следственных графов</p>
      </div>
      <div class="protocol-strip">
        <span class="mono-tag" id="node-protocol-badge">BiCA-ABSOLUTE v3.2 · a8f3c9d2e1b40571</span>
        <button type="button" class="btn-secondary" id="btn-inspect-worm">Журнал симметричного доступа (WORM)</button>
      </div>
    </header>

    <main>
      <section class="sheet-panel" aria-labelledby="inquiry-heading">
        <div class="section-heading" id="inquiry-heading">
          <span>Параметры верификационного запроса</span>
          <span class="mono-small">READ = APPEND-ONLY WORM WRITE</span>
        </div>

        <div class="preset-bar">
          <span class="preset-label">Контрольные сценарии (100% live upstream):</span>
          <button type="button" class="preset-chip" data-preset="transatlantic">Кабельный коридор MAREA &amp; корпоративный реестр</button>
          <button type="button" class="preset-chip" data-preset="ricoh_ikon">Аудит поглощения &amp; SEC EDGAR (Ricoh / IKON)</button>
          <button type="button" class="preset-chip" data-preset="deadend_1310">Проверка тупиковой сущности 13.10.1307 (IIXXMMXXI LLC)</button>
        </div>

        <form id="verification-form">
          <div class="form-grid">
            <div class="field-group">
              <label for="input-event">Событие / проверяемый факт <span class="req-mark">(обязательно)</span></label>
              <input id="input-event" name="event" type="text" required placeholder="Напр.: Береговая инфраструктура кабеля MAREA, SAR-снимки и сетевая связность" />
            </div>
            <div class="field-group">
              <label for="input-subject">Объект проверки / гипотеза <span class="req-mark">(обязательно)</span></label>
              <input id="input-subject" name="subject" type="text" required placeholder="Напр.: Microsoft Corporation" />
            </div>
            <div class="field-group">
              <label for="input-location">Координаты / адрес / H3 / MGRS / Plus Code <span class="req-mark">(опционально)</span></label>
              <input id="input-location" name="location" type="text" placeholder="Напр.: 36.8529, -75.9780 или 18S UJ 23480 06470 или адрес" />
            </div>
            <div class="field-group">
              <label for="input-time-window">Временное окно UTC <span class="req-mark">(опционально)</span></label>
              <input id="input-time-window" name="time_window" type="text" placeholder="Напр.: 2026-10-01/2026-12-03 (по умолчанию последние 30 суток)" />
            </div>
            <div class="field-group field-full">
              <label for="input-identifiers">Дополнительные идентификаторы: LEI, ASN, домен, IP, контейнер ISO 6346 <span class="req-mark">(опционально)</span></label>
              <input id="input-identifiers" name="identifiers" type="text" placeholder="Напр.: AS8075, microsoft.com, CSQU3054383" />
            </div>
          </div>

          <div class="form-actions">
            <span class="invariant-note">Zero Simulation · Ed25519 + SPHINCS+-SHA3-256 · DuckDB Parquet</span>
            <button type="submit" class="btn-primary" id="btn-submit-verify">Выполнить верификацию и собрать архив доказательств</button>
          </div>
        </form>
      </section>

      <div id="error-box" class="error-callout hidden" role="alert"></div>

      <section id="worm-audit-panel" class="sheet-panel hidden" aria-labelledby="worm-heading">
        <div class="section-heading" id="worm-heading">
          <span>Публичный симметричный реестр WORM-квитанций доступа</span>
          <button type="button" class="btn-secondary" id="btn-close-worm">Скрыть</button>
        </div>
        <div id="worm-receipts-container" class="mono-small">Загрузка...</div>
      </section>

      <div id="results-wrapper" class="hidden">
        <div class="archive-banner">
          <div>
            <div style="font-weight: 600; font-size: 15px; margin-bottom: 3px;" id="res-archive-title">Самопроверяющийся криптографический архив доказательств готов</div>
            <div class="mono-small" id="res-archive-subtitle"></div>
          </div>
          <div class="archive-download-group">
            <a id="link-download-zip" class="btn-download" href="#" download>Скачать архив доказательств (.zip)</a>
            <a id="link-download-targz" class="btn-download-alt" href="#" download>Зеркало (.tar.gz)</a>
          </div>
        </div>

        <section class="sheet-panel">
          <div class="section-heading">
            <span>1. Пространственно-временной цилиндр DGGS &amp; криптографическая печать</span>
            <span class="mono-small" id="res-query-id"></span>
          </div>
          <div class="kv-grid" id="res-cylinder-grid"></div>
        </section>

        <section class="sheet-panel">
          <div class="section-heading">
            <span>2. Структурная причинно-следственная модель Pearl SCM (do-Calculus) &amp; вектор противоречий Δ_gap</span>
            <span class="mono-small" id="res-causal-verdict"></span>
          </div>
          <div class="kv-grid" id="res-scm-grid"></div>
          <div id="res-gaps-list" style="margin-top: 12px;"></div>
        </section>

        <section class="sheet-panel">
          <div class="section-heading">
            <span>3. Матрица реальных протокольных коннекторов и TLS-сертификатов источников</span>
            <span class="mono-small" id="res-connector-summary"></span>
          </div>
          <div style="overflow-x: auto;">
            <table class="data-table" id="table-connectors">
              <thead>
                <tr>
                  <th>Коннектор / Слой</th>
                  <th>Статус</th>
                  <th>HTTP / Задержка</th>
                  <th>Записей</th>
                  <th>TLS X.509 SHA-256 &amp; Raw CIDv1 (BLAKE2b-256)</th>
                </tr>
              </thead>
              <tbody></tbody>
            </table>
          </div>
        </section>

        <section class="sheet-panel">
          <div class="section-heading">
            <span>4. Многошаговый граф сущностей (4–10 хопов) &amp; перекрёстная сверка с корпусом 13.10.1307</span>
            <span class="mono-small" id="res-graph-summary"></span>
          </div>
          <div id="res-paths-container"></div>
        </section>
      </div>
    </main>

    <footer class="instrument-footer">
      <span>Author / Developer: Davyd Kochuhur (Zero Azimuth) · raresoundbox@gmail.com · FLA-POL-2026-ZA01</span>
      <span class="mono-small">Offline Verification: unzip archive &amp;&amp; python3 verify_archive.py</span>
    </footer>
  </div>

  <script>
    const PRESETS = {
      transatlantic: {
        event: "Проверка береговой точки подводного оптического кабеля MAREA, спутниковых сцен Sentinel-1/2 и связности BGP/TLS",
        subject: "Microsoft Corporation",
        location: "36.8529, -75.9780",
        time_window: "",
        identifiers: "AS8075, microsoft.com, CSQU3054383"
      },
      ricoh_ikon: {
        event: "Корпоративный аудит структуры владения UBO, отчётности SEC EDGAR и государственных контрактов",
        subject: "RICOH COMPANY",
        location: "35.6762, 139.6503",
        time_window: "",
        identifiers: "ricoh.com"
      },
      deadend_1310: {
        event: "Проверка патентного холдинга и связанных юридических лиц на предмет координации (Dim 06 / Dim 12)",
        subject: "IIXXMMXXI LLC",
        location: "41.8668, -72.4612",
        time_window: "",
        identifiers: ""
      }
    };

    document.querySelectorAll(".preset-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = PRESETS[btn.dataset.preset];
        if (!p) return;
        document.getElementById("input-event").value = p.event;
        document.getElementById("input-subject").value = p.subject;
        document.getElementById("input-location").value = p.location;
        document.getElementById("input-time-window").value = p.time_window;
        document.getElementById("input-identifiers").value = p.identifiers;
      });
    });

    function esc(v) {
      const d = document.createElement("div");
      d.textContent = v == null ? "—" : String(v);
      return d.innerHTML;
    }

    function kvCard(label, value) {
      return `<div class="kv-box"><div class="kv-label">${esc(label)}</div><div class="kv-val">${esc(value)}</div></div>`;
    }

    document.getElementById("btn-inspect-worm").addEventListener("click", async () => {
      const panel = document.getElementById("worm-audit-panel");
      const box = document.getElementById("worm-receipts-container");
      panel.classList.remove("hidden");
      box.textContent = "Чтение цепочки WORM...";
      try {
        const resp = await fetch("/api/audit/receipts");
        const data = await resp.json();
        if (!data.receipts || data.receipts.length === 0) {
          box.textContent = "Записей запросов пока нет (цепочка инициализирована от генезиса a8f3c9d2e1b40571).";
          return;
        }
        box.innerHTML = `<div style="margin-bottom:10px;">Целостность WORM-цепочки: <strong>${data.chain_verification.verified ? "ПОДТВЕРЖДЕНА (Ed25519 + SPHINCS+-SHA3-256)" : "ОШИБКА"}</strong> · Всего фактов: ${esc(data.chain_verification.total_records)}</div>` +
          data.receipts.map((r) => (
            `<div style="padding:8px 0; border-top:1px solid var(--line-hairline);">` +
            `<strong>seq_id=${esc(r.seq_id)}</strong> · tx=${esc(r.tx_time_start)} · query=${esc(r.payload.query_id)} · CID=${esc(r.cid_blake2b)} · seal=${esc(r.seal_hash.slice(0, 24))}…` +
            `</div>`
          )).join("");
      } catch (err) {
        box.textContent = "Ошибка чтения WORM: " + err;
      }
    });

    document.getElementById("btn-close-worm").addEventListener("click", () => {
      document.getElementById("worm-audit-panel").classList.add("hidden");
    });

    document.getElementById("verification-form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const btn = document.getElementById("btn-submit-verify");
      const errBox = document.getElementById("error-box");
      const resWrap = document.getElementById("results-wrapper");
      errBox.classList.add("hidden");
      btn.disabled = true;
      const origText = btn.textContent;
      btn.textContent = "Выполняется протокольный сбор, сверка и SPHINCS+ подпись архива...";

      const payload = {
        event: document.getElementById("input-event").value,
        subject: document.getElementById("input-subject").value,
        location: document.getElementById("input-location").value,
        time_window: document.getElementById("input-time-window").value,
        identifiers: document.getElementById("input-identifiers").value
      };

      try {
        const resp = await fetch("/api/verify", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        const data = await resp.json();
        if (!resp.ok) {
          throw new Error(data.error || ("HTTP " + resp.status));
        }
        renderResults(data);
        resWrap.classList.remove("hidden");
      } catch (err) {
        errBox.textContent = err.message || String(err);
        errBox.classList.remove("hidden");
      } finally {
        btn.disabled = false;
        btn.textContent = origText;
      }
    });

    function renderResults(d) {
      document.getElementById("res-query-id").textContent = `${d.query_id} · WORM seq #${d.symmetric_access_receipt.worm_seq_id}`;
      document.getElementById("link-download-zip").href = d.archive.download_zip_url;
      document.getElementById("link-download-targz").href = d.archive.download_targz_url;
      document.getElementById("res-archive-subtitle").textContent =
        `${d.archive.zip_filename} (${(d.archive.zip_size_bytes / 1024).toFixed(1)} KB) · Merkle Root: ${d.archive.merkle_root_sha256.slice(0, 24)}… · Самопроверка verify_archive.py: OK`;

      const cyl = d.spatiotemporal.cylinder || {};
      const anc = d.spatiotemporal.spatial_anchor || {};
      const chr = d.spatiotemporal.chronometry || {};
      document.getElementById("res-cylinder-grid").innerHTML = [
        kvCard("H3 res15 / res9 (uint64)", anc.h3_res15_hex ? `${anc.h3_res15_hex} / ${anc.h3_res9_hex}` : "Без геопривязки"),
        kvCard("Google S2 / MGRS / Plus Code", anc.mgrs_1m ? `S2:${anc.s2_level14_token} · ${anc.mgrs_1m} · ${anc.olc_plus_code}` : "—"),
        kvCard("Хронометрия UTC / TAI / GPS", `${chr.utc_iso_ns} (±${(chr.uncertainty_ns / 1e6).toFixed(2)} ms)`),
        kvCard("Квитанция WORM (до запроса)", d.symmetric_access_receipt.worm_cid_blake2b),
        kvCard("Двойная подпись манифеста", `Ed25519 + ${d.archive.manifest_dual_seal.sphincs_algorithm}`),
        kvCard("TPM 2.0 PCR 16 Attestation", d.edge_attestation.pcr16_register_sha256.slice(0, 32) + "…")
      ].join("");

      const scm = d.scm_counterfactual;
      const dist = scm.interventional_distributions;
      const bnd = scm.counterfactual_bounds;
      document.getElementById("res-causal-verdict").textContent = scm.causal_verdict;
      document.getElementById("res-scm-grid").innerHTML = [
        kvCard("P(Y = 1 | do(X = 1))", dist.p_y1_do_x1),
        kvCard("P(Y = 1 | do(X = 0))", dist.p_y1_do_x0),
        kvCard("Average Causal Effect (ACE)", dist.average_causal_effect_ace),
        kvCard("Границы PNS Tian–Pearl", `[${bnd.pns_sharp_lower}, ${bnd.pns_sharp_upper}]`),
        kvCard("Вектор разрывов Δ_gap", `${d.gap_analysis.contradiction_count} противоречий · ${d.gap_analysis.negative_space_count} зон молчания`),
        kvCard("Сверка с корпусом 13.10.1307", `${d.corpus_13101307.matched_entity_nodes} узлов сети · ${d.corpus_13101307.matched_causal_nodes} узлов графа`)
      ].join("");

      const gapsHtml = [];
      (d.gap_analysis.contradictions || []).forEach((c) => {
        gapsHtml.push(`<div style="padding:8px 12px; background:var(--status-err-bg); color:var(--status-err-ink); border-radius:3px; margin-bottom:6px; font-size:13px;"><strong>[${esc(c.severity)}] ${esc(c.contradiction_type)}:</strong> ${esc(c.evidence)}</div>`);
      });
      (d.gap_analysis.negative_space_silences || []).forEach((s) => {
        gapsHtml.push(`<div style="padding:8px 12px; background:var(--bg-subtle); border:1px solid var(--line-hairline); border-radius:3px; margin-bottom:6px; font-size:13px;"><strong>[${esc(s.severity)}] ${esc(s.gap_type)}:</strong> ${esc(s.evidence)}</div>`);
      });
      document.getElementById("res-gaps-list").innerHTML = gapsHtml.join("");

      const vis = d.gap_analysis.upstream_visibility_accounting;
      document.getElementById("res-connector-summary").textContent =
        `OK_DATA: ${vis.ok_data_connectors.length} · OK_EMPTY: ${vis.ok_empty_connectors.length} · AUTH_REQUIRED: ${vis.auth_required_connectors.length} · UPSTREAM_ERROR: ${vis.upstream_error_connectors.length}`;

      const tbody = document.querySelector("#table-connectors tbody");
      tbody.innerHTML = (d.connectors || []).map((c) => `
        <tr>
          <td>
            <div style="font-weight:500;">${esc(c.source_name)}</div>
            <div class="mono-small">${esc(c.connector_id)} · ${esc(c.source_layer)}</div>
          </td>
          <td><span class="status-pill st-${esc(c.status)}">${esc(c.status)}</span></td>
          <td class="mono-small">HTTP ${esc(c.http_status)}<br/>${esc(c.latency_ms)} ms</td>
          <td class="mono-small">${esc(c.parsed_count)}</td>
          <td class="mono-small">
            TLS Cert: ${esc(c.tls_peer_cert_sha256 ? c.tls_peer_cert_sha256.slice(0, 24) + "…" : "—")}<br/>
            Raw CID: ${esc(c.raw_cid_blake2b)}
          </td>
        </tr>
      `).join("");

      document.getElementById("res-graph-summary").textContent =
        `Узлов: ${d.graph_summary.node_count} · Рёбер: ${d.graph_summary.edge_count} · Путей (до ${d.graph_summary.max_discovered_hops} хопов): ${d.graph_summary.multihop_path_count}`;

      const paths = d.graph_multihop_paths || [];
      const dims = d.corpus_13101307.applicable_dimensions || [];
      let pHtml = "";
      if (dims.length > 0) {
        pHtml += `<div style="margin-bottom:14px;">` + dims.map((dm) =>
          `<div style="padding:8px 12px; background:var(--bg-subtle); border-left:2px solid var(--accent-ink); margin-bottom:6px; font-size:12.5px;"><strong>13.10.1307 — ${esc(dm.dimension)}</strong><br/>${esc(dm.summary)}</div>`
        ).join("") + `</div>`;
      }
      if (paths.length === 0) {
        pHtml += `<div class="mono-small">Многошаговых путей в текущем срезе не обнаружено.</div>`;
      } else {
        pHtml += paths.map((p) =>
          `<div style="padding:7px 10px; border-bottom:1px solid var(--line-hairline); font-family:var(--font-mono); font-size:12px;">` +
          `[${esc(p.hop_count)} hops → ${esc(p.terminal_type)}] ${p.nodes.map(esc).join(" → ")}` +
          `</div>`
        ).join("");
      }
      document.getElementById("res-paths-container").innerHTML = pHtml;
    }
  </script>
</body>
</html>
"""
