"""Contexto de IA por bóveda: CONTEXTO.md y CLAUDE.md / AGENTS.md / GEMINI.md, con enlaces o, sin ellos (Windows), su alternativa."""
import json
import os
import unittest
from datetime import datetime
from unittest import mock

from bishop import bovedas, config, enrutador, ia

from .ayuda import Reloj, ServidorPrueba, carpeta_temporal, contexto_vacio


def _sin_enlaces(*a, **k):
    raise OSError(1314, "El cliente no dispone de un privilegio requerido")      # lo que dice Windows sin modo de desarrollador


def _puede_enlazar(carpeta):
    try:
        os.symlink("x", str(carpeta / ".prueba-enlace"))
        os.unlink(str(carpeta / ".prueba-enlace"))
        return True
    except (OSError, NotImplementedError):
        return False


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))
        self.proy = self.ctx.raiz / "Proy-vault"


class TestPreparar(Base):
    def test_lista_la_principal_primero_y_dice_que_falta(self):
        r = bovedas.listar(self.ctx)
        self.assertEqual([b["id"] for b in r], ["Kb-vault", "Proy-vault"])
        self.assertTrue(r[0]["principal"])
        self.assertEqual(r[1]["enlaces"], {"CLAUDE.md": "falta", "AGENTS.md": "falta", "GEMINI.md": "falta"})
        self.assertFalse(r[1]["listo"])

    def test_con_enlaces_simbolicos(self):
        if not _puede_enlazar(self.proy):
            self.skipTest("este sistema no deja crear enlaces simbólicos")
        r = bovedas.preparar(self.ctx, "Proy-vault")
        self.assertTrue(r["creado"])
        self.assertEqual(set(r["enlaces"].values()), {"enlace"})
        self.assertTrue(r["listo"])
        self.assertTrue((self.proy / "CONTEXTO.md").read_text(encoding="utf-8").startswith("# Contexto · Proy"))
        self.assertEqual(os.readlink(str(self.proy / "CLAUDE.md")), "CONTEXTO.md")      # relativo: sobrevive a mover la carpeta
        self.assertEqual((self.proy / "AGENTS.md").read_text(encoding="utf-8"), (self.proy / "CONTEXTO.md").read_text(encoding="utf-8"))

    def test_sin_enlaces_importa_y_copia(self):
        with mock.patch.object(bovedas.os, "symlink", side_effect=_sin_enlaces):
            r = bovedas.preparar(self.ctx, "Proy-vault")
        self.assertEqual(r["enlaces"], {"CLAUDE.md": "importa", "AGENTS.md": "copia", "GEMINI.md": "importa"})
        self.assertTrue(r["listo"])
        self.assertEqual((self.proy / "CLAUDE.md").read_text(encoding="utf-8"), "@CONTEXTO.md\n")
        agents = (self.proy / "AGENTS.md").read_text(encoding="utf-8")
        self.assertTrue(agents.startswith(bovedas.MARCA_COPIA))
        self.assertIn("# Contexto · Proy", agents)

    def test_la_copia_se_refresca_antes_de_llamar_a_un_cli(self):
        with mock.patch.object(bovedas.os, "symlink", side_effect=_sin_enlaces):
            bovedas.preparar(self.ctx, "Proy-vault")
        (self.proy / "CONTEXTO.md").write_text("# Nuevo contexto\n", encoding="utf-8")
        self.assertEqual(bovedas.cwd(self.ctx, "Proy-vault"), self.proy)
        self.assertEqual((self.proy / "AGENTS.md").read_text(encoding="utf-8"), bovedas.MARCA_COPIA + "# Nuevo contexto\n")

    def test_no_pisa_lo_que_no_es_suyo_ni_un_contexto_existente(self):
        (self.proy / "CLAUDE.md").write_text("Mis reglas", encoding="utf-8")
        (self.proy / "CONTEXTO.md").write_text("Ya escrito", encoding="utf-8")
        with mock.patch.object(bovedas.os, "symlink", side_effect=_sin_enlaces):
            r = bovedas.preparar(self.ctx, "Proy-vault")
        self.assertFalse(r["creado"])
        self.assertEqual(r["respetados"], ["CLAUDE.md"])
        self.assertEqual((self.proy / "CLAUDE.md").read_text(encoding="utf-8"), "Mis reglas")
        self.assertEqual((self.proy / "CONTEXTO.md").read_text(encoding="utf-8"), "Ya escrito")
        self.assertFalse(r["listo"])

    def test_una_boveda_que_no_esta_en_la_configuracion(self):
        (self.ctx.raiz / "Otra").mkdir()
        for malo in ("Otra", "../fuera", "", None):
            with self.assertRaises(ValueError):
                bovedas.preparar(self.ctx, malo)


