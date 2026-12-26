#!/bin/sh
set -eu

# Aplica migrações pendentes ao iniciar o contêiner (em produção, execute como job único se usar múltiplas réplicas).
if [ "${EXECUTAR_MIGRATE:-1}" = "1" ]; then
    python manage.py migrate --noinput
fi

exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-8080}" \
    --workers "${GUNICORN_WORKERS:-2}" \
    --threads "${GUNICORN_THREADS:-4}" \
    --timeout 60 \
    --access-logfile - \
    --error-logfile -
