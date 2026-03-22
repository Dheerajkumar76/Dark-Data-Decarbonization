FROM python:3.10-slim

WORKDIR /app

# Install dependencies
RUN pip install --no-cache-dir numpy pandas prometheus-client

# Copy source code
COPY pso_optimizer.py .

# Create directories
RUN mkdir -p /app/data /app/output

# Environment variables
ENV DATA_DIR=/app/data
ENV OUTPUT_DIR=/app/output
ENV MODEL_TYPE=ml
ENV METRICS_PORT=8001

# Expose metrics port
EXPOSE 8001

# Run the optimizer
CMD ["python", "pso_optimizer.py"]
