FROM python:3.10-slim
WORKDIR /app
COPY forex/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY forex/ ./
COPY shared/ ./shared/
CMD ["python", "main.py"]
