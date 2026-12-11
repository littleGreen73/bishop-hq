"""Objetivos a 12 meses y largo plazo por área, y hábitos «a evitar» (método NorthPlanner)."""
import unittest
from datetime import datetime

from bishop import datos, panel

from .ayuda import Reloj, ServidorPrueba, contexto_vacio


class TestObjetivos(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))

    def test_por_defecto_vacios(self):
        a = panel.modelo(self.ctx)["areas"][2]
        self.assertEqual((a["id"], a["largo"], a["objetivos"]), ("salud", "", []))

    def test_guardar_y_avanzar(self):
        a = datos.area_objetivos(self.ctx, "salud", "  Llegar a los 60 en forma ",
                                 [{"texto": "Correr una media maratón", "actual": 0, "meta": 1},
                                  {"texto": "Entrenos", "actual": 12.5, "meta": 150, "unidad": "días"}])
        self.assertEqual(a["largo"], "Llegar a los 60 en forma")
        self.assertEqual(a["objetivos"][1], {"texto": "Entrenos", "actual": 12.5, "meta": 150, "unidad": "días"})
        o = datos.objetivo_avance(self.ctx, "salud", 1, 20)
        self.assertEqual(o["actual"], 20)
        self.assertEqual(panel.modelo(self.ctx)["areas"][2]["objetivos"][1]["actual"], 20)

    def test_errores(self):
        malos = [("nada", "", []), ("salud", "x" * 201, []), ("salud", "", [{"texto": "a", "meta": 1}] * 6),
                 ("salud", "", [{"texto": "", "meta": 1}]), ("salud", "", [{"texto": "a", "meta": 0}]),
                 ("salud", "", [{"texto": "a", "meta": 5, "actual": -1}]), ("salud", "", [{"texto": "a", "meta": True}]),
                 ("salud", "", "lista")]
        for area, largo, objs in malos:
            with self.assertRaises(ValueError, msg=repr((area, objs))):
                datos.area_objetivos(self.ctx, area, largo, objs)
        with self.assertRaises(ValueError):
            datos.objetivo_avance(self.ctx, "salud", 0, 3)

    def test_editado_a_mano_se_normaliza(self):
        d = datos.cargar(self.ctx)
        d["areas"][0]["objetivos"] = [{"texto": "Bien", "meta": 10, "actual": 3}, {"texto": "Sin meta"}, "raro",
                                      {"texto": "Inf", "meta": float("inf")}]
        datos.guardar(self.ctx, d)
        self.assertEqual(datos.cargar(self.ctx)["areas"][0]["objetivos"], [{"texto": "Bien", "actual": 3, "meta": 10, "unidad": ""}])

    def test_rutas(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/area/objetivos", {"area": "estudio", "largo": "", "objetivos": [{"texto": "Leer", "meta": 24, "unidad": "libros"}]})
        self.assertEqual(r.codigo, 200)
        self.assertEqual(s.post("/api/area/objetivo", {"area": "estudio", "i": 0, "actual": 3}).json()["objetivo"]["actual"], 3)
        self.assertEqual(s.post("/api/area/objetivo", {"area": "estudio", "i": 4, "actual": 3}).codigo, 400)


class TestHabitosEvitar(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))

    def _hab(self, hid):
        return next(h for h in panel.modelo(self.ctx)["habitos"] if h["id"] == hid)

    def test_racha_cuenta_dias_sin_hacerlo(self):
        h = datos.habito_nuevo(self.ctx, "Picar entre horas", "salud", "evitar")
        self.assertEqual((h["tipo"], h["desde"], h["racha"]), ("evitar", "2026-12-11", 1))
        self.reloj.avanzar(days=4)
        self.assertEqual(self._hab(h["id"])["racha"], 5)
        datos.habito_marcar(self.ctx, h["id"], True)            # hoy ha caído
        m = self._hab(h["id"])
        self.assertEqual((m["racha"], m["hoy"], m["tipo"]), (0, True, "evitar"))
        self.reloj.avanzar(days=2)
        self.assertEqual(self._hab(h["id"])["racha"], 2)

    def test_no_puntua(self):
        antes = panel.modelo(self.ctx)
        h = datos.habito_nuevo(self.ctx, "Móvil en la cama", "personal", "evitar")
        datos.habito_marcar(self.ctx, h["id"], True)
        despues = panel.modelo(self.ctx)
        self.assertEqual(antes["puntuacion"], despues["puntuacion"])
        self.assertEqual(antes["semana"]["heat_detail"], despues["semana"]["heat_detail"])

    def test_nuevo_y_borrar(self):
        h = datos.habito_nuevo(self.ctx, "Leer 10 páginas", "estudio")
        self.assertNotIn("tipo", h)
        with self.assertRaises(ValueError):
            datos.habito_nuevo(self.ctx, "leer 10 páginas", "estudio")
        for malo in (("", "salud", "hacer"), ("x", "nada", "hacer"), ("x", "salud", "quizá")):
            with self.assertRaises(ValueError):
                datos.habito_nuevo(self.ctx, *malo)
        datos.habito_borrar(self.ctx, h["id"])
        self.assertNotIn(h["id"], [x["id"] for x in panel.modelo(self.ctx)["habitos"]])
        entreno = next(x for x in datos.cargar(self.ctx)["habitos"] if x.get("entreno"))
        with self.assertRaises(ValueError):
            datos.habito_borrar(self.ctx, entreno["id"])

    def test_rutas(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/habito/nuevo", {"nombre": "Fumar", "area": "salud", "tipo": "evitar"})
        self.assertEqual(r.codigo, 200)
        hid = r.json()["habito"]["id"]
        self.assertEqual(s.post("/api/habito/borrar", {"id": hid}).codigo, 200)
        self.assertEqual(s.post("/api/habito/nuevo", {"nombre": "", "area": "salud"}).codigo, 400)
