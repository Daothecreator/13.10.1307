PYTHON ?= python3
RUNTIME_DIR ?= runtime
PORT ?= 8790

.PHONY: test pipeline verify serve container apptainer

test:
	$(PYTHON) -m unittest discover -s tests -p "test_*.py" -v

pipeline:
	$(PYTHON) service/cli.py pipeline-live --runtime-dir $(RUNTIME_DIR)

verify:
	$(PYTHON) service/cli.py verify --db $(RUNTIME_DIR)/global_scitt_causal_fabric.sqlite3

serve:
	$(PYTHON) service/cli.py serve --db $(RUNTIME_DIR)/global_scitt_causal_fabric.sqlite3 --host 127.0.0.1 --port $(PORT)

container:
	docker build --platform linux/amd64 -t zero-azimuth/global-ipld-scitt-fabric:1.0.0 .

apptainer:
	apptainer build apptainer_scitt_fabric.sif apptainer_scitt_fabric.def
