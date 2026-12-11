FROM python:3.10-slim
WORKDIR /app
COPY crm/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY crm/ ./
COPY shared/ ./shared/
CMD ["python", "main.py"]
