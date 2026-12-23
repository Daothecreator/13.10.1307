# Knowledge Sources Operational & Engineering Supplement (2026)

**Compiled:** 2026-12-23  
**Operational Coverage:** 1369 / 1369 items bound 1:1 to working tools, connectors, configs, schemas, or simulation models.  
**Runtime Requirement:** Python 3.10+ standard library only (zero external `pip` dependencies required).

## Contents

- `tools/ks_cli.py` — Production CLI for FTS5 search, item inspection, provenance lineage traversal (JSON / CSV / Graphviz DOT), and operational binding lookup.
- `connectors/live_connectors.py` — Working HTTP/REST/IIIF/DOI/SDMX clients & parsers (GLEIF LEI v1, DigiVatLib IIIF, Swiss GeoAdmin/GWR, CERN Open Data, PANGAEA/BSRN, IMF DataMapper).
- `connectors/configs/` — 10 ready-to-deploy enterprise & industrial connection templates (Bloomberg BLPAPI/B-PIPE, LSEG DataScope Select post-PCN215272, S&P Xpressfeed Snowflake, OPC UA 1.05.07, MQTT 5.0 Sparkplug B, Apache Kafka 4.4 KRaft, QuestDB 10.4 / InfluxDB 3, AVEVA PI / Ignition 8.3, GxP LIMS/OMERO 21 CFR Part 11, INTERLIS 2.4 / DMAV v1.0).
- `engines/` — 6 executable scientific & engineering engines:
  - `bsrn_qc.py` (BSRN QC v2.0 PPL/ERL/closure + PANGAEA `.tab` parser)
  - `cern_cms_lumi.py` (CERN CMS Golden JSON luminosity-section validator)
  - `ti_lm2596_design.py` (TI LM2596 `SNVS124G` / `SNVU536` electrical & thermal buck calculator)
  - `metrology_gum.py` (JCGM 100:2008 GUM uncertainty propagation, $E_n$-score, $C_p/C_{pk}$)
  - `reliability_weibull.py` (Weibull $R(t)$/$B_{10}$/MTTF, Arrhenius acceleration factor, RAMS availability)
  - `fluid_thermo_control.py` (Colebrook–White Darcy friction, pipe $\Delta P$, discrete PID loop)
- `schemas/` — Formal JSON Schema Draft 2020-12 (all 106 Section VIII fields), SQLite3/PostgreSQL DDL, W3C PROV-O JSON-LD & Turtle graphs (78 verified lineage edges), INTERLIS 2.4 Swiss cadastral model (`dmav_cadastre_gr.ili`), and OPC UA IEC 62541 NodeSet2 XML.
- `models/` — Ready-to-run `ngspice` buck netlist (`lm2596_buck.cir`), Modelica 3.6 electro-thermal model (`thermal_rc_network.mo`), and complete OpenFOAM laminar pipe flow case (`openfoam_laminar_pipe/`).
- `specs/item_operational_matrix.csv` & `.json` — 1,369-row operational binding table mapping every `item_id` (`KS-01-01-001`..`KS-11-05-006`) to its concrete module, config/schema, wire protocol, and runnable command.
- `tests/run_all_functional_tests.py` — End-to-end functional execution suite testing every engine, parser, schema, config, and binding on real inputs.

## Quick Execution

```sh
python3 tests/run_all_functional_tests.py
python3 engines/ti_lm2596_design.py --vin 24 --vout 5 --iout 2
python3 engines/bsrn_qc.py --lat 46.8123 --lon 6.9422 --swd 865 --dir 820 --dif 145 --lwd 355
python3 tools/ks_cli.py op --item-id KS-11-01-001
```
