FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY services/api/requirements.txt requirements.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.txt
COPY services/worker/__init__.py services/worker/events.py services/worker/report_events.py worker/
COPY services/report_generator/ report_generator/
USER 10001:10001
CMD ["python","-m","uvicorn","report_generator.main:app","--host","0.0.0.0","--port","8080","--no-access-log"]
