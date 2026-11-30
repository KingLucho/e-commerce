#!/bin/sh
set -eu

export POSTGRES_DB="$TEST_DB_NAME"
export POSTGRES_USER="$TEST_DB_USER"
export POSTGRES_PASSWORD="$TEST_DB_PASSWORD"

exec /usr/local/bin/docker-entrypoint.sh "$@"
