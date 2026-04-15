# metric-narrative-inconsistency-sentry Docker Image
# Python 3.11 + Node.js 18

FROM python:3.11-slim

# Install Node.js 18
RUN apt-get update && apt-get install -y curl \
    && curl -fsSL https://deb.nodesource.com/setup_18.x | bash - \
    && apt-get install -y nodejs \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first for caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . .

# Install Node.js dependencies and build TypeScript
RUN npm install \
    && npm run build

# Create necessary directories
RUN mkdir -p data logs report_output

# Expose API port
EXPOSE 8000

# Default command: start API server
CMD ["python", "-m", "src.api_server", "--host", "0.0.0.0", "--port", "8000"]