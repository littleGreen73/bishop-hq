"""Fuentes externas de solo lectura: correo (IMAP o archivo de demostración) y calendario iCal."""
import email
import email.header
import email.utils
import imaplib
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import ENV_GMAIL


def dec_cab(v):
    out = ""
    for t, enc in email.header.decode_header(v or ""):
        if isinstance(t, bytes):
            try:
                out += t.decode(enc or "utf-8", "replace")
            except LookupError:
                out += t.decode("utf-8", "replace")
        else:
            out += t
    return out.strip()


def _clave(ctx):
    clave = os.environ.get(ENV_GMAIL, "")
    f = ctx.aqui / ".gmail_clave"
    if not clave and f.exists():
        clave = f.read_text(encoding="utf-8").strip().replace(" ", "")
    return clave


def _gmail_archivo(ctx, archivo):
    ruta = Path(archivo)
    if not ruta.is_absolute():
        ruta = ctx.aqui / ruta
    try:
        d = json.loads(ruta.read_text(encoding="utf-8-sig"))
        correos = [c for c in d.get("correos", []) if isinstance(c, dict)]
        return {"ok": True, "no_leidos": int(d.get("no_leidos", len(correos))), "correos": correos}
    except (OSError, ValueError, AttributeError, TypeError) as e:
        return {"ok": False, "motivo": str(e)[:120], "correos": []}


def gmail(ctx):
    """Correos sin leer (solo cabeceras). Con gmail.archivo lee un JSON local en lugar de IMAP."""
    g = ctx.conf["gmail"]
    if g.get("activo") and g.get("archivo"):
        return _gmail_archivo(ctx, g["archivo"])
    clave = _clave(ctx)
    if not (g.get("activo") and g.get("usuario") and clave):
        return {"ok": False, "motivo": "sin configurar", "correos": []}
    M = None
    try:
        M = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=15)
        M.login(g["usuario"], clave)
        M.select(g.get("carpeta", "INBOX"), readonly=True)
        _, datos = M.search(None, "UNSEEN")
        ids = datos[0].split()[-max(1, int(g.get("max", 15))):]
        correos = []
        for i in reversed(ids):
            _, m = M.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            h = email.message_from_bytes(m[0][1])
            nombre, dire = email.utils.parseaddr(dec_cab(h.get("From")))
            try:
                f = email.utils.parsedate_to_datetime(h.get("Date")).astimezone()
            except Exception:
                f = datetime.now()
            correos.append({"de": nombre or dire, "asunto": dec_cab(h.get("Subject")) or "(sin asunto)",
                            "fecha": f.date().isoformat(), "hora": f.strftime("%H:%M")})
        return {"ok": True, "no_leidos": len(datos[0].split()), "correos": correos}
    except Exception as e:
        return {"ok": False, "motivo": str(e)[:120], "correos": []}
    finally:
        if M is not None:
            try:
                M.logout()
            except Exception:
                pass


def eventos_ics(txt, hoy, dias=45):
    """Eventos de un calendario iCal entre 7 días antes y «dias» después de «hoy»."""
    txt = re.sub(r"\r?\n[ \t]", "", txt)
    desde, hasta = hoy - timedelta(days=7), hoy + timedelta(days=dias)
    evs = []
    for bloque in txt.split("BEGIN:VEVENT")[1:]:
        ds = re.search(r"^DTSTART[^:\n]*:(\d{8})(T(\d{2})(\d{2}))?", bloque, re.M)
        su = re.search(r"^SUMMARY[^:\n]*:(.*)$", bloque, re.M)
        if not ds:
            continue
        try:
            d = datetime.strptime(ds.group(1), "%Y%m%d").date()
        except ValueError:
            continue
        if not desde <= d <= hasta:
            continue
        hora = ds.group(3) + ":" + ds.group(4) if ds.group(2) else "todo el día"
        if ds.group(2) and bloque[ds.end(4):ds.end(4) + 3].startswith("00Z"):
            utc = datetime.strptime(ds.group(1) + ds.group(3) + ds.group(4), "%Y%m%d%H%M")
            local = utc.replace(tzinfo=timezone.utc).astimezone()
            d, hora = local.date(), local.strftime("%H:%M")
        titulo = (su.group(1) if su else "(sin título)").replace("\\,", ",").replace("\\;", ";").strip()
        evs.append({"fecha": d.isoformat(), "hora": hora, "t": titulo})
    return evs


def _leer_ics(origen):
    if "://" in origen:
        with urllib.request.urlopen(origen, timeout=20) as r:
            return r.read().decode("utf-8", "replace")
    return Path(origen).expanduser().read_bytes().decode("utf-8", "replace")


def calendario(ctx):
    k = ctx.conf["calendario"]
    if not (k.get("activo") and k.get("ics")):
        return {"ok": False, "motivo": "sin configurar", "eventos": []}
    try:
        return {"ok": True, "eventos": eventos_ics(_leer_ics(k["ics"]), ctx.hoy(), int(k.get("dias", 45)))}
    except Exception as e:
        return {"ok": False, "motivo": str(e)[:120], "eventos": []}
