FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
COPY pyproject.toml README.md ./
COPY redteam ./redteam
COPY demo_target ./demo_target
COPY api ./api
RUN pip install ".[local-embeddings]"
COPY dashboard ./dashboard
COPY evals ./evals
COPY config.example.yaml ./
RUN useradd -m redteam && mkdir -p runs && chown -R redteam /app
USER redteam
EXPOSE 8000 8001 8501
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
