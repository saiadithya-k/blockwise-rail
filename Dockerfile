FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
COPY blockwise ./blockwise
COPY data ./data
COPY results ./results
RUN pip install --no-cache-dir -e . && python -m blockwise.cli train
RUN useradd -m app && mkdir -p state && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["blockwise", "serve", "--host", "0.0.0.0"]
