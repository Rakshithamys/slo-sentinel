# syntax=docker/dockerfile:1
FROM python:3.12-slim AS test
WORKDIR /src
COPY app ./app
COPY scripts ./scripts
COPY tests ./tests
# The image build fails if any test fails.
RUN python -m unittest discover -s tests -t . -q

FROM python:3.12-slim
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION} \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080
WORKDIR /srv
RUN groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app --no-create-home app
COPY --from=test /src/app ./app
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('PORT', '8080'), timeout=2)"]
STOPSIGNAL SIGTERM
CMD ["python", "-m", "app.server"]
