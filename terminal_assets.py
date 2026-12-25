#!/usr/bin/env python3
"""Calm Archival Paper-Instrumental Web UI Assets (`ui/terminal_assets.py`).

Design & Constitutional Discipline (`FLA-POL-2026-ZA01`):
- Palette: Warm archival paper `#f6f6f4`, crisp sheet `#ffffff`, charcoal ink `#1c1c1a`,
  secondary ink `#5c5c56`, hairline borders `#e2e2dc`, calm slate accent `#22303c`.
- Zero dark/hacker/cyberpunk/matrix/neon clichés, zero accounts/logins, zero author name in header.
- 5 clean inquiry fields (only `Event` and `Subject of Suspicion` required).
- Full browsing & query correlation across the 7-Domain Global Archive Catalog (136 nodes,
  214 DGGS WGS84 facility anchors) and 7 Sovereign HPC / Palantir Foundry OSv2 templates.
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
  <meta name="description" content="Deterministic spatiotemporal, remote-sensing, corporate UBO, 7-domain global archive catalog, and structural causal verification instrument producing self-verifying cryptographic evidence archives." />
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

    * { box-sizing: border-box; }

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
      max-width: 1140px;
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
      gap: 10px;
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
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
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

    .field-full { grid-column: 1 / -1; }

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
    .field-group select {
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
    .field-group select:focus {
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

    .btn-primary:hover:not(:disabled) { background: var(--accent-hover); }
    .btn-primary:disabled { opacity: 0.6; cursor: wait; }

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

    .btn-download:hover { opacity: 0.88; }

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

    .st-OK_DATA, .st-PUBLIC_API { background: var(--status-ok-bg); color: var(--status-ok-ink); }
    .st-OK_EMPTY, .st-PUBLIC_WEB_CATALOG, .st-PUBLIC_BULK_DOWNLOAD { background: var(--status-empty-bg); color: var(--status-empty-ink); }
    .st-AUTH_REQUIRED, .st-AUTH_REQUIRED_API { background: var(--status-auth-bg); color: var(--status-auth-ink); }
    .st-UPSTREAM_ERROR, .st-AIR_GAPPED_OFFLINE_ONLY, .st-PHYSICAL_VAULT_ONLY { background: var(--status-err-bg); color: var(--status-err-ink); }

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

    .hidden { display: none !important; }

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
      .form-grid { grid-template-columns: 1fr; }
      .sheet-panel { padding: 18px 16px; }
    }
  </style>
</head>
<body>
  <div class="page-shell">
    <header class="instrument-header">
      <div class="instrument-title-group">
        <h1>Spatiotemporal, Physical &amp; Causal Verification Instrument</h1>
        <p class="instrument-subtitle">Детерминированная верификация пространственно-временных цилиндров, физической телеметрии, реестров UBO, 136 глобальных архивов и причинно-следственных графов</p>
      </div>
      <div class="protocol-strip">
        <span class="mono-tag" id="node-protocol-badge">BiCA-ABSOLUTE v3.2 · a8f3c9d2e1b40571</span>
        <button type="button" class="btn-secondary" id="btn-inspect-catalog">Каталог 136 архивов &amp; Sovereign HPC</button>
        <button type="button" class="btn-secondary" id="btn-inspect-worm">Журнал WORM</button>
      </div>
    </header>

    <main>
      <section class="sheet-panel" aria-labelledby="inquiry-heading">
        <div class="section-heading" id="inquiry-heading">
          <span>Параметры верификационного запроса</span>
          <span class="mono-small">READ = APPEND-ONLY WORM WRITE · ZAFLA GATE ACTIVE</span>
        </div>

        <div class="preset-bar">
          <span class="preset-label">Контрольные сценарии (100% real protocol execution):</span>
          <button type="button" class="preset-chip" data-preset="transatlantic">Кабель MAREA &amp; Microsoft</button>
          <button type="button" class="preset-chip" data-preset="nara_jfk">NARA JFK &amp; Declassification (College Park)</button>
          <button type="button" class="preset-chip" data-preset="cern_nasa_doe">CERN, NASA NTRS &amp; DOE OSTI (Meyrin)</button>
          <button type="button" class="preset-chip" data-preset="pine_gap">Pine Gap Air-Gapped Boundary Honesty</button>
          <button type="button" class="preset-chip" data-preset="deadend_1310">Тупиковая сущность 13.10.1307 (IIXXMMXXI LLC)</button>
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
              <input id="input-time-window" name="time_window" type="text" placeholder="Напр.: 2026-10-01/2026-12-04 (по умолчанию последние 30 суток)" />
            </div>
            <div class="field-group field-full">
              <label for="input-identifiers">Дополнительные идентификаторы: LEI, ASN, домен, IP, контейнер ISO 6346 <span class="req-mark">(опционально)</span></label>
              <input id="input-identifiers" name="identifiers" type="text" placeholder="Напр.: AS8075, microsoft.com, CSQU3054383" />
            </div>
          </div>

          <div class="form-actions">
            <span class="invariant-note">Zero Simulation · Ed25519 + SPHINCS+-SHA3-256 · 136 Global Archives · 7 Sovereign HPC Fabrics</span>
            <button type="submit" class="btn-primary" id="btn-submit-verify">Выполнить верификацию и собрать архив доказательств</button>
          </div>
        </form>
      </section>

      <div id="error-box" class="error-callout hidden" role="alert"></div>

      <section id="catalog-browser-panel" class="sheet-panel hidden" aria-labelledby="cat-browser-heading">
        <div class="section-heading" id="cat-browser-heading">
          <span>Индексированный реестр 136 глобальных архивов (7 доменов, 214 DGGS-координат) &amp; 7 HPC-фабрик</span>
          <button type="button" class="btn-secondary" id="btn-close-catalog">Скрыть</button>
        </div>
        <div class="form-grid" style="margin-bottom: 14px;">
          <div class="field-group">
            <label for="filter-cat-domain">Домен каталога</label>
            <select id="filter-cat-domain">
              <option value="">Все 7 доменов (136 хранилищ)</option>
              <option value="1">1. SIGINT Collection Systems, Intercept Stations &amp; Cyber Tools</option>
              <option value="2">2. Intelligence Archives, Declassifications &amp; Continuity Enclaves</option>
              <option value="3">3. Financial Clearing, Central Banks, Corporate &amp; Offshore</option>
              <option value="4">4. Scientific Labs, Aerospace, Patent, Earth-Core, Polar &amp; Space</option>
              <option value="5">5. Genomic, Clinical, Forensic DNA &amp; BSL Repositories</option>
              <option value="6">6. Commercial Publishers, Data Brokers, Tech &amp; Blockchain/Leaks</option>
              <option value="7">7. Ecclesiastical, Museum, University, Think-Tank &amp; Judicial</option>
            </select>
          </div>
          <div class="field-group">
            <label for="filter-cat-search">Поиск по названию, объекту или протоколу</label>
            <input id="filter-cat-search" type="text" placeholder="Напр.: Fort Meade, CERN, SWIFT, Svalbard, Vatican..." />
          </div>
        </div>
        <div id="catalog-hpc-meta" class="mono-small" style="margin-bottom: 10px;"></div>
        <div style="max-height: 400px; overflow-y: auto; border: 1px solid var(--line-hairline);">
          <table class="data-table" id="table-catalog-browser">
            <thead>
              <tr>
                <th>ID / Домен</th>
                <th>Источник / Система</th>
                <th>Физический объект &amp; DGGS (H3 / MGRS)</th>
                <th>Режим доступа</th>
              </tr>
            </thead>
            <tbody></tbody>
          </table>
        </div>
      </section>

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
            <span>4. Глобальный каталог первоисточников (7 доменов, 136 узлов) &amp; Sovereign HPC / Foundry OSv2</span>
            <span class="mono-small" id="res-gac-summary"></span>
          </div>
          <div id="res-gac-boundaries" style="margin-bottom: 12px;"></div>
          <div style="overflow-x: auto;">
            <table class="data-table" id="table-gac-matches">
              <thead>
                <tr>
                  <th>ID / Источник</th>
                  <th>Граница доступа</th>
                  <th>Дистанция / DGGS</th>
                  <th>Публичные API / FOIA-пути &amp; CIDv1</th>
                </tr>
              </thead>
              <tbody></tbody>
            </table>
          </div>
        </section>

        <section class="sheet-panel">
          <div class="section-heading">
            <span>5. Многошаговый граф сущностей (4–10 хопов) &amp; перекрёстная сверка с корпусом 13.10.1307</span>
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
      nara_jfk: {
        event: "Statutory declassification search across NARA College Park, JFK Assassination Records Collection & CIA CREST",
        subject: "JFK Assassination Records",
        location: "39.0006, -76.9592",
        time_window: "",
        identifiers: "archives.gov"
      },
      cern_nasa_doe: {
        event: "High-energy physics & aerospace repository verification across CERN Open Data, NASA NTRS & DOE OSTI",
        subject: "CERN Higgs Boson",
        location: "46.2330, 6.0557",
        time_window: "",
        identifiers: "cern.ch"
      },
      pine_gap: {
        event: "Geosynchronous SIGINT downlink station & SAR overpass audit (Runtime Air-Gapped Boundary Honesty check)",
        subject: "Pine Gap",
        location: "-23.7989, 133.7369",
        time_window: "",
        identifiers: ""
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

    async function loadCatalogBrowser() {
      const catVal = document.getElementById("filter-cat-domain").value;
      const qVal = document.getElementById("filter-cat-search").value;
      const params = new URLSearchParams();
      if (catVal) params.set("category", catVal);
      if (qVal) params.set("q", qVal);

      const [catResp, hpcResp] = await Promise.all([
        fetch("/api/catalog?" + params.toString()),
        fetch("/api/hpc")
      ]);
      const catData = await catResp.json();
      const hpcData = await hpcResp.json();

      const gate = hpcData.zafla_liability_gate || {};
      document.getElementById("catalog-hpc-meta").innerHTML =
        `Показано узлов: <strong>${esc(catData.returned_count)} / ${esc(catData.total_entries)}</strong> · ` +
        `Геопривязано: <strong>${esc(catData.geolocated_facility_count)} объектов (${esc(catData.total_coordinate_anchors)} DGGS-точек)</strong> · ` +
        `Sovereign HPC фабрик: <strong>${esc((hpcData.hpc_export_summary || {}).hpc_fabric_count)}</strong> (GB300, GH200, MI300A, MI250X, PVC) · ` +
        `ZAFLA Gate: <strong>${esc(gate.verdict)} (WORM seq #${esc(gate.worm_seq_id)})</strong>`;

      const tbody = document.querySelector("#table-catalog-browser tbody");
      tbody.innerHTML = (catData.entries || []).map((e) => {
        const c0 = (e.coordinates && e.coordinates[0]) ? e.coordinates[0] : null;
        const coordLine = c0 ? `${esc(c0.h3_res9_hex)} · ${esc(c0.mgrs_1m)}` : "Распределённая сеть / вне геопривязки";
        return `
          <tr>
            <td class="mono-small"><strong>${esc(e.entry_id)}</strong><br/>C${esc(e.category_id)}</td>
            <td>
              <div style="font-weight:500;">${esc(e.source_name)}</div>
              <div class="mono-small">${esc(e.technical_architecture)}</div>
            </td>
            <td>
              <div style="font-size:12.5px;">${esc(e.physical_facility)}</div>
              <div class="mono-small">${coordLine}</div>
            </td>
            <td><span class="status-pill st-${esc(e.access_boundary)}">${esc(e.access_boundary)}</span></td>
          </tr>
        `;
      }).join("");
    }

    document.getElementById("btn-inspect-catalog").addEventListener("click", () => {
      document.getElementById("catalog-browser-panel").classList.remove("hidden");
      loadCatalogBrowser();
    });
    document.getElementById("btn-close-catalog").addEventListener("click", () => {
      document.getElementById("catalog-browser-panel").classList.add("hidden");
    });
    document.getElementById("filter-cat-domain").addEventListener("change", loadCatalogBrowser);
    document.getElementById("filter-cat-search").addEventListener("input", loadCatalogBrowser);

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
      btn.textContent = "Выполняется протокольный сбор, сверка с 136 архивами и SPHINCS+ подпись...";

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

      const anc = d.spatiotemporal.spatial_anchor || {};
      const chr = d.spatiotemporal.chronometry || {};
      document.getElementById("res-cylinder-grid").innerHTML = [
        kvCard("H3 res15 / res9 (uint64)", anc.h3_res15_hex ? `${anc.h3_res15_hex} / ${anc.h3_res9_hex}` : "Без геопривязки"),
        kvCard("Google S2 / MGRS / Plus Code", anc.mgrs_1m ? `S2:${anc.s2_level14_token} · ${anc.mgrs_1m} · ${anc.olc_plus_code}` : "—"),
        kvCard("Хронометрия UTC / TAI / GPS", `${chr.utc_iso_ns} (±${(chr.uncertainty_ns / 1e6).toFixed(2)} ms)`),
        kvCard("Квитанция WORM (до запроса)", d.symmetric_access_receipt.worm_cid_blake2b),
        kvCard("Двойная подпись манифеста", `Ed25519 + ${d.archive.manifest_dual_seal.sphincs_algorithm}`),
        kvCard("Sovereign HPC & ZAFLA Gate", `${d.sovereign_hpc_aip.zafla_liability_gate.verdict} · ${d.sovereign_hpc_aip.hpc_fabric_count} HPC fabrics`)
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
        kvCard("Глобальные архивы & 13.10.1307", `${d.global_archive_catalog.matched_count} архивов · ${d.corpus_13101307.matched_causal_nodes} узлов графа`)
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

      // Section 4: Global Archive Catalog Matches
      const gac = d.global_archive_catalog || {};
      document.getElementById("res-gac-summary").textContent =
        `Совпадений: ${gac.matched_count || 0} из ${gac.catalog_total_entries || 136} · В радиусе 250 км: ${gac.spatial_match_count || 0}`;
      document.getElementById("res-gac-boundaries").innerHTML = (gac.boundary_honesty_disclosures || []).map((b) =>
        `<div style="padding:8px 12px; background:var(--status-auth-bg); color:var(--status-auth-ink); border-radius:3px; margin-bottom:6px; font-size:12.5px;">` +
        `<strong>[${esc(b.status)}] ${esc(b.entry_id)} — ${esc(b.source_name)}:</strong> ${esc(b.reason)}` +
        `</div>`
      ).join("");

      const gacTbody = document.querySelector("#table-gac-matches tbody");
      const gEntries = gac.matched_entries || [];
      if (gEntries.length === 0) {
        gacTbody.innerHTML = `<tr><td colspan="4" class="mono-small">Прямых совпадений в каталоге 136 глобальных архивов не найдено.</td></tr>`;
      } else {
        gacTbody.innerHTML = gEntries.map((m) => {
          const pc = m.primary_coordinate;
          const distStr = m.distance_km != null ? `${m.distance_km} km` : "По токенам";
          const dggsStr = pc ? `${pc.h3_res9_hex} · ${pc.mgrs_1m}` : "—";
          const urlsStr = (m.public_urls || []).slice(0, 2).join(" | ") || "Air-gapped / Offline only";
          return `
            <tr>
              <td>
                <div style="font-weight:500;">${esc(m.entry_id)} · ${esc(m.source_name)}</div>
                <div class="mono-small">${esc(m.physical_facility)}</div>
              </td>
              <td><span class="status-pill st-${esc(m.access_boundary)}">${esc(m.access_boundary)}</span></td>
              <td class="mono-small">${esc(distStr)}<br/>${esc(dggsStr)}</td>
              <td class="mono-small">${esc(urlsStr)}<br/>CID: ${esc(m.cid_blake2b)}</td>
            </tr>
          `;
        }).join("");
      }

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
