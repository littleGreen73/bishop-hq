import imaplib
import json
import os
import re
import unittest
from datetime import date, datetime, timezone
from unittest import mock

from mother_hq import fuentes
from mother_hq.config import ENV_GMAIL

from .ayuda import contexto_vacio, escribir

HOY = date(2026, 11, 4)

ICS = "\r\n".join([
    "BEGIN:VCALENDAR",
    "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20261104", "SUMMARY:Entrega\\, con coma\\; y punto y coma", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART;TZID=Europe/Madrid:20261105T093000", "SUMMARY:Reunión de seguimiento con", "  el equipo", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART:20261106T093000Z", "SUMMARY:Llamada UTC", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20261027", "SUMMARY:Demasiado antiguo", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20261028", "SUMMARY:Límite inferior", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20261219", "SUMMARY:Límite superior", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20261220", "SUMMARY:Demasiado lejos", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20261110", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20261340", "SUMMARY:Fecha imposible", "END:VEVENT",
    "BEGIN:VEVENT", "SUMMARY:Sin fecha", "END:VEVENT",
    "END:VCALENDAR", ""])

CABECERAS = {
    b"1": b"From: =?utf-8?q?Mar=C3=ADa?= <maria@example.com>\r\nSubject: =?utf-8?q?Reuni=C3=B3n?=\r\n"
          b"Date: Wed, 04 Nov 2026 12:30:00 +0000\r\n\r\n",
    b"2": b"From: remitente@example.com\r\nDate: no es una fecha\r\n\r\n",
}
PEEK = "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])"


class IMAPFalso:
    """Sustituto de imaplib.IMAP4_SSL: anota las llamadas y contesta con CABECERAS."""
    instancias = []
    fallo_en = None

    def __init__(self, host, puerto, timeout=None):
        if IMAPFalso.fallo_en == "conectar":
            raise OSError("sin red")
        self.llamadas = [("conectar", host, puerto)]
        IMAPFalso.instancias.append(self)

    def login(self, usuario, clave):
        self.llamadas.append(("login", usuario, clave))
        if IMAPFalso.fallo_en == "login":
            raise imaplib.IMAP4.error("acceso denegado")
        return "OK", []

    def select(self, carpeta, readonly=False):
        self.llamadas.append(("select", carpeta, readonly))
        return "OK", [b"2"]

    def search(self, juego, criterio):
        self.llamadas.append(("search", criterio))
        return "OK", [b"1 2"]

    def fetch(self, i, partes):
        self.llamadas.append(("fetch", i, partes))
        return "OK", [(b"x (BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {1}", CABECERAS[i]), b")"]

    def logout(self):
        self.llamadas.append(("logout",))


class TestCabeceras(unittest.TestCase):
    def test_decodifica_cabeceras_codificadas(self):
        self.assertEqual(fuentes.dec_cab("=?utf-8?q?Reuni=C3=B3n?="), "Reunión")
        self.assertEqual(fuentes.dec_cab("=?iso-8859-1?q?Caf=E9?= abierto"), "Café abierto")
        self.assertEqual(fuentes.dec_cab("=?x-no-existe?q?abc?="), "abc")
        self.assertEqual(fuentes.dec_cab(None), "")


class TestEventosIcs(unittest.TestCase):
    def test_ventana_de_fechas_y_formatos(self):
        utc = datetime(2026, 11, 6, 9, 30, tzinfo=timezone.utc).astimezone()
        esperado = [("2026-11-04", "todo el día", "Entrega, con coma; y punto y coma"),
                    ("2026-11-05", "09:30", "Reunión de seguimiento con el equipo"),
                    (utc.date().isoformat(), utc.strftime("%H:%M"), "Llamada UTC"),
                    ("2026-10-28", "todo el día", "Límite inferior"),
                    ("2026-12-19", "todo el día", "Límite superior"),
                    ("2026-11-10", "todo el día", "(sin título)")]
        self.assertEqual([(e["fecha"], e["hora"], e["t"]) for e in fuentes.eventos_ics(ICS, HOY)], esperado)

    def test_dias_acota_el_futuro(self):
        fechas = [e["fecha"] for e in fuentes.eventos_ics(ICS, HOY, dias=5)]
        self.assertIn("2026-11-05", fechas)
        self.assertNotIn("2026-11-10", fechas)
        self.assertNotIn("2026-12-19", fechas)

    def test_calendario_vacio_o_sin_eventos(self):
        self.assertEqual(fuentes.eventos_ics("", HOY), [])
        self.assertEqual(fuentes.eventos_ics("BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", HOY), [])


