FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
        libssl-dev \
        librdkafka-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy entire processor package into /app/processor
COPY . /app/processor

ENV PYTHONUNBUFFERED=1
# Make /app root of PYTHONPATH so "import processor.*" works
ENV PYTHONPATH=/app

CMD ["python", "-m", "processor.main"]
