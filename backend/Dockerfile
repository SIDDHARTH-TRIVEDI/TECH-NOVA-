FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini .
COPY migrations migrations
COPY app app
RUN useradd --uid 10001 --create-home sentinel && mkdir /data && chown sentinel /data
USER sentinel
VOLUME /data
EXPOSE 8000
# One worker: rate limits and blockchain signing are coordinated in memory. The web container is the only client.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