class TestCalendario(unittest.TestCase):
    def _ctx(self, **cal):
        ctx = contexto_vacio(self, calendario=cal)
        return ctx, escribir(ctx.aqui, "agenda.ics", ICS, fin="\r\n")

    def test_sin_configurar(self):
        ctx = contexto_vacio(self)
        self.assertEqual(fuentes.calendario(ctx), {"ok": False, "motivo": "sin configurar", "eventos": []})
        ctx = contexto_vacio(self, calendario={"activo": False, "ics": "x.ics"})
        self.assertFalse(fuentes.calendario(ctx)["ok"])

    def test_lee_una_ruta_y_una_url_file(self):
        ctx, ics = self._ctx(activo=True, ics="")
        for origen in (str(ics), ics.as_uri()):
            with self.subTest(origen=origen):
                ctx.conf["calendario"]["ics"] = origen
                c = fuentes.calendario(ctx)
                self.assertTrue(c["ok"])
                self.assertEqual(len(c["eventos"]), 6)

    def test_respeta_dias(self):
        ctx, ics = self._ctx(activo=True, ics="", dias=5)
        ctx.conf["calendario"]["ics"] = str(ics)
        self.assertNotIn("2026-12-19", [e["fecha"] for e in fuentes.calendario(ctx)["eventos"]])

    def test_fichero_que_no_existe(self):
        ctx, ics = self._ctx(activo=True, ics="")
        ctx.conf["calendario"]["ics"] = str(ics.with_name("no-existe.ics"))
        c = fuentes.calendario(ctx)
        self.assertFalse(c["ok"])
        self.assertTrue(c["motivo"])
        self.assertEqual(c["eventos"], [])


class TestGmailArchivo(unittest.TestCase):
    def test_lee_un_json_local_relativo_a_la_carpeta_del_codigo(self):
        ctx = contexto_vacio(self, gmail={"activo": True, "archivo": "correos.json"})
        escribir(ctx.aqui, "correos.json", json.dumps({"no_leidos": 7, "correos": [{"de": "alguien", "asunto": "Hola"}, "basura", 5]}))
        g = fuentes.gmail(ctx)
        self.assertEqual((g["ok"], g["no_leidos"], g["correos"]), (True, 7, [{"de": "alguien", "asunto": "Hola"}]))

    def test_sin_no_leidos_cuenta_los_correos(self):
        ctx = contexto_vacio(self, gmail={"activo": True, "archivo": "correos.json"})
        escribir(ctx.aqui, "correos.json", json.dumps({"correos": [{"de": "a"}, {"de": "b"}]}))
        self.assertEqual(fuentes.gmail(ctx)["no_leidos"], 2)

    def test_ruta_absoluta(self):
        ctx = contexto_vacio(self)
        ruta = escribir(ctx.raiz.parent, "fuera/correos.json", json.dumps({"correos": []}))
        ctx.conf["gmail"].update(activo=True, archivo=str(ruta))
        self.assertTrue(fuentes.gmail(ctx)["ok"])

    def test_archivos_rotos(self):
        ctx = contexto_vacio(self, gmail={"activo": True, "archivo": "correos.json"})
        for contenido in ("{roto", "[1, 2]", json.dumps({"correos": 5}), ""):
            with self.subTest(contenido=contenido):
                escribir(ctx.aqui, "correos.json", contenido)
                g = fuentes.gmail(ctx)
                self.assertFalse(g["ok"])
                self.assertEqual(g["correos"], [])
        (ctx.aqui / "correos.json").unlink()
        self.assertFalse(fuentes.gmail(ctx)["ok"])


