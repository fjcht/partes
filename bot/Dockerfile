# Imagen del bot de partes para correr en la nube sin depender del equipo.
# Incluye Chromium de Playwright y tesseract para los ojos (OCR).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# tesseract: los ojos en Linux. El resto son librerías de Chromium.
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        ca-certificates \
        fonts-liberation \
        libasound2 \
        libatk-bridge2.0-0 \
        libatk1.0-0 \
        libatspi2.0-0 \
        libcairo2 \
        libcups2 \
        libdbus-1-3 \
        libdrm2 \
        libgbm1 \
        libglib2.0-0 \
        libnspr4 \
        libnss3 \
        libpango-1.0-0 \
        libx11-6 \
        libxcb1 \
        libxcomposite1 \
        libxdamage1 \
        libxext6 \
        libxfixes3 \
        libxkbcommon0 \
        libxrandr2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && playwright install --with-deps chromium

COPY . .

# El bot no necesita ventana: corre headless y corrobora contra las tiendas.
ENV BOT_HEADLESS=1

# Por defecto, la etapa completa 2003-2016 de todos los motores.
CMD ["python", "auto.py", "--marca", "CHERY", "--todo", "--todos-motores", \
     "--desde", "2003", "--hasta", "2016", \
     "--excel", "/app/Resultados/AUTO_CHERY_TODOS_2003-2016.xlsx"]
