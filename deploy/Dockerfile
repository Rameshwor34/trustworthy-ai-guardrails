# The web service in a container: docker build -f deploy/Dockerfile -t behest .
ARG PYTHON=python:3.12-slim
FROM ${PYTHON}
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY behest_gate behest_gate
COPY examples examples
RUN pip install --no-cache-dir ".[signed]" && rm -rf /app/* && mkdir -p /setup /log && chown 10001:10001 /log
WORKDIR /setup
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8787/healthz', timeout=2)"]
ENTRYPOINT ["behest"]
CMD ["serve", "/setup/tools.yaml", "/setup/access.yaml", "--audit", "/log/"]
