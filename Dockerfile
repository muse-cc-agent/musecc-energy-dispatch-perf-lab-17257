FROM python:3.12.7-slim-bookworm AS base
WORKDIR /workspace
COPY app /workspace/app
ENV PYTHONPATH=/workspace/app PYTHONDONTWRITEBYTECODE=1
CMD ["python3", "-m", "gridguard", "bench", "--records", "20000", "--seed", "17257"]

FROM base AS verify
COPY tests /tests
COPY solution /solution
COPY reports /workspace/reports
COPY scripts /workspace/scripts
COPY milestones /workspace/milestones
COPY checkpoints /workspace/checkpoints
COPY instruction.md task.yaml README.md LICENSE /workspace/
COPY docs /workspace/docs
WORKDIR /workspace
CMD ["python3", "-m", "unittest", "discover", "-s", "/tests"]
