FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
# Reuse the team's hash-pinned dependency lock, not the API application.
COPY services/api/requirements.txt requirements.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.txt
COPY services/monitoring/ monitoring/
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "monitoring.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
