.PHONY: run-mode-a test build-bpf up down clean

PYTHON ?= python3
CLANG ?= clang

run-mode-a:
	$(PYTHON) reality_terminal.py --host 127.0.0.1 --port 8080

test:
	$(PYTHON) -m unittest tests/test_suite.py -v

build-bpf:
	mkdir -p build/bpf
	$(CLANG) -O2 -g -target bpf -c edge/bpf/audit_cred_prepare.bpf.c -o build/bpf/audit_cred_prepare.bpf.o || true
	$(CLANG) -O2 -g -target bpf -c edge/bpf/xdp_cns_mirror.bpf.c -o build/bpf/xdp_cns_mirror.bpf.o || true

up:
	docker compose up -d --build

down:
	docker compose down

clean:
	rm -rf runtime/archives/*.zip runtime/archives/*.tar.gz build/
