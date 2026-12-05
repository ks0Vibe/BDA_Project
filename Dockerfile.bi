FROM python:3.11-slim-bookworm
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements-bi.txt ./
RUN pip install --no-cache-dir -r requirements-bi.txt
COPY bi/ ./bi/
EXPOSE 8501
CMD ["streamlit", "run", "bi/app.py", "--server.address=0.0.0.0", "--server.port=8501", "--browser.gatherUsageStats=false"]
