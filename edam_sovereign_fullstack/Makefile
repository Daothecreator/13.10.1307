CXX := g++
CXXFLAGS := -std=c++20 -O3 -Wall -Wextra -Werror
LDFLAGS := -lssl -lcrypto /usr/lib/x86_64-linux-gnu/libsqlite3.so.0

.PHONY: all gateway test clean

all: gateway

gateway: build/igwel_edam_gateway

build/igwel_edam_gateway: gateway/igwel_edam_gateway.cpp
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $< -o $@ $(LDFLAGS)

test: gateway
	./build/igwel_edam_gateway --self-test /tmp/igwel_worm_selftest.db
	python3 tests/run_full_verification.py

clean:
	rm -rf build /tmp/igwel_worm_selftest.db
