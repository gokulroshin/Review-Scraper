# Dockerfile for AI Product Review Intelligence Tool
FROM python:3.10-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy dependencies manifest
COPY requirements.txt .

# Install dependencies without app-store-scraper strict metadata conflict
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir app-store-scraper==0.3.5 --no-deps && \
    pip install --no-cache-dir -r requirements.txt

# Copy application source code
COPY . .

# Create data directories
RUN mkdir -p ./data ./data/chroma

# Expose Streamlit default port
EXPOSE 8501

HEALTHCHECK CMD curl --fail http://localhost:8501/_stcore/health || exit 1

# Launch Streamlit app
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
