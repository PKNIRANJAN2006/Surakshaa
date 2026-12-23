FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Run as a normal user, not root.
RUN useradd --create-home app && mkdir -p /data && chown app /data
USER app

EXPOSE 8080
# One worker only: the rate limiter lives in memory.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
