#!/bin/sh
# Railway pre-deploy command: migrate, then load seed data (idempotent).
set -eu
alembic upgrade head
python -m app.seed
