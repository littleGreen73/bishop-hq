"""Imágenes para los modelos con visión: comprobar, convertir HEIC (solo macOS, con `sips`) y pasar a base64 para Ollama."""
import base64 as b64
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

EXT = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif")
MAX_BYTES = 15 * 1024 * 1024
CARPETA = "vision"          # dentro de datos/: las conversiones de HEIC a JPEG


def preparar(ctx, ruta):
    """Ruta absoluta de una imagen que un modelo pueda leer. Un HEIC del iPhone se convierte a JPEG en macOS."""
    p = Path(ruta).expanduser()
    if not p.is_file():
        raise ValueError("No encuentro la imagen %s." % p.name)
    ext = p.suffix.lower()
    if ext not in EXT:
        raise ValueError("Formato de imagen no admitido (%s): usa JPG, PNG o WEBP." % (ext or "sin extensión"))
    if p.stat().st_size > MAX_BYTES:
        raise ValueError("La imagen pesa más de 15 MB.")
    if ext not in (".heic", ".heif"):
        return p.resolve()
    if sys.platform != "darwin" or not shutil.which("sips"):
        raise ValueError("Las fotos HEIC solo se pueden convertir en el Mac; en este equipo, guárdala como JPG.")
    destino = ctx.datos / CARPETA / (hashlib.sha1(str(p.resolve()).encode("utf-8")).hexdigest()[:16] + ".jpg")
    if not destino.exists() or destino.stat().st_mtime < p.stat().st_mtime:
        destino.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["sips", "-s", "format", "jpeg", str(p), "--out", str(destino)], capture_output=True, text=True,
                           timeout=60, stdin=subprocess.DEVNULL)
        if r.returncode != 0 or not destino.exists():
            raise ValueError("No pude convertir la foto HEIC: %s" % ((r.stderr or "").strip()[:200] or "sips falló"))
    return destino


def base64(p):
    return b64.b64encode(Path(p).read_bytes()).decode("ascii")
