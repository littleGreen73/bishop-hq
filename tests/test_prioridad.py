"""Prioridad de las tareas (método NorthPlanner): 1 crítica, 2 importante, 3 si hay tiempo."""
import unittest
from datetime import datetime

from bishop import datos, panel, tareas

from .ayuda import Reloj, ServidorPrueba, contexto_vacio


class TestPrioridad(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))

    def test_emojis_de_obsidian_tasks(self):
        self.assertEqual([tareas.prioridad(t) for t in ("x ⏫", "x 🔺", "x 🔼", "x 🔽", "x ⏬", "x")], [1, 1, 2, 3, 3, 2])

    def test_la_casilla_lleva_su_prioridad_y_el_emoji_no_sale_en_el_texto(self):
        (self.ctx.raiz / "Proy-vault" / "t.md").write_text("- [ ] Pagar seguro ⏫ 📅 2026-12-11\n- [ ] Leer 🔽 📅 2026-12-11\n", encoding="utf-8")
        hoy = [t for t in panel.modelo(self.ctx, True)["tareas"] if t["col"] == "h"]
        self.assertEqual([(t["x"], t["pri"]) for t in hoy], [("Pagar seguro", 1), ("Leer", 3)])

    def test_propias_con_prioridad_orden_y_cambio(self):
        a = datos.tarea_nueva(self.ctx, "B normal", due="2026-12-11")
        datos.tarea_nueva(self.ctx, "A crítica", due="2026-12-11", prioridad=1)
        self.assertEqual(a["prioridad"], 2)
        self.assertEqual([t["x"] for t in panel.modelo(self.ctx)["tareas"]], ["A crítica", "B normal"])
        datos.tarea_prioridad(self.ctx, a["id"], 1)
        self.assertEqual(datos.cargar(self.ctx)["tareas"][0]["prioridad"], 1)
        for malo in (0, 4, "1", True, 1.0):
            with self.assertRaises(ValueError):
                datos.tarea_prioridad(self.ctx, a["id"], malo)
        with self.assertRaises(ValueError):
            datos.tarea_prioridad(self.ctx, "nada", 1)

    def test_una_critica_cerrada_suma_un_poco_mas(self):
        n = datos.tarea_nueva(self.ctx, "Normal", due="2026-12-11")
        c = datos.tarea_nueva(self.ctx, "Crítica", due="2026-12-11", prioridad=1)
        datos.tarea_hecha(self.ctx, n["id"], True)
        self.assertEqual(panel.modelo(self.ctx)["puntuacion"]["tareas"], 8)
        datos.tarea_hecha(self.ctx, c["id"], True)
        self.assertEqual(panel.modelo(self.ctx)["puntuacion"]["tareas"], 18)

    def test_las_viejas_sin_prioridad_cargan_con_2(self):
        self.assertEqual(datos._tareas([{"id": "u-1", "x": "Vieja"}])[0]["prioridad"], 2)

    def test_ruta(self):
        t = datos.tarea_nueva(self.ctx, "X")
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/tarea/prioridad", {"id": t["id"], "prioridad": 3})
        self.assertEqual((r.codigo, r.json()["tarea"]["prioridad"]), (200, 3))
        self.assertEqual(s.post("/api/tarea/prioridad", {"id": t["id"], "prioridad": 5}).codigo, 400)
        self.assertEqual(s.post("/api/tarea/nueva", {"texto": "Y", "prioridad": 1}).json()["tarea"]["prioridad"], 1)


if __name__ == "__main__":
    unittest.main()
