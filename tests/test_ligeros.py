"""Proyectos sin bóveda: se crean, se editan, salen en Proyectos y se pueden pasar a bóveda."""
import json
import unittest
from datetime import datetime

from bishop import config, ligeros, panel

from .ayuda import Reloj, ServidorPrueba, carpeta_temporal, contexto_vacio


class TestLigeros(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))

    def proy(self, pid):
        return next(p for p in panel.modelo(self.ctx)["proyectos"] if p["id"] == pid)

    def test_crear_editar_y_estancado(self):
        p = ligeros.nuevo(self.ctx, "Reforma del baño", "personal")
        m = self.proy(p["id"])
        self.assertEqual((m["n"], m["ar"], m["f"], m["a"], m["b"], m["ligero"], m["hace"]),
                         ("Reforma del baño", "personal", "Por empezar", "sin bóveda", "", True, "hoy"))
        ligeros.editar(self.ctx, p["id"], {"fase": "En marcha", "avance": 30, "sig": "Pedir presupuesto", "tareas": ["Medir", " "],
                                           "nota": "Visitado el showroom"})
        m = self.proy(p["id"])
        self.assertEqual((m["f"], m["w"], m["sig"], m["tareas"], m["c"]), ("En marcha", 30, "Pedir presupuesto", ["Medir"], "Visitado el showroom"))
        self.reloj.avanzar(days=10)
        self.assertTrue(panel.estancado(self.proy(p["id"])))
        ligeros.editar(self.ctx, p["id"], {"fase": "Hecho"})
        self.assertFalse(panel.estancado(self.proy(p["id"])))

    def test_errores_y_borrar(self):
        p = ligeros.nuevo(self.ctx, "Uno")
        for malo in ({"fase": "Ya"}, {"avance": 101}, {"avance": "5"}, {"sig": 3}, {"tareas": "x"}, {"area": "nada"}, "x"):
            with self.assertRaises(ValueError, msg=repr(malo)):
                ligeros.editar(self.ctx, p["id"], malo)
        with self.assertRaises(ValueError):
            ligeros.nuevo(self.ctx, "uno")
        ligeros.borrar(self.ctx, p["id"])
        with self.assertRaises(ValueError):
            ligeros.borrar(self.ctx, p["id"])

    def test_pasar_a_boveda(self):
        self.ctx.carpeta_conf = carpeta_temporal(self)
        (self.ctx.carpeta_conf / config.FICHERO).write_text(json.dumps({"bovedas": ["Proy-vault"], "conocimiento": "Kb-vault"}), encoding="utf-8")
        self.ctx.recargar()
        p = ligeros.nuevo(self.ctx, "Club de motos", "personal")
        ligeros.editar(self.ctx, p["id"], {"fase": "En marcha", "sig": "Ruta de enero", "tareas": ["Reservar comida"], "repo": "club"})
        r = ligeros.a_boveda(self.ctx, p["id"])
        self.assertEqual(r["id"], "Club-de-motos-vault")
        st = (self.ctx.raiz / "Club-de-motos-vault" / "00_STATUS_CLIENTE.md").read_text(encoding="utf-8")
        for trozo in ("# Proyecto: Club de motos", "**Tipo:** proyecto · personal", "**Fase Activa:** 🔄 En marcha", "- Ruta de enero",
                      "- Reservar comida", "**Repo:** club"):
            self.assertIn(trozo, st)
        ids = [x["id"] for x in panel.modelo(self.ctx, True)["proyectos"]]
        self.assertNotIn(p["id"], ids)
        self.assertIn("Club-de-motos-vault", ids)

    def test_rutas(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/proyecto/nuevo", {"nombre": "Huerto", "area": "personal"})
        self.assertEqual(r.codigo, 200)
        pid = r.json()["proyecto"]["id"]
        self.assertEqual(s.post("/api/proyecto/editar", {"id": pid, "avance": 50}).json()["proyecto"]["w"], 50)
        self.assertEqual(s.post("/api/proyecto/editar", {"id": pid, "avance": 500}).codigo, 400)
        self.assertEqual(s.post("/api/proyecto/borrar", {"id": pid}).codigo, 200)
