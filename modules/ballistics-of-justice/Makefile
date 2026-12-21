CXX := g++
CXXFLAGS := -std=c++20 -O2 -Wall -Wextra -Werror -pedantic
BUILD_DIR := build
EDGE_BIN := $(BUILD_DIR)/geoint_fusion_kernel

.PHONY: all compile run test clean

all: compile test

compile: $(EDGE_BIN)

$(EDGE_BIN): edge_kernel/geoint_fusion_kernel.cpp
	mkdir -p $(BUILD_DIR)
	$(CXX) $(CXXFLAGS) -o $@ $<
	chmod +x hpc/submit_multicluster.sh

run: compile
	rm -f $(BUILD_DIR)/titan_worm_ledger.sqlite3*
	python3 core/hol_deontic_merkle_engine.py

test: compile
	python3 -m unittest discover -s tests -p "test_*.py" -v

clean:
	rm -rf $(BUILD_DIR)
