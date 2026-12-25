# OPC UA (IEC 62541 / OPC 10000 Parts 1-30) Formal Wire & Information Model Specification
# Generated UTC: 2026-12-25T10:05:33.316176+00:00
# Primary Sources:
#   - https://reference.opcfoundation.org/
#   - https://github.com/OPCFoundation/UA-Nodeset
#   - https://www.iana.org/assignments/service-names-port-numbers/service-names-port-numbers.csv

[TRANSPORT_LAYER_4840_TCP]
protocol = OPC UA Binary (UA-TCP / UA-SC / UA-Binary, IEC 62541-6)
iana_port_tcp = 4840 (opcua-tcp)
iana_port_tls = 4843 (opcua-tls)
header_format = <3s c I (MessageType[3], ChunkType[1], MessageSize[UInt32 LE])
message_types = HEL, ACK, ERR, RHE, OPN, CLO, MSG
chunk_types = F (Final), C (Intermediate), A (Abort)
byte_order = little-endian
datetime_epoch = 1601-01-01T00:00:00Z (100-nanosecond FILETIME intervals)

[PRIMARY_SCHEMA_METRICS]
nodeset2_core_model_uri = http://opcfoundation.org/UA/
nodeset2_core_version = 1.05.07
nodeset2_core_publication_date = 2026-07-30T00:00:00Z
nodeset2_core_total_nodes = 5477
nodeset2_core_total_references = 17262
nodeset2_services_total_nodes = 6175
binary_schema_bsd_total_types = 471
nodeids_csv_rows = 14771
status_codes_csv_rows = 274
attribute_ids_csv_rows = 27
server_capabilities_csv_rows = 39
unece_engineering_units_rows = 1828

