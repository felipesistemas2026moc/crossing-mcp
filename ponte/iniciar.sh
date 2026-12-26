#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
app="$PWD"
if [ ! -x .venv/bin/python ] && [ -x ../.venv/bin/python ] && [ "$(basename "$PWD")" = app ]; then cd ..; fi
export TRAVESSIA_DIRETOR="$PWD/diretor"
export TRAVESSIA_MCP_HOME="$PWD/Filmes"
export TRAVESSIA_HOME="$PWD/Studio"
export TRAVESSIA_MODELS="$app/modelos"
if [ -z "${CROSSING_BLENDER:-}" ] && [ -x "$PWD/ferramentas/blender/cli/blender" ]; then
    export CROSSING_BLENDER="$PWD/ferramentas/blender/cli/blender"
fi
threads=$(( $(nproc) * 2 / 5 ))
if [ "$threads" -lt 1 ]; then threads=1; fi
if [ "$threads" -gt 12 ]; then threads=12; fi
export TRAVESSIA_ENCODE_THREADS="${TRAVESSIA_ENCODE_THREADS:-$threads}"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
case "${1:-mcp}" in
  mcp) exec nice -n 10 .venv/bin/python -I -B "$app/ponte/servidor.py" ;;
  api) exec nice -n 10 .venv/bin/python -I -B "$app/ponte/api_local.py" ;;
  api-terminal) exec nice -n 10 .venv/bin/python -I -B "$app/ponte/api_local.py" --terminal ;;
  colaborador) exec nice -n 10 .venv/bin/python -I -B "$app/ponte/distribuir.py" --servidor ;;
  editor) export TRAVESSIA_PORT=17639
          exec nice -n 10 .venv/bin/python -E -s -B "$app/desktop/studio.py" --launcher ;;
  *) exit 2 ;;
esac
