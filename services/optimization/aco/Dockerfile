FROM python:3.10-slim

WORKDIR /app

RUN pip install --no-cache-dir numpy pandas prometheus-client

COPY aco_optimizer.py .

RUN mkdir -p /app/data /app/output

ENV DATA_DIR=/app/data
ENV OUTPUT_DIR=/app/output
ENV MODEL_TYPE=ml
ENV METRICS_PORT=8002

EXPOSE 8002

CMD ["python", "aco_optimizer.py"]
