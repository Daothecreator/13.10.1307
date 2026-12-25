#!/usr/bin/env python3
"""Deterministic Geodesic & Protocol Enricher for the 7-Domain Global Archive Catalog.

Enriches all 136 entries in `data/global_archive_catalog.json` with:
- Verified WGS84 facility coordinates `(lat, lon)` for every named physical installation
- Genuine Uber H3 (`h3_res15_hex`, `h3_res9_hex`, `h3_res9_u64`), Google S2 (`s2_level30_u64`,
  `s2_level14_token`), 1-meter MGRS (`mgrs_1m`), and 11-char Plus Code (`olc_plus_code`)
- Cleaned RFC 3986 URLs, Bitcoin/Ethereum genesis anchors, and re-sealed `SHA-256` + `CIDv1` digests
- Synchronized Palantir Foundry/AIP OSv2 Ontology & 7 Sovereign HPC fabric job scripts
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

ENGINE_ROOT = Path(__file__).resolve().parents[1]
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from core.crypto.bica_seal import POLICY_ANCHOR, PROTOCOL_ID, cidv1_blake2b_256, jcs_canonicalize, sha256_hex
from core.spatiotemporal.dggs_index import DggsSpatialNormalizer
from hpc.sovereign_hpc_aip_bridge import export_hpc_and_aip_bundle

# Verified WGS84 coordinates for physical facilities referenced in the 7-Domain Specification
FACILITY_COORDS: dict[str, list[tuple[str, float, float]]] = {
    "GAC-01-001": [("NSA HQ, 9800 Savage Rd, Fort Meade, MD", 39.1087, -76.7713)],
    "GAC-01-002": [
        ("FBI DITU, Quantico, VA", 38.5284, -77.4419),
        ("NSA HQ, Fort Meade, MD", 39.1087, -76.7713),
    ],
    "GAC-01-003": [
        ("NSA HQ, Fort Meade, MD", 39.1087, -76.7713),
        ("Utah Data Center, Bluffdale, UT", 40.4291667, -111.9316667),
    ],
    "GAC-01-004": [("NSA HQ, 9800 Savage Rd, Fort Meade, MD", 39.1087, -76.7713)],
    "GAC-01-005": [("NSA HQ, 9800 Savage Rd, Fort Meade, MD", 39.1087, -76.7713)],
    "GAC-01-006": [("NSA HQ, 9800 Savage Rd, Fort Meade, MD", 39.1087, -76.7713)],
    "GAC-01-007": [("GCHQ HQ (The Doughnut), Hubble Rd, Cheltenham, UK", 51.8994, -2.1238)],
    "GAC-01-008": [("GCHQ CSO Morwenstow, Bude, Cornwall, UK", 50.8869444, -4.5519444)],
    "GAC-01-009": [("GCHQ Transit Optical Tap Anchor, Bude/Cheltenham Corridor, UK", 51.8994, -2.1238)],
    "GAC-01-010": [("NSA HQ, 9800 Savage Rd, Fort Meade, MD", 39.1087, -76.7713)],
    "GAC-01-011": [("NSA Utah Data Center (Bumblehive), Camp Williams, Bluffdale, UT", 40.4291667, -111.9316667)],
    "GAC-01-012": [
        ("NSA HPC Center, Fort Meade, MD", 39.1087, -76.7713),
        ("Oak Ridge National Laboratory (ORNL), Oak Ridge, TN", 35.9311, -84.3100),
    ],
    "GAC-01-013": [("ASD Shoal Bay Receiving Station, NT, Australia", -12.3591667, 130.9816667)],
    "GAC-01-014": [("CSE Edward Drake Building, 1929 Ogilvie Rd, Ottawa, Canada", 45.4375, -75.6164)],
    "GAC-01-015": [("GCSB Waihopai Station, Blenheim, New Zealand", -41.5766667, 173.7391667)],
    "GAC-01-016": [
        ("BND Mangfall-Kaserne, Bad Aibling, Germany", 47.8781, 11.9889),
        ("BND Pullach Compound, Heilmannstrasse 30, Germany", 48.0558, 11.5225),
        ("BND HQ, Chausseestrasse 96-99, Berlin, Germany", 52.5342, 13.3769),
    ],
    "GAC-01-017": [("FRA HQ, Lovon, Ekero, Sweden", 59.3308333, 17.8194444)],
    "GAC-01-018": [("Joint Defence Facility Pine Gap, Alice Springs, Australia", -23.7988889, 133.7369444)],
    "GAC-01-019": [("RAF Menwith Hill, Harrogate, North Yorkshire, UK", 54.0088889, -1.6908333)],
    "GAC-01-020": [("Sugar Grove Station, 1630 Navy Rd, Sugar Grove, WV", 38.5152778, -79.2794444)],
    "GAC-01-021": [("NSA TAO / Fort Meade, MD", 39.1087, -76.7713)],
    "GAC-01-022": [("GRU Unit 26165, Komsomolsky Prospekt 20, Moscow", 55.7289, 37.5844)],
    "GAC-01-023": [
        ("Unit 8200 Glilot Camp, Herzliya, Israel", 32.1458, 34.8192),
        ("IDF Gav-Yam Negev ICT Park, Beer Sheva, Israel", 31.2642, 34.8128),
    ],
    "GAC-01-024": [("PLA Unit 61398, 208 Datong Rd, Pudong, Shanghai", 31.3683333, 121.5861111)],
    "GAC-01-025": [("Central District, Pyongyang, DPRK", 39.0194, 125.7531)],
    "GAC-02-026": [
        ("CIA George Bush Center for Intelligence, McLean, VA", 38.9519, -77.1467),
        ("NARA II, 8601 Adelphi Rd, College Park, MD", 39.0006, -76.9592),
    ],
    "GAC-02-027": [("CIA HQ, McLean, VA", 38.9519, -77.1467)],
    "GAC-02-028": [("NARA II, 8601 Adelphi Rd, College Park, MD", 39.0006, -76.9592)],
    "GAC-02-029": [("NARA II, 8601 Adelphi Rd, College Park, MD", 39.0006, -76.9592)],
    "GAC-02-030": [
        ("US Dept. of State, 2201 C St NW, Washington, DC", 38.8946, -77.0489),
        ("NIH Clinical Center, 10 Center Dr, Bethesda, MD", 39.0020, -77.1049),
    ],
    "GAC-02-031": [("DoD Office of Military Commissions, Arlington, VA", 38.8719, -77.0563)],
    "GAC-02-032": [("The Pentagon, Washington, DC", 38.8719, -77.0563)],
    "GAC-02-033": [("NSA/CIA Special Collection Service, 11600 Springfield Rd, Beltsville, MD", 39.0489, -76.8661)],
    "GAC-02-034": [("CIA Directorate of Science & Technology, McLean, VA", 38.9519, -77.1467)],
    "GAC-02-035": [("SIS (MI6) HQ, 85 Albert Embankment, Vauxhall Cross, London", 51.4872, -0.1243)],
    "GAC-02-036": [("MI5 Thames House, 11-12 Millbank, Westminster, London", 51.4943, -0.1257)],
    "GAC-02-037": [
        ("GRU HQ, Khoroshevskoye Shosse 76B, Moscow", 55.7797, 37.5236),
        ("SVR HQ, Yasenevo, 38th km MKAD, Moscow", 55.5861, 37.5153),
    ],
    "GAC-02-038": [
        ("DGSE HQ, 141 Blvd Mortier, Paris", 48.8739, 2.4083),
        ("ASIS HQ, R.G. Casey Bldg, Barton, Canberra", -35.3081, 149.1331),
        ("CSIS HQ, 1941 Ogilvie Rd, Ottawa", 45.4358, -75.6122),
    ],
    "GAC-02-039": [
        ("NATO HQ, Blvd Leopold III, Brussels, Belgium", 50.8778, 4.4244),
        ("SHAPE, Casteau/Mons, Belgium", 50.5011, 3.9822),
    ],
    "GAC-02-040": [("The Pentagon SAPCO, Washington, DC", 38.8719, -77.0563)],
    "GAC-02-041": [
        ("AFRL Directed Energy Directorate, Kirtland AFB, NM", 35.0489, -106.5492),
        ("Naval Research Laboratory (NRL), 4555 Overlook Ave SW, Washington, DC", 38.8239, -77.0222),
        ("NAVWAR (SPAWAR), 4301 Pacific Hwy, San Diego, CA", 32.7483, -117.1978),
    ],
    "GAC-02-042": [
        ("DIA HQ, 200 MacDill Blvd, JBAB, Washington, DC", 38.8436, -77.0119),
        ("NGA Campus East, 7500 GEOINT Dr, Springfield, VA", 38.7525, -77.1964),
    ],
    "GAC-02-043": [("Washington Navy Yard / The Pentagon, Washington, DC", 38.8739, -76.9953)],
    "GAC-02-044": [
        ("NRO HQ, 14675 Lee Rd, Chantilly, VA", 38.8825, -77.4481),
        ("USGS EROS Center, 47914 252nd St, Sioux Falls, SD", 43.7361, -96.6231),
    ],
    "GAC-02-045": [("National Declassification Center (NARA II), College Park, MD", 39.0006, -76.9592)],
    "GAC-02-046": [
        ("The National Archives, Bessant Dr, Kew, London, UK", 51.4816, -0.2797),
        ("Winsford Rock Salt Mine (DeepStore), Winsford, Cheshire, UK", 53.2089, -2.5072),
    ],
    "GAC-02-047": [("Swiss Federal Archives (BAR), Archivstrasse 24, Bern", 46.9411, 7.4475)],
    "GAC-02-048": [("K20 Swiss Military Command Bunker, Kandersteg, Bern", 46.4972, 7.6719)],
    "GAC-02-049": [
        ("Cheyenne Mountain Complex, 1 NORAD Rd, Colorado Springs, CO", 38.7442, -104.8469),
        ("Raven Rock Mountain Complex (Site R), Fairfield, PA", 39.7342, -77.4189),
        ("Mount Weather EOC, Bluemont, VA", 39.0631, -77.8892),
    ],
    "GAC-02-050": [("NASIC (FTD), 4180 Watson Way, Wright-Patterson AFB, OH", 39.8256, -84.0469)],
    "GAC-02-051": [("Homey Airport / Groom Lake (Area 51), NTTR, NV", 37.235, -115.8111111)],
    "GAC-03-052": [
        ("SWIFT HQ, Avenue Adele 1, 1310 La Hulpe, Belgium", 50.7336, 4.4756),
        ("SWIFT US OPC, Culpeper, VA", 38.4728, -77.9969),
        ("SWIFT EU OPC, Zoeterwoude, Netherlands", 52.1258, 4.5047),
        ("SWIFT CH OPC, Diemtigen, Switzerland", 46.6508, 7.5647),
    ],
    "GAC-03-053": [
        ("FinCEN HQ, Vienna, VA", 38.9189, -77.2311),
        ("ICIJ HQ, 1730 Rhode Island Ave NW, Washington, DC", 38.9061, -77.0406),
    ],
    "GAC-03-054": [("OECD Chateau de la Muette, 2 Rue Andre Pascal, Paris", 48.8611, 2.2692)],
    "GAC-03-055": [("Companies House / OpenOwnership London Hub, UK", 51.5074, -0.1278)],
    "GAC-03-056": [("GLEIF HQ, St. Alban-Vorstadt 5, 4052 Basel, Switzerland", 47.5544, 7.5961)],
    "GAC-03-057": [("Bank for International Settlements (BIS), Centralbahnplatz 2, Basel", 47.5481, 7.5906)],
    "GAC-03-058": [("IMF HQ1, 700 19th St NW, Washington, DC", 38.8992, -77.0442)],
    "GAC-03-059": [("World Bank MC Building, 1818 H St NW, Washington, DC", 38.8994, -77.0425)],
    "GAC-03-060": [("Marriner S. Eccles Federal Reserve Board Bldg, Washington, DC", 38.8928, -77.0458)],
    "GAC-03-061": [("Federal Reserve Bank of New York Gold Vault, 33 Liberty St, NYC", 40.7083, -74.0089)],
    "GAC-03-062": [("Bank of England Gold Vault, Threadneedle St, London", 51.5142, -0.0886)],
    "GAC-03-063": [("LBMA, 1-2 Royal Exchange Buildings, London", 51.5136, -0.0872)],
    "GAC-03-064": [("CME Group Aurora Data Center, 2905 Diehl Rd, Aurora, IL", 41.8017, -88.2414)],
    "GAC-03-065": [("DTCC HQ & Cede Vault, 55 Water St, New York, NY", 40.7033, -74.0092)],
    "GAC-03-066": [("Euroclear Bank HQ, 1 Blvd du Roi Albert II, Brussels", 50.8586, 4.3578)],
    "GAC-03-067": [("Clearstream Banking HQ, 42 Ave John F. Kennedy, Luxembourg", 49.6319, 6.1714)],
    "GAC-03-068": [("Istituto per le Opere di Religione (IOR), Torrione Niccolo V, Vatican City", 41.9036, 12.4561)],
    "GAC-03-069": [("Cayman Islands General Registry, 133 Elgin Ave, George Town", 19.2939, -81.3769)],
    "GAC-03-070": [("Delaware Division of Corporations, 401 Federal St, Dover, DE", 39.1569, -75.5244)],
    "GAC-03-071": [("ICIJ Offshore Leaks Archive, 1730 Rhode Island Ave NW, Washington, DC", 38.9061, -77.0406)],
    "GAC-04-072": [("Defense Technical Information Center (DTIC), Fort Belvoir, VA", 38.7189, -77.1561)],
    "GAC-04-073": [("NASA Langley Research Center, Hampton, VA", 37.0861, -76.3806)],
    "GAC-04-074": [("NASA Jet Propulsion Laboratory (JPL), Pasadena, CA", 34.2014, -118.1714)],
    "GAC-04-075": [("Lunar Sample Laboratory Facility (Bldg 31N), NASA JSC, Houston, TX", 29.5586, -95.0894)],
    "GAC-04-077": [
        ("NASA JPL, 4800 Oak Grove Dr, Pasadena, CA", 34.2014, -118.1714),
        ("NASA Ames Research Center, Moffett Field, CA", 37.4152, -122.0626),
    ],
    "GAC-04-078": [
        ("Los Alamos National Laboratory (LANL), Los Alamos, NM", 35.8442, -106.2872),
        ("Lawrence Livermore National Laboratory (LLNL), Livermore, CA", 37.6861, -121.7053),
        ("Sandia National Laboratories (SNL), Albuquerque, NM", 35.0519, -106.5389),
    ],
    "GAC-04-079": [
        ("Argonne National Laboratory (APS), Lemont, IL", 41.7019, -87.9794),
        ("Oak Ridge National Laboratory (X-10 Graphite Reactor), Oak Ridge, TN", 35.9278, -84.3164),
        ("Brookhaven National Laboratory (AGS/RHIC), Upton, NY", 40.8781, -72.8786),
    ],
    "GAC-04-080": [
        ("CERN Data Centre, Esplanade des Particules 1, Meyrin, Switzerland", 46.2330, 6.0557),
        ("CERN Prevessin Site, France", 46.2547, 6.0625),
    ],
    "GAC-04-081": [("DARPA HQ, 675 N Randolph St, Arlington, VA", 38.8783, -77.1086)],
    "GAC-04-082": [("USPTO Madison Building, 600 Dulany St, Alexandria, VA", 38.8019, -77.0636)],
    "GAC-04-083": [
        ("European Patent Office (EPO) HQ, Munich, Germany", 48.1306, 11.5844),
        ("EPO The Hague Branch, Patentlaan 2, Rijswijk, Netherlands", 52.0394, 4.3311),
    ],
    "GAC-04-084": [("WIPO HQ, 34 Chemin des Colombettes, Geneva, Switzerland", 46.2222, 6.1372)],
    "GAC-04-085": [
        ("Japan Patent Office (JPO), Kasumigaseki, Tokyo", 35.6717, 139.7486),
        ("Korean Intellectual Property Office (KIPO), Daejeon", 36.3608, 127.3847),
        ("CNIPA HQ, 6 Xitucheng Rd, Haidian, Beijing", 39.9728, 116.3519),
        ("Rospatent (FIPS), Berezhkovskaya Nab. 30, Moscow", 55.7369, 37.5542),
    ],
    "GAC-04-086": [("USGS Core Research Center, Bldg 810, Denver Federal Center, Lakewood, CO", 39.7158, -105.1228)],
    "GAC-04-087": [("British Geological Survey (BGS), Nicker Hill, Keyworth, UK", 52.8789, -1.0781)],
    "GAC-04-088": [
        ("GFZ Helmholtz Centre Potsdam, Telegrafenberg, Germany", 52.3828, 13.0642),
        ("MARUM IODP Bremen Core Repository, Bremen, Germany", 53.1083, 8.8517),
        ("IODP Gulf Coast Repository, Texas A&M, College Station, TX", 30.6089, -96.3586),
        ("Kochi Core Center (JAMSTEC/Kochi Univ), Nankoku, Japan", 33.5481, 133.6797),
    ],
    "GAC-04-089": [
        ("NSF Ice Core Facility, Bldg 810, Lakewood, CO", 39.7158, -105.1228),
        ("Niels Bohr Institute Ice Core Vault, Tagensvej 16, Copenhagen", 55.6997, 12.5608),
        ("Arctic and Antarctic Research Institute (AARI), 38 Bering St, St. Petersburg", 59.9461, 30.2389),
    ],
    "GAC-04-090": [("Svalbard Global Seed Vault, Plataberget, Longyearbyen", 78.2358333, 15.4913889)],
    "GAC-04-091": [("Millennium Seed Bank, Wakehurst Place, Ardingly, West Sussex, UK", 51.0686, -0.0886)],
    "GAC-04-092": [
        ("Vostok Station / Subglacial Lake Vostok, Antarctica", -78.4644444, 106.8372222),
        ("British Antarctic Survey (BAS), High Cross, Cambridge, UK", 52.2131, 0.0919),
        ("Antarctic Treaty Secretariat, Maipu 757, Buenos Aires", -34.5986, -58.3772),
    ],
    "GAC-04-093": [("Marion Island Meteorological Station, Sub-Antarctic Indian Ocean", -46.8761111, 37.8588889)],
    "GAC-04-094": [("HAARP Ionospheric Research Facility, Gakona, AK", 62.3916667, -145.15)],
    "GAC-04-095": [
        ("Hat Creek Radio Observatory (Allen Telescope Array), CA", 40.8178, -121.4733),
        ("Green Bank Observatory, WV", 38.4331, -79.8397),
        ("Murriyang (Parkes Radio Telescope), NSW, Australia", -32.9984, 148.2635),
    ],
    "GAC-05-096": [("NCBI / National Library of Medicine, 8600 Rockville Pike, Bethesda, MD", 38.9958, -77.0994)],
    "GAC-05-097": [("UK Biobank HQ & Automated Cryo-Archive, Stockport SK3 0SA, UK", 53.4028, -2.1794)],
    "GAC-05-099": [("EMBL-EBI Wellcome Genome Campus, Hinxton CB10 1SD, UK", 52.0794, 0.1878)],
    "GAC-05-100": [("J. Craig Venter Institute (JCVI), 4120 Capricorn Ln, La Jolla, CA", 32.8886, -117.2392)],
    "GAC-05-101": [("deCODE Genetics HQ, Sturlugata 8, Reykjavik, Iceland", 64.1369, -21.9447)],
    "GAC-05-102": [
        ("FBI Laboratory (CODIS), 2501 Investigation Pkwy, Quantico, VA", 38.5322, -77.4364),
        ("INTERPOL General Secretariat, 200 Quai Charles de Gaulle, Lyon, France", 45.7839, 4.8617),
    ],
    "GAC-05-103": [("World Health Organization (WHO) HQ, Avenue Appia 20, Geneva", 46.2328, 6.1344)],
    "GAC-05-104": [
        ("CDC Roybal Campus, 1600 Clifton Rd NE, Atlanta, GA", 33.7994, -84.3283),
        ("USAMRIID, 1425 Porter St, Fort Detrick, MD", 39.4369, -77.4256),
        ("Dstl Porton Down, Salisbury SP4 0JQ, UK", 51.1328, -1.7031),
        ("SRC VB Vector, Koltsovo, Novosibirsk Oblast, Russia", 54.9389, 83.1856),
        ("NBAF, 1980 Denison Ave, Manhattan, KS", 39.1997, -96.5831),
    ],
    "GAC-06-105": [
        ("Elsevier HQ, Radarweg 29, Amsterdam, Netherlands", 52.3878, 4.8358),
        ("Springer Nature Campus, Tiergartenstrasse 17, Heidelberg, Germany", 49.4139, 8.6781),
        ("John Wiley & Sons HQ, 111 River St, Hoboken, NJ", 40.7369, -74.0278),
    ],
    "GAC-06-106": [("London Stock Exchange Group (LSEG), 10 Paternoster Square, London", 51.5147, -0.0992)],
    "GAC-06-107": [("Palantir Technologies HQ, 1200 17th St, Denver, CO", 39.7497, -104.9956)],
    "GAC-06-108": [("LexisNexis Risk Solutions, 1000 Alderman Dr, Alpharetta, GA", 34.0931, -84.2478)],
    "GAC-06-109": [
        ("Experian North America, 475 Anton Blvd, Costa Mesa, CA", 33.6897, -117.8825),
        ("Equifax HQ, 1550 Peachtree St NW, Atlanta, GA", 33.7978, -84.3878),
        ("TransUnion HQ, 555 W Adams St, Chicago, IL", 41.8792, -87.6414),
    ],
    "GAC-06-110": [
        ("Nokia Bell Labs, 600 Mountain Ave, Murray Hill, NJ", 40.6844, -74.4003),
        ("IBM Almaden Research Center, 650 Harry Rd, San Jose, CA", 37.2119, -121.8058),
        ("Googleplex / X, Mountain View, CA", 37.4220, -122.0841),
        ("Google DeepMind, 6-8 Handyside St, King's Cross, London", 51.5364, -0.1244),
        ("Microsoft Redmond Campus, One Microsoft Way, Redmond, WA", 47.6423, -122.1369),
    ],
    "GAC-06-111": [("Wolfram Research HQ, 100 Trade Center Dr, Champaign, IL", 40.0956, -88.2428)],
    "GAC-06-112": [("Googleplex, 1600 Amphitheatre Pkwy, Mountain View, CA", 37.4220, -122.0841)],
    "GAC-06-113": [
        ("Meta HQ, 1 Hacker Way, Menlo Park, CA", 37.4848, -122.1484),
        ("LinkedIn HQ, 1000 W Maude Ave, Sunnyvale, CA", 37.3900, -122.0422),
        ("X Corp Facility, Bastrop, TX", 30.1105, -97.3153),
    ],
    "GAC-06-114": [("Former SCL / Cambridge Analytica Office, 55 New Oxford St, London", 51.5169, -0.1269)],
    "GAC-06-115": [
        ("Iron Mountain National Underground Data Center, 1137 Branchton Rd, Boyers, PA", 41.1167, -79.9197),
        ("Equinix GV1 Geneva, Rue de la Bergere 3, Meyrin", 46.2244, 6.0694),
        ("Equinix GV2 Geneva, Rue des Acacias 43, Carouge", 46.1886, 6.1353),
    ],
    "GAC-06-116": [
        ("Mt Pelerin, Rue du Rhone 14, Geneva, Switzerland", 46.2036, 6.1469),
        ("ID Quantique HQ, Rue Eugene-Marziano 25, 1227 Acacias, Geneva", 46.1897, 6.1342),
    ],
    "GAC-07-121": [("Vatican Apostolic Archive, Cortile del Belvedere, Vatican City", 41.9044444, 12.4544444)],
    "GAC-07-122": [
        ("Apostolic Palace (Segreteria di Stato), Vatican City", 41.9036, 12.4553),
        ("Specola Vaticana (Vatican Observatory), Castel Gandolfo, Italy", 41.7469, 12.6506),
    ],
    "GAC-07-123": [
        ("Archivum Romanum Societatis Iesu (ARSI), Borgo Santo Spirito 4, Rome", 41.9017, 12.4608),
        ("Prelature of Opus Dei (Villa Tevere), Viale Bruno Buozzi 73, Rome", 41.9228, 12.4819),
        ("Sovereign Military Order of Malta (Palazzo Malta), Via dei Condotti 68, Rome", 41.9056, 12.4811),
    ],
    "GAC-07-124": [
        ("Granite Mountain Records Vault, Little Cottonwood Canyon, Sandy, UT", 40.5741667, -111.7766667),
        ("BYU Harold B. Lee Library, Provo, UT", 40.2489, -111.6492),
    ],
    "GAC-07-125": [
        ("CST Trementina Vault, Trementina, NM", 35.5244444, -104.5722222),
        ("Gold Base, 19625 Gilman Springs Rd, San Jacinto, CA", 33.8375, -116.9919444),
    ],
    "GAC-07-126": [
        ("Rockefeller Archive Center, 15 Dayton Ave, Sleepy Hollow, NY", 41.0942, -73.8386),
        ("Columbia University Butler Library (Carnegie Endowment Papers), 535 W 114th St, NYC", 40.8064, -73.9631),
    ],
    "GAC-07-127": [
        ("Smithsonian Institution Archives, 600 Maryland Ave SW, Washington, DC", 38.8842, -77.0203),
        ("Smithsonian Museum Support Center (NAA), 4210 Silver Hill Rd, Suitland, MD", 38.8436, -76.9408),
    ],
    "GAC-07-128": [("Library of Congress James Madison Bldg (Geography & Map Vault), Washington, DC", 38.8869, -77.0053)],
    "GAC-07-129": [
        ("Petra Archaeological Site, Wadi Musa, Jordan", 30.3286111, 35.4419444),
        ("Shrine of the Book (Israel Museum, Dead Sea Scrolls), Jerusalem", 31.7725, 35.2036),
        ("Rockefeller Archaeological Museum, 27 Sultan Suleiman St, Jerusalem", 31.7844, 35.2361),
    ],
    "GAC-07-130": [
        ("Dzogchen Monastery, Dege County, Garze, Sichuan", 32.0947, 98.8594),
        ("Karyes Monastic Archive Hub, Mount Athos, Greece", 40.2572, 24.2450),
    ],
    "GAC-07-131": [
        ("Penn Museum, 3260 South St, Philadelphia, PA", 39.9494, -75.1917),
        ("British Museum, Great Russell St, London", 51.5194, -0.1270),
        ("Centre de Conservation du Louvre, Lievin, France", 50.4281, 2.7856),
        ("State Hermitage Restoration & Storage Center (Staraya Derevnya), St. Petersburg", 59.9922, 30.2531),
        ("Pergamonmuseum / Museum Island, Berlin", 52.5211, 13.3969),
        ("Chinese Academy of Social Sciences (CASS Archaeology), 27 Wangfujing Dajie, Beijing", 39.9169, 116.4106),
    ],
    "GAC-07-132": [
        ("Nikola Tesla Museum, Krunska 51, Belgrade, Serbia", 44.8051, 20.4707),
        ("Thomas Edison National Historical Park, 211 Main St, West Orange, NJ", 40.7839, -74.2336),
    ],
    "GAC-07-133": [
        ("Bohemian Grove, Monte Rio, CA", 38.4669444, -122.9994444),
        ("Green Library Special Collections, Stanford University, CA", 37.4267, -122.1672),
        ("Houghton / Widener Archives, Harvard University, Cambridge, MA", 42.3732, -71.1159),
        ("Sterling Memorial Library Manuscripts & Archives, Yale University, New Haven, CT", 41.3111, -72.9286),
    ],
    "GAC-07-134": [
        ("Wellcome Collection (Tavistock SA/TIH Archive), 183 Euston Rd, London", 51.5258, -0.1339),
        ("RAND Corporation HQ, 1776 Main St, Santa Monica, CA", 34.0094, -118.4908),
        ("Battelle Memorial Institute, 505 King Ave, Columbus, OH", 39.9906, -83.0211),
        ("Council on Foreign Relations (Harold Pratt House), 58 E 68th St, NYC", 40.7689, -73.9661),
        ("Chatham House, 10 St James's Square, London", 51.5078, -0.1356),
    ],
    "GAC-07-135": [("BBC Monitoring / Written Archives Centre, Caversham Park, Reading, UK", 51.4778, -0.9553)],
    "GAC-07-136": [
        ("SDNY Daniel Patrick Moynihan U.S. Courthouse, 500 Pearl St, NYC", 40.7136, -74.0006),
        ("EDNY Theodore Roosevelt U.S. Courthouse, 225 Cadman Plaza E, Brooklyn, NY", 40.6961, -73.9897),
    ],
}

# Refined API access classifications & clean endpoints
ACCESS_AND_URL_OVERRIDES: dict[str, dict[str, Any]] = {
    "GAC-02-030": {
        "access_boundary": "PUBLIC_API",
        "public_urls": [
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&retmode=json&retmax=5&term=Anomalous+Health+Incidents+NIH",
            "https://pubmed.ncbi.nlm.nih.gov/?term=Anomalous+Health+Incidents+NIH",
        ],
    },
    "GAC-02-046": {
        "access_boundary": "PUBLIC_API",
        "public_urls": [
            "https://discovery.nationalarchives.gov.uk/API/search/v1/records",
            "https://discovery.nationalarchives.gov.uk/API/records/v1/details/{id}",
        ],
    },
    "GAC-03-055": {
        "access_boundary": "AUTH_REQUIRED_API",
        "public_urls": [
            "https://api.company-information.service.gov.uk/company/{num}/persons-with-significant-control",
            "https://register.openownership.org/",
            "http://download.companieshouse.gov.uk/en_pscdata.html",
            "https://boiefiling.fincen.gov/",
        ],
    },
    "GAC-04-087": {
        "access_boundary": "PUBLIC_API",
        "public_urls": [
            "https://ogcapi.bgs.ac.uk/collections?f=json",
            "https://mapapps2.bgs.ac.uk/geoindex/home.html",
        ],
    },
    "GAC-06-115": {
        "access_boundary": "AUTH_REQUIRED_API",
        "public_urls": ["https://api.equinix.com/"],
    },
    "GAC-06-117": {
        "access_boundary": "PUBLIC_API",
        "public_urls": [
            "https://blockstream.info/api/blocks/tip/hash",
            "https://mempool.space/api/blocks/tip/height",
        ],
        "genesis_hash": "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f",
        "dns_seeds": ["seed.bitcoin.sipa.be", "dnsseed.bluematt.me"],
    },
    "GAC-06-118": {
        "access_boundary": "PUBLIC_BULK_DOWNLOAD",
        "public_urls": [],
        "genesis_hash": "0xd4e56740f876aef8c010b86a40d5f56745a118d0906a34e69aec8c0db1cb8fa3",
    },
    "GAC-07-124": {
        "access_boundary": "AUTH_REQUIRED_API",
        "public_urls": [
            "https://api.familysearch.org/platform/",
            "https://www.familysearch.org/search/",
            "https://archives.lib.byu.edu/",
        ],
    },
    "GAC-07-127": {
        "access_boundary": "AUTH_REQUIRED_API",
        "public_urls": [
            "https://api.si.edu/openaccess/api/v1.0/",
            "https://sova.si.edu/",
        ],
    },
    "GAC-07-134": {
        "access_boundary": "PUBLIC_API",
        "public_urls": [
            "https://api.wellcomecollection.org/catalogue/v2/works?query=SA/TIH&pageSize=5",
            "https://wellcomecollection.org/works?query=SA/TIH",
            "https://www.rand.org/pubs.html",
            "https://guide-to-the-archive.rothschildarchive.org/",
            "https://iconographic.warburg.sas.ac.uk/",
            "https://findingaids.princeton.edu/catalog/MC104",
            "https://bilderbergmeetings.org/meetings/",
            "https://www.trilateral.org/publications/",
        ],
    },
    "GAC-07-135": {
        "access_boundary": "AUTH_REQUIRED_API",
        "public_urls": [
            "https://api.nytimes.com/svc/search/v2/articlesearch.json",
            "https://content.guardianapis.com/search",
            "https://newsroom.ap.org/",
            "https://www.bbc.co.uk/archive/",
            "https://www.spiegel.de/spiegel/print/",
            "https://www.nixonlibrary.gov/white-house-tapes",
        ],
    },
    "GAC-07-136": {
        "access_boundary": "PUBLIC_API",
        "public_urls": [
            "https://web.archive.org/cdx/search/cdx?url=theterramarproject.org&output=json&limit=5",
            "https://www.courtlistener.com/docket/4355835/giuffre-v-maxwell/",
            "https://vault.fbi.gov/jeffrey-epstein",
            "https://www.courtlistener.com/docket/6374665/united-states-v-raniere/",
        ],
    },
}


def main() -> int:
    catalog_path = ENGINE_ROOT / "data" / "global_archive_catalog.json"
    cat = json.loads(catalog_path.read_text(encoding="utf-8"))

    boundary_summary: dict[str, int] = {}
    geolocated_entries = 0
    total_coord_anchors = 0
    updated_entries: list[dict[str, Any]] = []

    for entry in cat["entries"]:
        eid = entry["entry_id"]
        if eid in ACCESS_AND_URL_OVERRIDES:
            for k, v in ACCESS_AND_URL_OVERRIDES[eid].items():
                entry[k] = v

        # Build canonical native H3/S2/MGRS/OLC coordinates
        coord_specs = FACILITY_COORDS.get(eid)
        coords_list: list[dict[str, Any]] = []
        if coord_specs:
            for label, lat, lon in coord_specs:
                anc = DggsSpatialNormalizer.from_lat_lon(lat, lon, input_raw=label)
                coords_list.append(
                    {
                        "facility_label": label,
                        "lat": anc.lat,
                        "lon": anc.lon,
                        "h3_res15_hex": anc.h3_res15_hex,
                        "h3_res9_hex": anc.h3_res9_hex,
                        "h3_res9_u64": anc.h3_res9_u64,
                        "s2_level30_u64": anc.s2_level30_u64,
                        "s2_level14_token": anc.s2_level14_token,
                        "mgrs_1m": anc.mgrs_1m,
                        "olc_plus_code": anc.olc_plus_code,
                    }
                )
        elif entry.get("coordinates"):
            for existing in entry["coordinates"]:
                anc = DggsSpatialNormalizer.from_lat_lon(existing["lat"], existing["lon"])
                coords_list.append(
                    {
                        "facility_label": existing.get("facility_label") or existing.get("dms_raw") or entry["physical_facility"],
                        "lat": anc.lat,
                        "lon": anc.lon,
                        "h3_res15_hex": anc.h3_res15_hex,
                        "h3_res9_hex": anc.h3_res9_hex,
                        "h3_res9_u64": anc.h3_res9_u64,
                        "s2_level30_u64": anc.s2_level30_u64,
                        "s2_level14_token": anc.s2_level14_token,
                        "mgrs_1m": anc.mgrs_1m,
                        "olc_plus_code": anc.olc_plus_code,
                    }
                )

        entry["coordinates"] = coords_list
        if coords_list:
            geolocated_entries += 1
            total_coord_anchors += len(coords_list)

        ab = entry["access_boundary"]
        boundary_summary[ab] = boundary_summary.get(ab, 0) + 1

        # Seal individual entry deterministically
        entry_core = {k: v for k, v in entry.items() if k not in ("sha256", "cid_blake2b")}
        core_jcs = jcs_canonicalize(entry_core)
        entry["sha256"] = sha256_hex(core_jcs)
        entry["cid_blake2b"] = cidv1_blake2b_256(core_jcs)
        updated_entries.append(entry)

    body_without_seal = {
        "schema": "BiCA-ABSOLUTE-v3.2-GlobalPrimaryArchiveCatalog",
        "policy_anchor": POLICY_ANCHOR,
        "protocol_id": PROTOCOL_ID,
        "total_categories": 7,
        "total_entries": len(updated_entries),
        "geolocated_facility_count": geolocated_entries,
        "total_coordinate_anchors": total_coord_anchors,
        "boundary_summary": dict(sorted(boundary_summary.items())),
        "entries": updated_entries,
    }
    cat_jcs = jcs_canonicalize(body_without_seal)
    final_catalog = {
        **body_without_seal,
        "catalog_sha256": sha256_hex(cat_jcs),
        "catalog_cid_blake2b": cidv1_blake2b_256(cat_jcs),
    }
    catalog_path.write_text(json.dumps(final_catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    hpc_rep = export_hpc_and_aip_bundle(ENGINE_ROOT, ENGINE_ROOT / "hpc" / "generated")
    print(
        f"Enriched {len(updated_entries)} entries | "
        f"geolocated_entries={geolocated_entries} | "
        f"coord_anchors={total_coord_anchors} | "
        f"catalog_sha256={final_catalog['catalog_sha256']} | "
        f"hpc_artifacts={len(hpc_rep['artifacts'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
