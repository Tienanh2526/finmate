# ---- Stage 1: Build ----
FROM python:3.11-slim AS builder

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# ---- Stage 2: Production ----
FROM python:3.11-slim

WORKDIR /app

# Security: run as non-root user
RUN useradd -m appuser

# Copy installed packages from builder into appuser's home — /root isn't readable by
# a non-root user, so leaving these under /root would 403 the container at startup.
COPY --from=builder --chown=appuser:appuser /root/.local /home/appuser/.local
ENV PATH=/home/appuser/.local/bin:$PATH

# Copy application code
COPY . .

# Create data directory with correct ownership
RUN mkdir -p /app/data && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

# PaaS hosts (Railway/Render/etc.) assign the listen port dynamically via $PORT at
# runtime — falls back to 8000 for docker-compose, which never sets it.
ENV PORT=8000

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '8000'); urllib.request.urlopen('http://localhost:' + port + '/health')" || exit 1

# Runs migrations before serving — alembic upgrade head is a no-op when already
# current, so this is safe on every start, not just the first. Also the only
# practical place to run migrations on managed-Postgres PaaS hosts (Railway, Render etc.),
# whose DB is reachable only from inside their private network, not from a
# developer's machine. SEED_DEMO_DATA=true also seeds the demo accounts (a no-op once
# they exist), since free PaaS tiers (Render) give no shell to run scripts/seed_db.py.
CMD ["sh", "-c", "alembic upgrade head && if [ \"$SEED_DEMO_DATA\" = true ]; then python scripts/seed_db.py; fi && uvicorn src.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
