FROM python:3.10-slim

WORKDIR /app

COPY api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY api/ ./api/
COPY shared/ ./shared/

EXPOSE 18089

# Start FastAPI using the api package.
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "18089"]