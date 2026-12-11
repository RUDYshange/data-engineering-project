FROM python:3.10-slim

WORKDIR /app

COPY persistence/requirements.txt ./requirements.txt

RUN pip install --no-cache-dir -r requirements.txt

COPY persistence/ ./persistence/
COPY shared/ ./shared/

ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "persistence.cdr_consumer"]