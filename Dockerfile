# GATE Score Extractor – Docker image
FROM python:3.12-slim

WORKDIR /app

# Install runtime dependencies (minimal; pdfplumber may need libxml2)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2 \
    && rm -rf /var/lib/apt/lists/*

# Project files
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config.yaml .
COPY main.py .
COPY src/ src/

# Default: run pipeline with /data and /output (override with docker run or compose)
ENV DATA_ROOT=/data
ENV OUTPUT_DIR=/output

ENTRYPOINT ["python", "-u", "main.py"]
CMD ["/data", "--output", "/output"]
