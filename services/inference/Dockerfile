FROM python:3.10-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY *.py .

# Create directories
RUN mkdir -p /app/models /app/data /app/output

# Environment variables
ENV MODELS_DIR=/app/models
ENV DATA_DIR=/app/data
ENV OUTPUT_DIR=/app/output
ENV PORT=8080
ENV METRICS_PORT=8000

# Expose ports
EXPOSE 8080 8000

# Run the application
CMD ["python", "app.py"]
