FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY warehouse_loader.py ./

CMD ["python", "warehouse_loader.py"]
