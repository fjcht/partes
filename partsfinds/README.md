### PartsFinds Crawler - README

Resumen
-------
Este repositorio contiene dos scripts principales para extraer compatibilidades y variantes de números de parte desde partsfinds.com:

- partsfinds_client.py: biblioteca con login, normalización, parsing y cache.
- partsfinds_crawl.py: runner/CLI que ejecuta el crawl, mantiene checkpoints y escribe CSVs por fabricante.

Estado
------
- Implementación para pruebas en CHERY (seed por defecto).
- Usa requests + ThreadPoolExecutor (concurrency configurable).
- No realiza OCR; marca `needs_ocr` cuando la tabla parece ser una imagen.
- No extrae precios (CassChoice queda fuera).

Requisitos
----------
- Python 3.12
- pip install requests beautifulsoup4 lxml

Instalación (entorno virtual recomendado)
-----------------------------------------
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install --upgrade pip
pip install requests beautifulsoup4 lxml

Archivos generados
------------------
- partsfinds_client.py
- partsfinds_crawl.py
- partsfinds_cache.json (creado/actualizado por el cliente)
- partsfinds_progress.json (checkpointing)
- proxies.txt.example

Uso básico (prueba CHERY - run de ejemplo)
------------------------------------------
1) Ejecución simple (te pedirá usuario y contraseña de forma segura):
python partsfinds_crawl.py --start-brand chery --output-dir ./partsfinds_output --concurrency 4 --delay 0.25 --retries 3 --limit 20

2) Usando archivo de proxies (proxies.txt con un proxy por línea):
python partsfinds_crawl.py --start-brand chery --proxies-file proxies.txt --output-dir ./partsfinds_output

3) Reanudar desde checkpoint:
python partsfinds_crawl.py --resume --output-dir ./partsfinds_output

Parámetros CLI relevantes
-------------------------
--login-user USERNAME
--login-pass (no recomendado pasarlo en CLI; si no se pasa, se pide con getpass)
--output-dir ./partsfinds_output
--concurrency 4
--delay 0.25
--retries 3
--proxies-file proxies.txt
--start-brand chery
--resume
--full-run
--limit N

Formato de salida CSV (columnas)
-------------------------------
- part_number_input
- normalized_part_number
- partsfinds_title
- partsfinds_url
- replace_part_numbers (JSON list)
- manufacturer
- model
- year_from
- year_to
- fitment_confidence
- fetched_at
- raw_compatibility_text
- part_type
- notes

Cache & Checkpointing
---------------------
- Cache: partsfinds_cache.json, estructura por normalized_part_number.
- Checkpoint: partsfinds_progress.json, guarda pending/processing/done para reanudar.

Proxy format (proxies.txt)
--------------------------
- Una línea por proxy. Soporta:
  - host:port
  - user:pass@host:port

Ejemplo:
http://1.2.3.4:3128
user:pass@1.2.3.4:3128

Observaciones legales y uso responsable
--------------------------------------
- Asegúrate de tener permiso para extraer datos de partsfinds.com. Revisa su robots.txt y Términos de Servicio.
- Respeta los límites del servidor: usa delays, proxies, y no realices crawls masivos sin control.

Notas de debugging
------------------
- Los logs se muestran en consola.
- Si detectas muchos items con notes=["blocked"], considera rotar proxies, incrementar delay o reducir concurrencia.