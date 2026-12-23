ARG PYTHON=python:3.12-slim
FROM ${PYTHON}
WORKDIR /app
COPY pyproject.toml README.md ./
COPY behest_gate behest_gate
COPY guardrails guardrails
COPY examples examples
COPY isolated isolated
ARG PIP_INSTALL="pip install --no-cache-dir pydantic==2.* pyyaml==6.*"
RUN ${PIP_INSTALL}
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
