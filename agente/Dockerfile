FROM python:3.13-slim

WORKDIR /app
RUN pip install --no-cache-dir "psycopg[binary]==3.3.6"
COPY resumen_diario.py ./

ENTRYPOINT ["python", "/app/resumen_diario.py"]
