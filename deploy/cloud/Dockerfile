FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip install --no-cache-dir . && useradd --system --uid 10001 --create-home atof
USER 10001
EXPOSE 8080
ENV ATOF_ANALYTICS_ENABLED=0 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
CMD ["python","-m","uvicorn","atof.cloud_api:create_app","--factory","--host","0.0.0.0","--port","8080","--no-proxy-headers","--no-access-log","--limit-concurrency","64"]
