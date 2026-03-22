FROM python:3.10-slim

WORKDIR /app

RUN pip install --no-cache-dir numpy pandas prometheus-client requests

# Copy optimizer
COPY carbon_optimizer.py .
# Copy watttime_client from calculators (needed for WattTime API)
COPY watttime_client.py .

RUN mkdir -p /app/data /app/output

ENV DATA_DIR=/app/data
ENV OUTPUT_DIR=/app/output
ENV MODEL_TYPE=ml
ENV SOURCE_REGION=us-east-1
ENV METRICS_PORT=8004
ENV WATTTIME_USERNAME=""
ENV WATTTIME_PASSWORD=""

EXPOSE 8004

CMD ["python", "carbon_optimizer.py"]
