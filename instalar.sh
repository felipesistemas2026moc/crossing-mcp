#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
if command -v python3.12 >/dev/null; then python=python3.12; else python=python3; fi
exec "$python" -I -B instalacao/instalar.py "$@"
