FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app
COPY requirements.lock ./
COPY docker/enable_uploader_sandbox.py /tmp/enable_uploader_sandbox.py
COPY docker/enable_reddit_sandbox.py /tmp/enable_reddit_sandbox.py
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core git tzdata ca-certificates libatomic1 xvfb xauth \
    && pip install -r requirements.lock \
    && pip check \
    && python /tmp/enable_uploader_sandbox.py \
    && python /tmp/enable_reddit_sandbox.py \
    && python -m playwright install --with-deps chromium \
    && apt-get purge -y git \
    && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/* /tmp/enable_uploader_sandbox.py /tmp/enable_reddit_sandbox.py

RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid 1000 --create-home app \
    && mkdir /data /session \
    && chown app:app /data /session \
    && chmod 700 /data /session
COPY *.py series_memory.json ./
COPY docker-entrypoint.sh /usr/local/bin/daha17-entrypoint
RUN chmod 644 /app/*.py /app/requirements.lock /app/series_memory.json \
    && chmod 755 /usr/local/bin/daha17-entrypoint
USER 1000:1000
ENTRYPOINT ["daha17-entrypoint"]
CMD ["python", "main.py", "--directory", "/data"]
