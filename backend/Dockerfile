FROM python:3.14.6-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    INSIGHTFACE_ROOT=/app/models/insightface \
    SOURCEAFIS_LIB=/opt/sourceafis \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# P2 : Java pour SourceAFIS (comparateur d'empreinte).
RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-21-jre-headless \
    && rm -rf /var/lib/apt/lists/*

COPY scripts/installer_sourceafis.py ./scripts/installer_sourceafis.py
RUN python scripts/installer_sourceafis.py --dossier /opt/sourceafis

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && python -m pip install --no-cache-dir --no-deps "insightface==2.1" \
    && groupadd --system app \
    && useradd --system --gid app --no-create-home app

COPY app/ ./app/
COPY models/ ./models/
COPY pytest.ini ./pytest.ini
COPY tests/ ./tests/
COPY scripts/ ./scripts/
COPY evaluation/ ./evaluation/

RUN mkdir -p /app/storage /app/anchors /app/models/insightface \
    && chown -R app:app /app/storage /app/anchors /app/models

USER app:app

# Vérifie que l'utilisateur applicatif peut charger SourceAFIS (JAR lisibles).
RUN python -c "from app.biometrie import empreinte; raise SystemExit(0 if empreinte.disponible() else 1)"

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
