FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip install --no-cache-dir . \
    && useradd --system --uid 10001 --create-home atof
USER 10001
EXPOSE 8443
ENTRYPOINT ["python", "-m", "atof.enterprise", "serve"]
CMD ["--host", "0.0.0.0", "--port", "8443", "--db", "/data/enterprise.db", "--cert", "/tls/server.crt", "--key", "/tls/server.key"]
