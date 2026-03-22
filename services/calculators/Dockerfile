FROM python:3.10-slim

WORKDIR /app

RUN pip install --no-cache-dir pandas prometheus-client requests flask

COPY *.py .

RUN mkdir -p /app/data /app/output

ENV DATA_DIR=/app/data
ENV OUTPUT_DIR=/app/output
ENV PORT=8090
ENV METRICS_PORT=9090

EXPOSE 8090 9090

CMD ["python", "metrics_aggregator.py"]
