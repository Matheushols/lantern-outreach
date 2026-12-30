FROM node:22-alpine AS field
WORKDIR /build/field
COPY field/package.json field/package-lock.json ./
RUN npm ci --ignore-scripts
COPY field ./
RUN npm run build

FROM python:3.13-slim AS packages
WORKDIR /build
COPY pyproject.toml .
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']))" > requirements.txt \
 && pip install --no-cache-dir --prefix=/packages -r requirements.txt

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN useradd --system --no-create-home lantern
COPY --from=packages /packages /usr/local
COPY manage.py ./
COPY lantern ./lantern
COPY --from=field /build/lantern/outreach/static/field ./lantern/outreach/static/field
COPY --from=field /build/lantern/organization/static/vendor ./lantern/organization/static/vendor
RUN DJANGO_SECRET_KEY=build NOTES_KEY=build SEALING_KEY_FILE=build DATABASE_URL=postgres://build/build python manage.py collectstatic --noinput
USER lantern
EXPOSE 8000
# Temporary files of the workers go to memory, so a slow disk does not block them.
CMD ["gunicorn", "lantern.wsgi", "--bind=0.0.0.0:8000", "--workers=2", "--threads=4", "--worker-tmp-dir=/dev/shm", "--no-control-socket"]
