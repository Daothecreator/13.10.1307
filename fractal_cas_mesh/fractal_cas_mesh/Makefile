.PHONY: test run-node1 run-node2

test:
	python3 -m unittest discover -s tests -v

run-node1:
	python3 -m fractal_cas_mesh.cli serve --db ./data/node1.db --node-id node-alpha --port 8081 --seed

run-node2:
	python3 -m fractal_cas_mesh.cli serve --db ./data/node2.db --node-id node-beta --port 8082 --peer http://127.0.0.1:8081
