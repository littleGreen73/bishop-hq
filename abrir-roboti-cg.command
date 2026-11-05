#!/bin/bash
# Reinicia Roboti CG en http://127.0.0.1:8770 (Mac): cierra el que esté en marcha y arranca uno nuevo.
cd "$(dirname "$0")"
lsof -ti tcp:8770 -sTCP:LISTEN | xargs -r kill 2>/dev/null; sleep 1
python3 roboti_cg.py --servir --reiniciar