[OPC_10000_PARTS_1_TO_26_PUBLISHED]
part_01 = OPC 10000-1 | v1.05.06 | 2025-10-22 | OPC-10000-1 – OPC Unified Architecture - Part 1: Overview and Concepts | https://reference.opcfoundation.org/specs/OPC-10000-1
part_02 = OPC 10000-2 | v1.05.06 | 2025-10-22 | OPC-10000-2 – OPC Unified Architecture - Part 2: Security Model | https://reference.opcfoundation.org/specs/OPC-10000-2
part_03 = OPC 10000-3 | v1.05.06 | 2025-10-22 | OPC-10000-3 – OPC Unified Architecture - Part 3: Address Space Model | https://reference.opcfoundation.org/specs/OPC-10000-3
part_04 = OPC 10000-4 | v1.05.07 | 2026-04-15 | OPC-10000-4 – OPC Unified Architecture - Part 4: Services | https://reference.opcfoundation.org/specs/OPC-10000-4
part_05 = OPC 10000-5 | v1.05.06 | 2025-10-22 | OPC-10000-5 – OPC Unified Architecture - Part 5: Information Model | https://reference.opcfoundation.org/specs/OPC-10000-5
part_06 = OPC 10000-6 | v1.05.07 | 2026-04-15 | OPC-10000-6 – OPC Unified Architecture - Part 6: Mappings | https://reference.opcfoundation.org/specs/OPC-10000-6
part_07 = OPC 10000-7 | v1.05.02 | 2022-11-01 | OPC-10000-7 – OPC Unified Architecture - Part 7: Profiles | https://reference.opcfoundation.org/specs/OPC-10000-7
part_08 = OPC 10000-8 | v1.05.07 | 2026-04-15 | OPC-10000-8 – OPC Unified Architecture - Part 8: Data Access | https://reference.opcfoundation.org/specs/OPC-10000-8
part_09 = OPC 10000-9 | v1.05.06 | 2025-10-22 | OPC-10000-9 – OPC Unified Architecture - Part 9: Alarms & Conditions | https://reference.opcfoundation.org/specs/OPC-10000-9
part_10 = OPC 10000-10 | v1.05.00 | 2021-10-15 | OPC-10000-10 – OPC Unified Architecture - Part 10: Programs | https://reference.opcfoundation.org/specs/OPC-10000-10
part_11 = OPC 10000-11 | v1.05.04 | 2024-10-15 | OPC-10000-11 – OPC Unified Architecture - Part 11: Historical Access | https://reference.opcfoundation.org/specs/OPC-10000-11
part_12 = OPC 10000-12 | v1.05.07 | 2026-04-15 | OPC-10000-12 – OPC Unified Architecture - Part 12: Discovery and Global Services | https://reference.opcfoundation.org/specs/OPC-10000-12
part_13 = OPC 10000-13 | v1.05.07 | 2026-04-15 | OPC-10000-13 – OPC Unified Architecture - Part 13: Aggregates | https://reference.opcfoundation.org/specs/OPC-10000-13
part_14 = OPC 10000-14 | v1.05.06 | 2025-10-22 | OPC-10000-14 – OPC Unified Architecture - Part 14: PubSub | https://reference.opcfoundation.org/specs/OPC-10000-14
part_15 = OPC 10000-15 | v1.05.04 | 2024-10-15 | OPC-10000-15 – OPC Unified Architecture - Part 15: Safety | https://reference.opcfoundation.org/specs/OPC-10000-15
part_16 = OPC 10000-16 | v1.05.04 | 2024-10-15 | OPC-10000-16 – OPC Unified Architecture - Part 16: State Machines | https://reference.opcfoundation.org/specs/OPC-10000-16
part_17 = OPC 10000-17 | v1.05.07 | 2026-04-15 | OPC-10000-17 – OPC Unified Architecture - Part 17: Alias Names | https://reference.opcfoundation.org/specs/OPC-10000-17
part_18 = OPC 10000-18 | v1.05.06 | 2025-10-22 | OPC-10000-18 – OPC Unified Architecture - Part 18: Role-Based Security | https://reference.opcfoundation.org/specs/OPC-10000-18
part_19 = OPC 10000-19 | v1.05.03 | 2023-12-31 | OPC-10000-19 – OPC Unified Architecture - Part 19: Dictionary Reference | https://reference.opcfoundation.org/specs/OPC-10000-19
part_20 = OPC 10000-20 | v1.05.06 | 2025-10-22 | OPC-10000-20 – OPC Unified Architecture - Part 20: File Transfer | https://reference.opcfoundation.org/specs/OPC-10000-20
part_21 = OPC 10000-21 | v1.05.04 | 2024-10-15 | OPC-10000-21 – OPC Unified Architecture - Part 21: Device Onboarding | https://reference.opcfoundation.org/specs/OPC-10000-21
part_22 = OPC 10000-22 | v1.05.04 | 2024-10-15 | OPC-10000-22 – OPC Unified Architecture - Part 22: Base Network Model | https://reference.opcfoundation.org/specs/OPC-10000-22
part_23 = OPC 10000-23 | v1.05.02 | 2022-11-01 | OPC-10000-23 – OPC Unified Architecture - Part 23: Common ReferenceTypes | https://reference.opcfoundation.org/specs/OPC-10000-23
part_24 = OPC 10000-24 | v1.05.02 | 2022-11-01 | OPC-10000-24 – OPC Unified Architecture - Part 24: Scheduler | https://reference.opcfoundation.org/specs/OPC-10000-24
part_25 = OPC 10000-25 | v1.05.06 | 2025-10-22 | OPC-10000-25 – OPC Unified Architecture - Part 25: Object Serialization | https://reference.opcfoundation.org/specs/OPC-10000-25
part_26 = OPC 10000-26 | v1.05.07 | 2026-04-15 | OPC-10000-26 – Part 26: LogObject - Part 26: LogObject Model | https://reference.opcfoundation.org/specs/OPC-10000-26

[OPC_10000_PARTS_27_TO_30_VERIFIED_NEGATIVE_RESULTS]
part_27 = OPC 10000-27 | HTTP_404 | NOT_PUBLISHED_IN_CORE_SERIES | https://reference.opcfoundation.org/specs/OPC-10000-27
part_28 = OPC 10000-28 | HTTP_404 | NOT_PUBLISHED_IN_CORE_SERIES | https://reference.opcfoundation.org/specs/OPC-10000-28
part_29 = OPC 10000-29 | HTTP_404 | NOT_PUBLISHED_IN_CORE_SERIES | https://reference.opcfoundation.org/specs/OPC-10000-29
part_30 = OPC 10000-30 | HTTP_404 | NOT_PUBLISHED_IN_CORE_SERIES | https://reference.opcfoundation.org/specs/OPC-10000-30
