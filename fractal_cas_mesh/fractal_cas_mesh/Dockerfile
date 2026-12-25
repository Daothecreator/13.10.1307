FROM python:3.12-slim
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir numpy sympy mpmath && pip install --no-cache-dir --no-deps -e .
EXPOSE 8080
CMD ["python3", "-m", "fractal_cas_mesh.cli", "serve", "--db", "/data/node.db", "--host", "0.0.0.0", "--port", "8080", "--seed"]
