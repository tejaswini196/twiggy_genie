FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt ./backend/requirements.txt
COPY genie-agent/requirements.txt ./genie-agent/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt -r genie-agent/requirements.txt

COPY backend ./backend
COPY genie-agent ./genie-agent
COPY datasets ./datasets

WORKDIR /app/backend
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && python scripts/seed_dataset.py && uvicorn app.main:app --host 0.0.0.0 --port 8000"]

