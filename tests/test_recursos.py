"""Recursos: enlaces capturados por Telegram o el panel, con estado por-ver / visto / útil, aviso de viejos y propuesta de Ollama."""
import json
import unittest
from datetime import datetime
from unittest import mock

from bishop import ia, panel, recursos, telegram
from bishop.md import frontmatter, leer

from .ayuda import Reloj, ServidorPrueba, contexto_vacio
from .test_telegram import CHAT, TOKEN, TelegramFalso


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None, telegram={"activo": True, "chat_ids": [CHAT]})
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))

    def ver(self):
        return panel.modelo(self.ctx, True)["recursos"]


class TestRecursos(Base):
    def test_url_de(self):
        self.assertEqual(recursos.url_de("https://ejemplo.com/a-b?x=1"), ("https://ejemplo.com/a-b?x=1", ""))
        self.assertEqual(recursos.url_de("mira esto https://ejemplo.com/post."), ("https://ejemplo.com/post", "mira esto"))
        self.assertEqual(recursos.url_de("https://x.com/y para el curso de IA"), ("https://x.com/y", "para el curso de IA"))
        for nada in ("hola", "", "ftp://x.com", "texto " * 60 + "https://x.com"):
            self.assertIsNone(recursos.url_de(nada), nada[:30])

    def test_capturar_marcar_y_viejos(self):
        r = recursos.capturar(self.ctx, "https://www.ejemplo.com/blog/agentes-con-memoria", "Para el curso: dice \"cosas\"")
        self.assertTrue(r["nuevo"])
        self.assertEqual(r["titulo"], "ejemplo.com · agentes con memoria")
        self.assertTrue(r["id"].startswith("Kb-vault/raw/enlaces/2026-12-11-ejemplo-com-blog-agentes"))
        self.assertFalse(recursos.capturar(self.ctx, "https://www.ejemplo.com/blog/agentes-con-memoria")["nuevo"])
        v = self.ver()
        self.assertEqual((len(v["lista"]), v["cuenta"]["por-ver"], v["viejos"]), (1, 1, 0))
        x = v["lista"][0]
        self.assertEqual((x["url"], x["nota"], x["estado"]), ("https://www.ejemplo.com/blog/agentes-con-memoria", 'Para el curso: dice "cosas"', "por-ver"))
        self.reloj.avanzar(days=15)
        self.assertEqual(self.ver()["viejos"], 1)
        recursos.marcar(self.ctx, r["id"], "util")
        x = self.ver()["lista"][0]
        self.assertEqual((x["estado"], x["visto"], x["viejo"]), ("util", "2026-12-26", False))
        props = frontmatter(leer(self.ctx.raiz / r["id"]))[0]
        self.assertEqual(props["estado"], "util")
        with self.assertRaises(ValueError):
            recursos.marcar(self.ctx, r["id"], "leido")
        with self.assertRaises(ValueError):
            recursos.marcar(self.ctx, "Kb-vault/raw/otra.md", "visto")
        with self.assertRaises(ValueError):
            recursos.capturar(self.ctx, "no es un enlace")

    def test_proponer_con_ollama(self):
        recursos.capturar(self.ctx, "https://ejemplo.com/ollama-local")
        respuesta = json.dumps({"categoria": "IA", "resumen": "Cómo usar Ollama en local: modelos y trucos"})
        with mock.patch.object(ia, "preguntar_ollama", return_value=respuesta):
            self.assertEqual(recursos.proponer(self.ctx), 1)
        x = self.ver()["lista"][0]
        self.assertEqual((x["categoria"], x["resumen"]), ("IA", "Cómo usar Ollama en local: modelos y trucos"))
        self.assertEqual(self.ver()["sin_propuesta"], 0)
        recursos.capturar(self.ctx, "https://ejemplo.com/otro")
        with mock.patch.object(ia, "preguntar_ollama", side_effect=ia.MotorApagado("apagado")):
            with self.assertRaises(ia.MotorApagado):
                recursos.proponer(self.ctx)

    def test_por_el_servidor(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/recurso/nuevo", {"url": "https://ejemplo.com/a", "nota": "leer"})
        self.assertEqual(r.codigo, 200)
        rid = r.json()["recurso"]["id"]
        self.assertEqual(r.json()["panel"]["recursos"]["cuenta"]["por-ver"], 1)
        r = s.post("/api/recurso/estado", {"id": rid, "estado": "visto"})
        self.assertEqual(r.json()["panel"]["recursos"]["cuenta"]["visto"], 1)
        self.assertEqual(s.post("/api/recurso/nuevo", {"url": "hola"}).codigo, 400)


class TestTelegram(Base):
    def setUp(self):
        super().setUp()
        self.tg = TelegramFalso(self)
        self.bot = telegram.Bot(self.ctx, TOKEN, api=self.tg.url, salida=[].append, pausa=0.02, esperas=(0.02,))
        self.addCleanup(self.bot.parar)

    def test_un_enlace_se_guarda(self):
        r = self.bot.atender(CHAT, "https://ejemplo.com/curso-ia para el finde")
        self.assertEqual(r, "Guardado para ver luego: ejemplo.com · curso ia. Lo tienes en Conocimiento, en «Por ver».")
        self.assertIn("ya lo tenías", self.bot.atender(CHAT, "https://ejemplo.com/curso-ia"))
        self.assertEqual(self.bot.atender(CHAT, "hola"), telegram.AYUDA)
        self.assertEqual(self.ver()["lista"][0]["nota"], "para el finde")


if __name__ == "__main__":
    unittest.main()
