FROM python:3.12.7-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/workspace/app
WORKDIR /workspace
RUN pip install --no-cache-dir pg8000==1.31.2 redis==5.2.1 scramp==1.5.0 asn1crypto==1.5.1 python-dateutil==2.9.0.post0 six==1.16.0
COPY --from=app_src . /workspace/app
COPY --from=db_src . /workspace/db/init
COPY --from=fixtures_src . /workspace/fixtures
CMD ["python3", "-B", "-m", "gridguard", "bench", "--records", "20000", "--seed", "17257"]
