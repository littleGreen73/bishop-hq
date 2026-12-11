"""Fotos a un modelo con visión: Ollama primero (local), luego ChatGPT y Claude; Mappy solo en local; HEIC solo en el Mac."""
import base64
import json
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from bishop import enrutador, ia, mappy, vision

from .ayuda import Reloj, contexto_vacio

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None, ollama={"activo": True, "url": "http://127.0.0.1:9", "modelo": "q", "modelo_vision": "qwen2.5vl"},
                                  mappy={"carpeta": "Bandeja", "notas_apple": False})
        Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))
        self.bandeja = self.ctx.raiz / "Bandeja"
        self.bandeja.mkdir()
        self.foto = self.bandeja / "agenda.png"
        self.foto.write_bytes(PNG)


class TestPreparar(Base):
    def test_valida_formato_tamano_y_existencia(self):
        self.assertEqual(vision.preparar(self.ctx, self.foto), self.foto.resolve())
        (self.bandeja / "a.gif").write_bytes(b"x")
        for malo, msg in ((self.bandeja / "a.gif", "Formato"), (self.bandeja / "no.png", "No encuentro")):
            with self.assertRaisesRegex(ValueError, msg):
                vision.preparar(self.ctx, malo)

    def test_heic_fuera_del_mac_avisa(self):
        heic = self.bandeja / "a.heic"
        heic.write_bytes(b"x")
        with mock.patch.object(vision.sys, "platform", "win32"):
            with self.assertRaisesRegex(ValueError, "solo se pueden convertir en el Mac"):
                vision.preparar(self.ctx, heic)

    def test_heic_en_el_mac_se_convierte_con_sips(self):
        heic = self.bandeja / "a.heic"
        heic.write_bytes(b"x")

        def sips(cmd, **k):
            Path(cmd[-1]).write_bytes(PNG)
            return mock.Mock(returncode=0, stderr="")
        with mock.patch.object(vision.sys, "platform", "darwin"), mock.patch.object(vision.shutil, "which", return_value="/usr/bin/sips"), \
                mock.patch.object(vision.subprocess, "run", side_effect=sips) as run:
            p = vision.preparar(self.ctx, heic)
        self.assertEqual(run.call_args[0][0][:4], ["sips", "-s", "format", "jpeg"])
        self.assertEqual((p.suffix, p.parent.name), (".jpg", "vision"))


class TestEnrutador(Base):
    def test_ollama_primero_con_la_imagen_en_base64(self):
        with mock.patch.object(ia, "preguntar_ollama", return_value="veo una agenda") as ol:
            r = enrutador.preguntar(self.ctx, "¿Qué pone?", imagenes=[self.foto])
        self.assertEqual((r["proveedor"], r["text"]), ("ollama", "veo una agenda"))
        mensajes, modelo = ol.call_args[0][1], ol.call_args[0][2]
        self.assertEqual((modelo, mensajes[0]["images"]), ("qwen2.5vl", [base64.b64encode(PNG).decode()]))

    def test_sin_modelo_de_vision_pasa_a_chatgpt_y_no_a_antigravity(self):
        self.ctx.conf["ollama"]["modelo_vision"] = ""
        with mock.patch.object(enrutador, "listo", side_effect=lambda c, p: True), \
                mock.patch.object(ia, "preguntar_codex", return_value="agenda") as cx, \
                mock.patch.object(ia, "preguntar_antigravity") as ag:
            r = enrutador.preguntar(self.ctx, "¿Qué pone?", imagenes=[self.foto])
        self.assertEqual(r["proveedor"], "chatgpt")
        self.assertEqual(cx.call_args[0][3], [self.foto.resolve()])
        self.assertEqual(r["saltados"][0], {"proveedor": "ollama", "motivo": "no está conectado"})
        ag.assert_not_called()

    def test_solo_local_no_sale_del_equipo(self):
        self.ctx.conf["ollama"]["modelo_vision"] = ""
        with mock.patch.object(enrutador, "listo", side_effect=lambda c, p: True), mock.patch.object(ia, "preguntar_codex") as cx:
            with self.assertRaises(Exception):
                enrutador.preguntar(self.ctx, "¿Qué pone?", imagenes=[self.foto], solo_local=True)
        cx.assert_not_called()

    def test_codex_recibe_image_y_claude_la_ruta(self):
        lanzar = mock.Mock(return_value="ok")
        with mock.patch.object(ia, "_lanzar", lanzar):
            ia.preguntar_codex(self.ctx, "hola", self.bandeja, [self.foto])
        args = lanzar.call_args[0][2]
        self.assertEqual(args[args.index("--image") + 1], str(self.foto))
        self.assertEqual(args[-1], "-")
        with mock.patch.object(ia, "preguntar_claude", return_value="ok") as cl:
            enrutador._llamar_imagen(self.ctx, "claude", "hola", [self.foto])
        self.assertIn(str(self.foto), cl.call_args[0][1])
        self.assertEqual(cl.call_args[0][2], self.bandeja)
        with self.assertRaises(ValueError):
            enrutador.preguntar(self.ctx, "hola", proveedor="antigravity", imagenes=[self.foto])


class TestMappy(Base):
    def test_una_foto_de_la_bandeja_se_lee_y_se_usa_lo_transcrito(self):
        resp = json.dumps({"texto": "Lunes: llamar al banco", "accion": "obsidian", "area": "finanzas", "titulo": "Agenda lunes",
                           "fecha": "", "confianza": 70, "motivo": "página de agenda"})
        with mock.patch.object(mappy.sys, "platform", "linux"), mock.patch.object(ia, "preguntar_ollama", return_value=resp):
            self.assertEqual(mappy.proponer(self.ctx), 1)
            p = mappy.listar(self.ctx)["items"][0]["propuesta"]
            self.assertEqual((p["origen"], p["texto"], p["area"]), ("ollama-vision", "Lunes: llamar al banco", "finanzas"))
            r = mappy.resolver(self.ctx, "f:agenda.png", "obsidian")
        nota = (self.ctx.raiz / "Kb-vault" / r.split("Kb-vault/")[1]).read_text(encoding="utf-8")
        self.assertIn("Lunes: llamar al banco", nota)

    def test_sin_vision_la_foto_cae_en_las_reglas(self):
        self.ctx.conf["ollama"]["modelo_vision"] = ""
        with mock.patch.object(mappy.sys, "platform", "linux"):
            mappy.proponer(self.ctx)
            p = mappy.listar(self.ctx)["items"][0]["propuesta"]
        self.assertEqual((p["origen"], p["accion"]), ("reglas", "obsidian"))


if __name__ == "__main__":
    unittest.main()
