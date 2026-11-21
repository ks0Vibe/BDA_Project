FROM python:3.11-slim-bookworm
ENV PYTHONUNBUFFERED=1 MPLBACKEND=Agg OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY churn_project/ ./churn_project/
COPY tdg_generator/ ./tdg_generator/
COPY scripts/ ./scripts/
COPY main.py config.json ./
CMD ["python", "main.py", "--config", "config.json"]
