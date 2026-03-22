FROM python:3.10-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY monitoring_service.py .

# Environment
ENV METRICS_PORT=9100
ENV DATA_DIR=/app/data
ENV OUTPUT_DIR=/app/output

EXPOSE 9100

CMD ["python", "monitoring_service.py"]
