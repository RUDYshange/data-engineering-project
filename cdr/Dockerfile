FROM python:3.10-slim
WORKDIR /app
COPY cdr/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY cdr/ ./
COPY shared/ ./shared/
CMD ["python", "main.py"]
