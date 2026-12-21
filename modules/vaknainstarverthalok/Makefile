CXX := g++
CC := gcc
CXXFLAGS := -std=c++20 -O3 -Wall -Wextra -Werror
CFLAGS := -std=c11 -O3 -Wall -Wextra
SQLITE_LIB := -lsqlite3

.PHONY: all binaries gateway terminal test clean

all: binaries

binaries: \
	build/igwel_edam_gateway \
	build/sovereign_truetime_casl_engine \
	build/logos_interpreted_logic \
	build/cds_guard_bridge \
	build/cpp_hpc_runtime \
	build/zafla_ringbuf_bridge \
	build/zafla_attestation_engine \
	build/absolute_stlc_core

gateway: build/igwel_edam_gateway

build/igwel_edam_gateway: gateway/igwel_edam_gateway.cpp
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $< -o $@ -lssl -lcrypto $(SQLITE_LIB)

build/sovereign_truetime_casl_engine: core/sovereign_truetime_casl_engine.cpp
	@mkdir -p build
	$(CXX) $(CXXFLAGS) -pthread $< -o $@

build/logos_interpreted_logic: core/logos_interpreted_logic.cpp
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $< -o $@

build/cds_guard_bridge: sdk/cpp/cds_guard_bridge.cpp
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $< -o $@

build/cpp_hpc_runtime: hpc/cpp_hpc_runtime.cpp
	@mkdir -p build
	$(CXX) $(CXXFLAGS) -pthread $< -o $@

build/zafla_ringbuf_bridge: attestation/zafla_ringbuf_bridge.c
	@mkdir -p build
	$(CC) $(CFLAGS) $< -o $@ -lssl -lcrypto -lcurl

build/zafla_attestation_engine: attestation/zafla_attestation_engine.c
	@mkdir -p build
	$(CC) $(CFLAGS) $< -o $@ -lssl -lcrypto -lcurl -ltss2-esys -ltss2-mu -ltss2-rc

build/absolute_stlc_core: vendor_repos/absolute/c_core/test_core.c vendor_repos/absolute/c_core/core/stlc_policy_engine.c vendor_repos/absolute/c_core/utils/crypto_utils.c vendor_repos/absolute/c_core/utils/hash_table.c vendor_repos/absolute/c_core/utils/ring_buffer.c
	@mkdir -p build
	$(CC) $(CFLAGS) -Wno-unused-parameter -Werror -Ivendor_repos/absolute/c_core $^ -o $@ -lssl -lcrypto -lpthread

terminal: build/absolute_stlc_core
	python3 reality_terminal.py

test: binaries
	./build/igwel_edam_gateway --self-test /tmp/igwel_worm_selftest.db
	./build/absolute_stlc_core
	python3 tests/test_issue1_audit_remediations.py
	python3 tests/run_full_verification.py
	python3 run_full_stack_verification.py
	python3 tests/run_reality_organism_verification.py
	python3 -I reality-verification-engine/tests/test_suite.py
	python3 reality-verification-engine/tests/test_suite.py

clean:
	rm -rf build /tmp/igwel_worm_selftest.db sdk/cpp/cds_guard_bridge hpc/cpp_hpc_runtime
