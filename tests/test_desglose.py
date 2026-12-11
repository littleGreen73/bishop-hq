"""Meta → tareas: el desglose de la IA queda en Decidir y solo lo aprobado se crea como tareas, con el plan en la bóveda."""
import json
import unittest
from datetime import datetime
from unittest import mock

from bishop import datos, desglose, enrutador, panel

from .ayuda import Reloj, ServidorPrueba, contexto_vacio

RESPUESTA = {"text": "Aquí va:\n```json\n%s\n```" % json.dumps({
    "raiz": "Correr una media maratón en otoño", "ramas": ["Base aeróbica", "Plan de carreras"],
    "tareas": [{"texto": "Elegir la carrera", "minutos": 15, "energia": "baja", "dias": 0},
               {"texto": "Hacer un plan de 12 semanas", "minutos": 45, "energia": "alta", "dias": 2},
               {"texto": "Comprar zapatillas", "minutos": 60, "energia": "media", "dias": 5},
               {"texto": "", "minutos": 10},
               {"texto": "Primera tirada de 5 km", "minutos": 40, "energia": "rara", "dias": 500}]}), "nombre": "Ollama"}


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))
        datos.area_objetivos(self.ctx, "salud", "Estar en forma", [{"texto": "Kilómetros corriendo", "actual": 120, "meta": 800, "unidad": "km"}])


class TestDesglose(Base):
    def test_desglosar_aprobar_lo_marcado_y_guardar_el_plan(self):
        with mock.patch.object(enrutador, "preguntar", return_value=RESPUESTA) as pr:
            x = desglose.desglosar(self.ctx, "salud", 0)
        self.assertTrue(pr.call_args.kwargs["solo_local"])                 # por defecto, solo en local
        self.assertIn("Kilómetros corriendo (ahora 120 de 800 km)", pr.call_args[0][1])
        self.assertEqual([t["texto"] for t in x["tareas"]], ["Elegir la carrera", "Hacer un plan de 12 semanas", "Comprar zapatillas",
                                                             "Primera tirada de 5 km"])
        self.assertEqual(x["tareas"][1]["fecha"], "2026-12-13")
        self.assertEqual((x["tareas"][3]["energia"], x["tareas"][3]["fecha"]), ("media", "2027-03-11"))     # energía rara y días topados a 90
        m = panel.modelo(self.ctx)
        self.assertEqual([d["id"] for d in m["desgloses"]], [x["id"]])
        self.assertFalse([t for t in m["tareas"] if t.get("propia")])      # aún no se crea nada
        r = desglose.aprobar(self.ctx, x["id"], [{"texto": "Elegir la carrera de otoño", "fecha": "2026-12-12", "minutos": 15, "energia": "baja"},
                                                {"texto": "Comprar zapatillas", "fecha": "", "minutos": 60, "energia": ""}])
        self.assertEqual([(t["x"], t["due"], t["ar"], t["p"]) for t in r["tareas"]],
                         [("Elegir la carrera de otoño", "2026-12-12", "salud", "Desglose"), ("Comprar zapatillas", "", "salud", "Desglose")])
        self.assertEqual(r["tareas"][0]["energia"], "baja")
        nota = (self.ctx.raiz / r["nota"]).read_text(encoding="utf-8")
        self.assertTrue(r["nota"].startswith("Kb-vault/personal/planes/2026-12-11-correr-una-media"))
        self.assertIn("- Base aeróbica", nota)
        self.assertNotIn("- [ ]", nota)
        self.assertEqual(panel.modelo(self.ctx)["desgloses"], [])

    def test_con_la_cadena_y_errores(self):
        with mock.patch.object(enrutador, "preguntar", return_value=RESPUESTA) as pr:
            x = desglose.desglosar(self.ctx, "salud", None, local=False)
        self.assertFalse(pr.call_args.kwargs["solo_local"])
        self.assertIn("Estar en forma", pr.call_args[0][1])
        with mock.patch.object(enrutador, "preguntar", return_value={"text": "no sé", "nombre": "Ollama"}):
            with self.assertRaises(RuntimeError):
                desglose.desglosar(self.ctx, "salud")
        for area, obj in (("nada", None), ("salud", 3), ("estudio", None)):          # estudio no tiene meta en un contexto vacío
            with self.assertRaises(ValueError, msg=(area, obj)):
                desglose.desglosar(self.ctx, area, obj)
        for malas in ([], [{"texto": ""}], [{"texto": "x", "fecha": "mañana"}], "x"):
            with self.assertRaises(ValueError, msg=repr(malas)):
                desglose.aprobar(self.ctx, x["id"], malas)
        desglose.descartar(self.ctx, x["id"])
        with self.assertRaises(ValueError):
            desglose.aprobar(self.ctx, x["id"], [{"texto": "x"}])

    def test_por_el_servidor(self):
        s = ServidorPrueba(self, self.ctx)
        with mock.patch.object(enrutador, "preguntar", return_value=RESPUESTA):
            r = s.post("/api/desglosar", {"area": "salud", "objetivo": 0})
        self.assertEqual(r.codigo, 200)
        did = r.json()["desglose"]["id"]
        r = s.post("/api/desglose/aprobar", {"id": did, "tareas": [{"texto": "Elegir la carrera", "fecha": "2026-12-11", "minutos": 15}]})
        self.assertEqual((r.codigo, len(r.json()["tareas"])), (200, 1))
        self.assertEqual(s.post("/api/desglose/descartar", {"id": did}).codigo, 400)


if __name__ == "__main__":
    unittest.main()