class TestGmailImap(unittest.TestCase):
    def setUp(self):
        IMAPFalso.instancias, IMAPFalso.fallo_en = [], None
        self.addCleanup(setattr, IMAPFalso, "fallo_en", None)
        entorno = mock.patch.dict(os.environ, {})
        entorno.start()
        self.addCleanup(entorno.stop)
        os.environ.pop(ENV_GMAIL, None)
        parche = mock.patch.object(fuentes.imaplib, "IMAP4_SSL", IMAPFalso)
        parche.start()
        self.addCleanup(parche.stop)

    def _ctx(self, **gmail):
        return contexto_vacio(self, gmail=dict({"activo": True, "usuario": "alguien"}, **gmail))

    def test_sin_clave_no_se_conecta(self):
        g = fuentes.gmail(self._ctx())
        self.assertEqual(g, {"ok": False, "motivo": "sin configurar", "correos": []})
        self.assertEqual(IMAPFalso.instancias, [])

    def test_sin_usuario_o_desactivado(self):
        os.environ[ENV_GMAIL] = "clave"
        self.assertFalse(fuentes.gmail(self._ctx(usuario=""))["ok"])
        self.assertFalse(fuentes.gmail(self._ctx(activo=False))["ok"])
        self.assertEqual(IMAPFalso.instancias, [])

    def test_lee_solo_cabeceras_en_modo_lectura(self):
        os.environ[ENV_GMAIL] = "clave-de-prueba"
        g = fuentes.gmail(self._ctx(max=5))
        self.assertEqual(IMAPFalso.instancias[0].llamadas, [
            ("conectar", "imap.gmail.com", 993), ("login", "alguien", "clave-de-prueba"), ("select", "INBOX", True),
            ("search", "UNSEEN"), ("fetch", b"2", PEEK), ("fetch", b"1", PEEK), ("logout",)])
        self.assertEqual((g["ok"], g["no_leidos"]), (True, 2))
        remitente, maria = g["correos"]
        self.assertEqual((remitente["de"], remitente["asunto"]), ("remitente@example.com", "(sin asunto)"))
        self.assertRegex(remitente["fecha"], r"^\d{4}-\d{2}-\d{2}$")
        local = datetime(2026, 11, 4, 12, 30, tzinfo=timezone.utc).astimezone()
        self.assertEqual(maria, {"de": "María", "asunto": "Reunión", "fecha": local.date().isoformat(), "hora": local.strftime("%H:%M")})
        self.assertFalse(any("cuerpo" in c for c in g["correos"]))

    def test_max_limita_los_correos(self):
        os.environ[ENV_GMAIL] = "clave"
        g = fuentes.gmail(self._ctx(max=1))
        self.assertEqual(len(g["correos"]), 1)
        self.assertEqual(g["no_leidos"], 2)

    def test_la_clave_puede_estar_en_un_fichero_con_espacios(self):
        ctx = self._ctx()
        escribir(ctx.aqui, ".gmail_clave", "abcd efgh ijkl\n")
        fuentes.gmail(ctx)
        self.assertIn(("login", "alguien", "abcdefghijkl"), IMAPFalso.instancias[0].llamadas)

    def test_fallo_de_acceso_cierra_la_sesion_y_no_filtra_la_clave(self):
        os.environ[ENV_GMAIL] = "clave-secreta"
        IMAPFalso.fallo_en = "login"
        g = fuentes.gmail(self._ctx())
        self.assertEqual((g["ok"], g["correos"]), (False, []))
        self.assertNotIn("clave-secreta", json.dumps(g))
        self.assertEqual(IMAPFalso.instancias[0].llamadas[-1], ("logout",))

    def test_sin_red(self):
        os.environ[ENV_GMAIL] = "clave"
        IMAPFalso.fallo_en = "conectar"
        g = fuentes.gmail(self._ctx())
        self.assertEqual((g["ok"], g["motivo"]), (False, "sin red"))


if __name__ == "__main__":
    unittest.main()
