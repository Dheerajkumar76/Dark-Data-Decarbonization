FROM python:3.10-slim

WORKDIR /app

RUN pip install --no-cache-dir flask flask-cors pandas prometheus-client

COPY app.py .
COPY templates/ templates/

RUN mkdir -p /app/data /app/output /app/models

ENV DATA_DIR=/app/data
ENV OUTPUT_DIR=/app/output
ENV MODELS_DIR=/app/models
ENV PORT=5000

EXPOSE 5000

CMD ["python", "app.py"]
