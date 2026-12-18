FROM mcr.microsoft.com/playwright/python:v1.49.1-jammy

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    JOB_RADAR_DB_PATH=/app/data/job_radar.sqlite

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY fixtures ./fixtures

RUN pip install --no-cache-dir ".[browser]" \
    && mkdir -p /app/data /app/out

ENTRYPOINT ["job-radar"]
CMD ["run", "--source", "fixtures", "--out", "/app/out"]