class TestCrear(Base):
    def setUp(self):
        super().setUp()
        self.ctx.carpeta_conf = carpeta_temporal(self)
        (self.ctx.carpeta_conf / config.FICHERO).write_text(json.dumps({"bovedas": ["Proy-vault"], "conocimiento": "Kb-vault"}), encoding="utf-8")
        self.ctx.recargar()

    def test_crea_la_boveda_la_prepara_y_la_anade_a_la_configuracion(self):
        with mock.patch.object(bovedas.os, "symlink", side_effect=_sin_enlaces):
            r = bovedas.crear(self.ctx, "App Entreno")
        b = self.ctx.raiz / "App-Entreno-vault"
        self.assertEqual((r["id"], r["aviso"]), ("App-Entreno-vault", ""))
        self.assertIn("# Proyecto: App Entreno", (b / "00_STATUS_CLIENTE.md").read_text(encoding="utf-8"))
        self.assertTrue(r["listo"])
        comun = json.loads((self.ctx.carpeta_conf / config.FICHERO).read_text(encoding="utf-8"))
        self.assertEqual(comun["bovedas"], ["Proy-vault", "App-Entreno-vault"])
        self.assertIn("App-Entreno-vault", self.ctx.conf["bovedas"])

    def test_si_la_lista_esta_en_la_capa_del_equipo_va_ahi(self):
        (self.ctx.carpeta_conf / config.FICHERO_LOCAL).write_text(json.dumps({"bovedas": ["Proy-vault", "Local-vault"]}), encoding="utf-8")
        self.ctx.recargar()
        bovedas.crear(self.ctx, "Nuevo")
        local = json.loads((self.ctx.carpeta_conf / config.FICHERO_LOCAL).read_text(encoding="utf-8"))
        self.assertEqual(local["bovedas"], ["Proy-vault", "Local-vault", "Nuevo-vault"])

    def test_sin_poder_guardar_la_configuracion_la_crea_y_avisa(self):
        self.ctx.carpeta_conf = None
        r = bovedas.crear(self.ctx, "Suelta")
        self.assertIn("no pude añadirla", r["aviso"])
        self.assertTrue((self.ctx.raiz / "Suelta-vault" / "CONTEXTO.md").exists())
        self.assertIn("Suelta-vault", self.ctx.conf["bovedas"])

    def test_nombres_no_validos_y_carpetas_que_ya_existen(self):
        for malo in ("x", "a/b", "..", "nombre;rm", 3):
            with self.assertRaises(ValueError):
                bovedas.crear(self.ctx, malo)
        with self.assertRaisesRegex(ValueError, "Ya existe"):
            bovedas.crear(self.ctx, "Proy")


class TestEnrutador(Base):
    def test_los_cli_arrancan_en_la_boveda_y_ollama_recibe_el_contexto(self):
        bovedas.preparar(self.ctx, "Proy-vault")
        (self.proy / "CONTEXTO.md").write_text("Proyecto de prueba", encoding="utf-8")
        with mock.patch.object(ia, "preguntar_claude", return_value="hola") as cl:
            enrutador._llamar(self.ctx, "claude", "pregunta", "Proy-vault")
        self.assertEqual(cl.call_args[0][2], self.proy)
        with mock.patch.object(ia, "preguntar_ollama", return_value="hola") as ol:
            enrutador._llamar(self.ctx, "ollama", "pregunta", "Proy-vault")
        self.assertIn("Proyecto de prueba", ol.call_args[0][1][0]["content"])
        with mock.patch.object(ia, "preguntar_codex", return_value="hola") as cx:
            enrutador._llamar(self.ctx, "chatgpt", "pregunta")
        self.assertIsNone(cx.call_args[0][2])

    def test_una_boveda_desconocida_es_un_400_y_no_cuenta_como_fallo_de_nadie(self):
        with self.assertRaises(ValueError):
            enrutador.preguntar(self.ctx, "hola", boveda="Inventada")

    def test_la_carpeta_de_trabajo_del_cli(self):
        self.assertEqual(ia._carpeta_trabajo(self.ctx, {"carpeta": "Kb-vault"}, self.proy), self.proy)
        self.assertEqual(ia._carpeta_trabajo(self.ctx, {"carpeta": "Kb-vault"}, None), self.ctx.raiz / "Kb-vault")
        self.assertEqual(ia._carpeta_trabajo(self.ctx, {"carpeta": "NoEsta"}, None), self.ctx.raiz)


class TestServidor(Base):
    def test_rutas(self):
        s = ServidorPrueba(self, self.ctx)
        j = s.get("/api/bovedas").json()
        self.assertEqual(len(j["bovedas"]), 2)
        with mock.patch.object(bovedas.os, "symlink", side_effect=_sin_enlaces):
            r = s.post("/api/boveda/preparar", {"id": "Proy-vault"})
        self.assertEqual(r.codigo, 200)
        self.assertTrue(r.json()["boveda"]["listo"])
        self.assertEqual(s.post("/api/boveda/preparar", {"id": "Nada"}).codigo, 400)
        self.assertEqual(s.post("/api/ia", {"prompt": "hola", "boveda": 3}).codigo, 400)
        self.assertEqual(s.post("/api/ia", {"prompt": "hola", "boveda": "Nada"}).codigo, 400)


if __name__ == "__main__":
    unittest.main()
