FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY task1 ./task1
COPY task2 ./task2

EXPOSE 5000
CMD ["python", "-m", "task2.api.app"]
