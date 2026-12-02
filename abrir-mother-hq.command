#!/bin/bash
# Reinicia Madre CG en http://127.0.0.1:8770 (Mac): cierra el que esté en marcha y arranca uno nuevo.
cd "$(dirname "$0")"
lsof -ti tcp:8770 -sTCP:LISTEN | xargs -r kill 2>/dev/null; sleep 1
python3 -m mother_hq --reiniciar
