FROM python:3.12-slim

WORKDIR /opt/app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

COPY pyproject.toml README.md ./
COPY freellama ./freellama

RUN pip install --no-cache-dir .

EXPOSE 11434

CMD ["freellama", "serve"]
