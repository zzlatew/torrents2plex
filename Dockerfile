FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY media_copier.py /app/media_copier.py

USER 1000:1000
CMD ["python", "/app/media_copier.py"]
