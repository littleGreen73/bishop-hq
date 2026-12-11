"""Migración desde legacy: informe previo, gana el más reciente con respaldo, el origen no se toca y solo pasa documentación."""
import io
import json
import os
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path

from bishop import cli, migracion

from .ayuda import Reloj, carpeta_temporal, contexto_vacio


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))
        self.legacy = self.ctx.raiz.parent / "legacy" / "consultoria"
        (self.legacy / "wiki" / "sub").mkdir(parents=True)
        (self.legacy / ".git").mkdir()
        self.kb = self.ctx.raiz / "Kb-vault"
        (self.kb / "wiki").mkdir()
        self.mapa = carpeta_temporal(self) / "mapa.json"
        self.mapa.write_text(json.dumps({"pasos": [{"origen": "../legacy/consultoria", "destino": "Kb-vault"}]}), encoding="utf-8")

    def fichero(self, p, texto, hace):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8")
        t = time.time() - hace
        os.utime(str(p), (t, t))
        return p


class TestPlan(Base):
    def preparar(self):
        self.fichero(self.legacy / "wiki" / "nuevo.md", "nuevo", 100)
        self.fichero(self.legacy / "wiki" / "igual.md", "igual", 100)
        self.fichero(self.kb / "wiki" / "igual.md", "igual", 5000)
        self.fichero(self.legacy / "wiki" / "reciente.md", "de legacy", 100)
        self.fichero(self.kb / "wiki" / "reciente.md", "de la bóveda", 9000)
        self.fichero(self.legacy / "wiki" / "vieja.md", "vieja de legacy", 9000)
        self.fichero(self.kb / "wiki" / "vieja.md", "buena", 100)
        self.fichero(self.legacy / "wiki" / "sub" / "foto.png", "png", 100)
        self.fichero(self.legacy / "script.py", "print(1)", 100)
        self.fichero(self.legacy / ".git" / "config.md", "no", 100)
        self.fichero(self.legacy / ".DS_Store", "no", 100)

    def test_informe_sin_copiar_nada(self):
        self.preparar()
        plan = migracion.planificar(self.ctx, migracion.leer_mapa(self.mapa))
        estado = {x["rel"]: (x["estado"], x["gana"]) for x in plan}
        self.assertEqual(estado, {"wiki/nuevo.md": ("nuevo", "legacy"), "wiki/igual.md": ("igual", ""),
                                  "wiki/reciente.md": ("choca", "legacy"), "wiki/vieja.md": ("choca", "boveda"),
                                  "wiki/sub/foto.png": ("nuevo", "legacy")})
        r = migracion.migrar(self.ctx, self.mapa)
        self.assertEqual(r["copiados"], 0)
        self.assertFalse((self.kb / "wiki" / "nuevo.md").exists())
        texto = Path(r["informe"]).read_text(encoding="utf-8")
        self.assertIn("Solo informe", texto)
        self.assertIn("colisiones: 2 (gana legacy en 1, la bóveda en 1)", texto)

    def test_aplicar_gana_el_mas_reciente_y_respalda(self):
        self.preparar()
        r = migracion.migrar(self.ctx, self.mapa, True)
        self.assertEqual(r["copiados"], 3)
        self.assertEqual((self.kb / "wiki" / "nuevo.md").read_text(encoding="utf-8"), "nuevo")
        self.assertEqual((self.kb / "wiki" / "reciente.md").read_text(encoding="utf-8"), "de legacy")
        self.assertEqual((self.kb / "wiki" / "vieja.md").read_text(encoding="utf-8"), "buena")
        self.assertTrue((self.kb / "wiki" / "sub" / "foto.png").exists())
        self.assertFalse((self.kb / "script.py").exists())
        respaldo = list((self.ctx.datos / "migracion-respaldo").rglob("reciente.md"))
        self.assertEqual([p.read_text(encoding="utf-8") for p in respaldo], ["de la bóveda"])
        self.assertTrue((self.legacy / "wiki" / "reciente.md").exists())          # el origen sigue ahí
        segunda = migracion.planificar(self.ctx, migracion.leer_mapa(self.mapa))
        self.assertEqual({x["estado"] for x in segunda if x["rel"] != "wiki/vieja.md"}, {"igual"})   # repetir no hace nada

    def test_errores_de_mapa(self):
        for malo in ('{"pasos": []}', '{"pasos": [{"origen": "x"}]}', 'no es json'):
            self.mapa.write_text(malo, encoding="utf-8")
            with self.assertRaises(ValueError):
                migracion.leer_mapa(self.mapa)

    def test_destino_fuera_de_las_bovedas_origen_que_falta_y_solapes(self):
        pasos = [{"origen": "../legacy/consultoria", "destino": "../fuera"},
                 {"origen": "../legacy/no-esta", "destino": "Kb-vault"},
                 {"origen": "Kb-vault", "destino": "Kb-vault/wiki"}]
        motivos = [x["motivo"] for x in migracion.planificar(self.ctx, pasos)]
        self.assertEqual(motivos, ["el destino no está dentro de una bóveda de la configuración", "no existe la carpeta de origen",
                                   "origen y destino se solapan"])

    def test_dos_pasos_al_mismo_fichero(self):
        otra = self.ctx.raiz.parent / "legacy" / "otra"
        self.fichero(self.legacy / "a.md", "1", 100)
        self.fichero(otra / "a.md", "2", 100)
        pasos = [{"origen": str(self.legacy), "destino": "Kb-vault"}, {"origen": str(otra), "destino": "Kb-vault"}]
        plan = migracion.planificar(self.ctx, pasos)
        self.assertEqual([x["estado"] for x in plan], ["nuevo", "error"])


class TestCli(Base):
    def test_orden(self):
        self.fichero(self.legacy / "a.md", "1", 100)
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli._migrar(self.ctx, str(self.mapa), False), 0)
        self.assertIn("Nuevos: 1", out.getvalue())
        self.assertIn("repite con --aplicar", out.getvalue())
        with redirect_stderr(io.StringIO()):
            self.assertEqual(cli._migrar(self.ctx, str(self.mapa) + ".no", False), 2)


if __name__ == "__main__":
    unittest.main()
