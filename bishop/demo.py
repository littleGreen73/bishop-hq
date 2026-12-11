"""Datos de ejemplo para --demo y para las pruebas.

La carpeta demo/ del repositorio guarda bóvedas, correo y calendario ficticios. Sus fechas son
relativas al día en que se materializan:

    {{HOY}}  {{HOY-3}}  {{HOY+10}}   fecha ISO (aaaa-mm-dd)
    {{DMY:HOY+30}}                   dd/mm/aaaa
    {{ICS:HOY+2}}                    aaaammdd, para el calendario

materializar() las convierte en ficheros reales y deja a cada uno la fecha de modificación que
indica demo/manifiesto.json (días hacia atrás desde «hoy», a las 12:00 locales).
"""
import json
import os
import re
import shutil
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path

MARCA = ".bishop-demo"
ORIGEN = Path(__file__).resolve().parent.parent / "demo"
EXTENSIONES = {".md", ".json", ".jsonl", ".ics", ".txt"}
DIAS_POR_DEFECTO = 84          # ficheros sin fecha en el manifiesto: reparto estable en 12 semanas
RE_TOKEN = re.compile(r"\{\{(?:(ICS|DMY):)?HOY(?:([+-])(\d+))?\}\}")


def sustituir(texto, hoy):
    """Cambia los marcadores de fecha de un texto por fechas reales respecto a «hoy»."""
    def uno(m):
        n = int(m.group(3)) if m.group(3) else 0
        d = hoy + timedelta(days=-n if m.group(2) == "-" else n)
        if m.group(1) == "ICS":
            return d.strftime("%Y%m%d")
        if m.group(1) == "DMY":
            return d.strftime("%d/%m/%Y")
        return d.isoformat()
    return RE_TOKEN.sub(uno, texto)


def _dias_atras(ruta, manifiesto):
    dias = manifiesto.get("dias_atras", {})
    if ruta in dias:
        return int(dias[ruta])
    return zlib.crc32(ruta.encode("utf-8")) % DIAS_POR_DEFECTO


def leer_manifiesto(origen=None):
    f = Path(origen or ORIGEN) / "manifiesto.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def materializar(destino, hoy=None, origen=None):
    """Copia demo/ a «destino» con las fechas de «hoy». Devuelve la ruta de destino.

    Si «destino» ya tiene contenido, solo lo vacía cuando lleva la marca de una demostración
    anterior: así no se puede borrar por error una carpeta de verdad.
    """
    destino = Path(destino).resolve()
    origen = Path(origen or ORIGEN).resolve()
    hoy = hoy or date.today()
    if not origen.is_dir():
        raise ValueError("no encuentro la carpeta demo/ ({})".format(origen))
    if destino == origen or origen in destino.parents or destino in origen.parents:
        raise ValueError("el destino no puede contener ni estar dentro de demo/")
    if destino.exists() and any(destino.iterdir()):
        if not (destino / MARCA).exists():
            raise ValueError("{} no es una carpeta de demostración: no la vacío".format(destino))
        for hijo in destino.iterdir():
            if hijo.is_dir():
                shutil.rmtree(str(hijo))
            else:
                hijo.unlink()
    destino.mkdir(parents=True, exist_ok=True)
    (destino / MARCA).write_bytes("Carpeta generada por bishop.demo. Se puede borrar.\n".encode("utf-8"))
    manifiesto = leer_manifiesto(origen)
    for p in sorted(origen.rglob("*")):
        if p.is_dir():
            continue
        ruta = p.relative_to(origen).as_posix()
        if ruta == "manifiesto.json":
            continue
        d = destino / ruta
        d.parent.mkdir(parents=True, exist_ok=True)
        if p.suffix.lower() in EXTENSIONES:
            texto = sustituir(p.read_bytes().decode("utf-8"), hoy).replace("\r\n", "\n")
            d.write_bytes(texto.encode("utf-8"))
        else:
            shutil.copy2(str(p), str(d))
        sello = (datetime(hoy.year, hoy.month, hoy.day, 12, 0) - timedelta(days=_dias_atras(ruta, manifiesto))).timestamp()
        os.utime(str(d), (sello, sello))
    return destino


def contexto(destino, hoy=None, origen=None, aqui=None):
    """Materializa la demostración en «destino» y devuelve un Contexto que lee de ella.

    El correo y el calendario salen de ficheros locales y Ollama y Claude quedan apagados:
    no hace falta ninguna cuenta ni ningún servicio. Con hoy=None el reloj es el real.
    «aqui» es la carpeta del código (páginas, estado.js); por defecto, la del proyecto.
    """
    from .config import Contexto
    d = materializar(destino, hoy or date.today(), origen)
    conf = {
        "bovedas": ["Knowledge-vault", "Hodie-vault", "Software-Factory-vault", "Criba-vault"],
        "conocimiento": "Knowledge-vault",
        "ollama": {"activo": False},
        "claude": {"activo": False},
        "gmail": {"activo": True, "archivo": str(d / "fuentes" / "gmail.json")},
        "calendario": {"activo": True, "ics": (d / "fuentes" / "calendario.ics").as_uri(), "dias": 45},
        "telegram": {"activo": False},
        "mappy": {"activo": True, "carpeta": str(d / "fuentes" / "mappy"), "notas_apple": False},     # nunca las Notas de verdad
        "chats": {"activo": True, "claude": str(d / "fuentes" / "claude"), "minutos": 15},     # nunca ~/.claude de verdad
    }
    return Contexto(d / "bovedas", d / "datos", conf=conf, aqui=aqui, hoy=hoy, demo=True)
