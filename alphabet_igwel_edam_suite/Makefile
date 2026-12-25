CC      := gcc
CXX     := g++
CFLAGS  := -std=c11 -O3 -Wall -Wextra -Werror
CXXFLAGS:= -std=c++20 -O3 -Wall -Wextra -Werror
SANFLAGS:= -O1 -g -fsanitize=address,undefined -Wall -Wextra -Werror
BUILD   := build

.PHONY: all clean test san verify

all: $(BUILD)/alphabet_control_manifold $(BUILD)/igwel_strap1_cds_guard

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/alphabet_control_manifold: c11/alphabet_control_manifold.c c11/alphabet_control_manifold.h | $(BUILD)
	$(CC) $(CFLAGS) c11/alphabet_control_manifold.c -o $@ -lcrypto -lm

$(BUILD)/alphabet_control_manifold_lib.o: c11/alphabet_control_manifold.c c11/alphabet_control_manifold.h | $(BUILD)
	$(CC) $(CFLAGS) -DACM_LIB_ONLY -c c11/alphabet_control_manifold.c -o $@

$(BUILD)/igwel_strap1_cds_guard: cpp20/igwel_strap1_cds_guard.cpp $(BUILD)/alphabet_control_manifold_lib.o c11/alphabet_control_manifold.h | $(BUILD)
	$(CXX) $(CXXFLAGS) cpp20/igwel_strap1_cds_guard.cpp $(BUILD)/alphabet_control_manifold_lib.o -o $@ -lssl -lcrypto -lm -ldl

san: | $(BUILD)
	$(CC) -std=c11 $(SANFLAGS) c11/alphabet_control_manifold.c -o $(BUILD)/alphabet_control_manifold_san -lcrypto -lm
	$(CC) -std=c11 $(SANFLAGS) -DACM_LIB_ONLY -c c11/alphabet_control_manifold.c -o $(BUILD)/alphabet_control_manifold_san.o
	$(CXX) -std=c++20 $(SANFLAGS) cpp20/igwel_strap1_cds_guard.cpp $(BUILD)/alphabet_control_manifold_san.o -o $(BUILD)/igwel_strap1_cds_guard_san -lssl -lcrypto -lm -ldl

verify: all san
	python3 scripts/run_e2e_verification.py

clean:
	rm -rf $(BUILD)
