#!/bin/sh
# Railway pre-deploy command (SPEC §15): migrate, then load seed data (idempotent).
set -eu
alembic upgrade head
python -m app.seed
