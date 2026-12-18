FROM python:3.11-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HEADLESS=1 \
    PORT=8787 \
    WORKER_TIMEZONE=Asia/Kolkata \
    WORKER_LOOKBACK_HOURS=24 \
    WORKER_POLL_SECONDS=300 \
    FACELESS_HOME=/data/faceless-home \
    CHROME=/usr/bin/chromium \
    PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium \
    REMOTION_CHROME_EXECUTABLE=/usr/bin/chromium \
    IN_THIS_TOWN_BLENDER=0 \
    IN_THIS_TOWN_BLENDER_REPLACE=0

# Install ffmpeg, headless Chromium + runtime deps, fontconfig, and Node.js 22
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash \
    ca-certificates \
    curl \
    ffmpeg \
    fontconfig \
    fonts-dejavu-core \
    git \
    gnupg \
    chromium \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libcairo2 \
    libcups2 \
    libdrm2 \
    libegl1 \
    libgbm1 \
    libgl1 \
    libnss3 \
    libpango-1.0-0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxkbcommon0 \
    libxrandr2 \
    xvfb \
    && (apt-get install -y --no-install-recommends libasound2 || apt-get install -y --no-install-recommends libasound2t64 || true) \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/* \
    && node --version && python3 --version && ffmpeg -version | head -n 1 && chromium --version

WORKDIR /app

# Install Python dependencies first for better layer caching
COPY requirements.txt ./
RUN python3 -m pip install --upgrade pip && pip install -r requirements.txt

# Install Node/Remotion dependencies
COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

# Copy workspace
COPY . .

# Install bundled Inter fonts and refresh fontconfig cache
RUN mkdir -p /usr/local/share/fonts/inter /data/faceless-home /app/history /app/dashboard /app/tokens \
    && cp -f styles/block-story/example/fonts/*.otf /usr/local/share/fonts/inter/ 2>/dev/null || true \
    && fc-cache -f || true

EXPOSE 8787

HEALTHCHECK --interval=60s --timeout=10s --start-period=20s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT:-8787}/api/health" || exit 1

CMD ["python3", "scripts/scheduler_worker.py"]
