import unittest
from datetime import date

from mother_hq import proyectos

from .ayuda import contexto_vacio, escribir

STATUS = """# 📊 Panel de Control y Estado: Proyecto Faro

**Tipo:** Cliente · Logística
**Última actualización:** 2026-11-03 · Revisión de sprint
**📅 DEADLINE FINAL DEL PROYECTO:** 15/01/2027
**Fase Activa Actual:** 🔄 Fase 2: Integraciones
**Repo:** github.com/ejemplo/faro

| Fase / Módulo | Responsable | Estado | Progreso | Horas | Deadline |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Fase 1: MVP** | Equipo | ✅ | ▓▓▓▓▓▓▓▓▓▓ (100%) | 120h / 110h | 04/10/2026 |
| **Fase 2: Integraciones** | Equipo | 🔄 | ▓▓▓▓▓▓░░░░ (60%) | 95h / 160h | 24/11/2026 |
| **Fase 3: Cierre** | Equipo | ⏳ | ░░░░░░░░░░ (0%) | 0h / 90h | 18/01/2027 |

#### 🛑 3. Bloqueos Actuales
* Esperando credenciales del ERP
* ~~Revisión legal~~ (resuelto)

#### ⚠️ 4. Riesgos
* Dependencia del entorno de pruebas

#### 📌 5. Pendientes del usuario
* Confirmar la fecha del piloto

#### ✅ 6. Siguientes pasos
- [ ] T-010 Preparar el piloto (con operaciones)
- [x] Cerrar el sprint
- [ ] \u23f8 Esperando respuesta
- [ ] ~~Cancelada~~
"""

LIBRE = """# Software Factory

Actualizado: 2026-11-02

## Estado actual
- Cliente piloto en marcha
- Pendiente de contrato

## Siguientes pasos
- Cerrar el alcance
"""

BITACORA = """# Bitácora

## [2026-11-03] - Fase 2: Revisión de sprint
* Se acepta el cambio.

#### [2026-10-20] - Decisión sobre el mapa

| Fecha | Cambio | Detalle |
| --- | --- | --- |
| 2026-10-10 | Arranque | Primera reunión |
"""

DASHBOARD = """def load(ruta):
    return {
        "phases": [
            {"name": "Fase A «piloto»", "status": "🔄 En curso", "pct": 42, "deadline": "01/12/2026", "inv": "10h", "est": "20h"},
            {"name": "Fase B", "status": "⏳", "pct": 0, "deadline": "", "inv": "0h", "est": "30h"},
        ],
        "specs": [["SPEC-01", "F1", "✅ Aprobada", "3/5 hechos"], ["SPEC-02", "F2", "📝 Borrador", "0/4"]],
    }
"""


def proyecto_completo(ctx):
    r = ctx.raiz / "Proy-vault"
    escribir(r, "00_STATUS_CLIENTE.md", STATUS)
    escribir(r, "factoria/tasks/pending/T-001-uno.md", "---\nid: T-001\ntitulo: Primera tarea\nriesgo: bajo\n---\ncuerpo\n")
    escribir(r, "factoria/tasks/pending/T-002-dos.md",
             "---\nid: T-002\ntitulo: Segunda tarea\nen_espera: true\nen_espera_motivo: Falta el visto bueno\n---\n")
    escribir(r, "factoria/tasks/blocked/T-003-tres.md", "---\nid: T-003\ntitulo: Tercera tarea\n---\n")
    escribir(r, "factoria/tasks/done/T-004-cuatro.md", "---\nid: T-004\ntitulo: Cuarta tarea\n---\n")
    escribir(r, "factoria/DEC-01-usar-sqlite.md", "# DEC-01\n")
    escribir(r, "factoria/TEC-01-arquitectura.md", "# TEC-01\n")
    escribir(r, "factoria/BITACORA.md", BITACORA)
    escribir(r, "revisar/2026-11-02-pendientes.md", "# Pendientes\n\n- Aclarar el alcance\n- Otro punto\n")
    return r


class TestProyecto(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.b = proyecto_completo(self.ctx)
        self.p = proyectos.proyecto(self.ctx, self.b)

    def test_cabecera(self):
        p = self.p
        self.assertEqual((p["id"], p["b"], p["n"], p["a"]), ("Proy-vault", "Proy-vault", "Proyecto Faro", "Cliente"))
        self.assertEqual((p["f"], p["repo"], p["hace"], p["deadline"]), ("Fase 2: Integraciones", "github.com/ejemplo/faro",
                                                                          "2026-11-03", "15/01/2027"))
        self.assertEqual((p["w"], p["sin_fases"]), (60, False))
        self.assertEqual((p["falta"], p["falta_fase"]), ("72 días", "20 días"))

    def test_fases_y_siguiente_hito(self):
        self.assertEqual(self.p["hitos"], [["Fase 1: MVP", "hecho"], ["Fase 2: Integraciones", "ahora"], ["Fase 3: Cierre", "próximo"]])
        self.assertEqual(self.p["fases"][0], {"n": "Fase 1: MVP", "e": "hecho", "pct": 100, "deadline": "04/10/2026", "horas": "120h / 110h"})

    def test_bloqueos_riesgos_y_decisiones(self):
        self.assertEqual(self.p["bloqueos"], ["Esperando credenciales del ERP", "Aclarar el alcance", "Otro punto"])
        self.assertEqual(self.p["riesgos"], ["Dependencia del entorno de pruebas"])
        self.assertEqual(self.p["adr"], ["DEC-01 · usar sqlite", "TEC-01 · arquitectura"])

    def test_bitacora_con_titulos_y_con_tabla(self):
        self.assertEqual(self.p["bitacora"], [{"fecha": "2026-11-03", "t": "Fase 2: Revisión de sprint"},
                                              {"fecha": "2026-10-20", "t": "Decisión sobre el mapa"},
                                              {"fecha": "2026-10-10", "t": "Arranque · Primera reunión"}])
        self.assertEqual(self.p["c"], "Fase 2: Revisión de sprint")

    def test_tareas_de_notas_y_del_status(self):
        t = {x["id"] + "/" + x["x"]: x for x in self.p["_tareas"]}
        self.assertEqual(t["T-001/Primera tarea"]["col"], "p")
        self.assertEqual(t["T-001/Primera tarea"]["riesgo"], "bajo")
        self.assertEqual((t["T-002/Segunda tarea"]["col"], t["T-002/Segunda tarea"]["motivo"]), ("e", "Falta el visto bueno"))
        self.assertEqual(t["T-003/Tercera tarea"]["col"], "b")
        self.assertEqual(t["T-004/Cuarta tarea"]["col"], "d")
        self.assertEqual(t["T-010/T-010 Preparar el piloto"]["col"], "p")
        self.assertTrue(t["T-010/T-010 Preparar el piloto"]["motivo"].endswith("Siguientes pasos"))
        self.assertEqual(t["STATUS/Cerrar el sprint"]["col"], "d")
        pendiente_usuario = t["Tú/Confirmar la fecha del piloto"]
        self.assertEqual((pendiente_usuario["col"], pendiente_usuario["motivo"]), ("e", "pendiente del usuario"))
        textos = [x["x"] for x in self.p["_tareas"]]
        self.assertFalse(any("Esperando respuesta" in x or "Cancelada" in x for x in textos))

    def test_las_abiertas_son_las_que_no_estan_hechas(self):
        self.assertEqual(self.p["tareas"], ["Tercera tarea", "Primera tarea", "Segunda tarea", "T-010 Preparar el piloto",
                                            "Confirmar la fecha del piloto"])


class TestSinPlantilla(unittest.TestCase):
    def test_status_libre(self):
        ctx = contexto_vacio(self, bovedas=("Libre-vault",))
        escribir(ctx.raiz, "Libre-vault/00_STATUS_CLIENTE.md", LIBRE)
        p = proyectos.proyecto(ctx, ctx.raiz / "Libre-vault")
        self.assertEqual((p["n"], p["sin_fases"], p["f"], p["w"], p["falta"]), ("Libre", True, "Estado actual", 0, "Sin fecha"))
        self.assertEqual(p["estado"], ["Cliente piloto en marcha", "Pendiente de contrato"])
        self.assertEqual((p["hace"], p["c"]), ("2026-11-02", "2026-11-02"))
        self.assertEqual(p["fases"], [])

    def test_sin_status_no_hay_proyecto(self):
        ctx = contexto_vacio(self)
        self.assertIsNone(proyectos.proyecto(ctx, ctx.raiz / "Proy-vault"))

    def test_proyecto_sin_carpeta_de_tareas(self):
        ctx = contexto_vacio(self)
        escribir(ctx.raiz, "Proy-vault/00_STATUS_CLIENTE.md", LIBRE)
        self.assertEqual(proyectos.proyecto(ctx, ctx.raiz / "Proy-vault")["_tareas"], [])


class TestTablaDeFases(unittest.TestCase):
    def test_porcentajes_raros(self):
        lineas = ["| **Fase X** | Eq | 🔄 | (33,5%) | 1h / 2h | 01/12/2026 |",
                  "| **Fase Y** |",
                  "| **Fase Z** | Eq | ⏳ | (1.2.3%) | | |",
                  "| Otra fila | Eq | ✅ | (10%) | | |"]
        fases = proyectos._fases_tabla(lineas)
        self.assertEqual([(f["n"], f["e"], f["pct"]) for f in fases], [("Fase X", "ahora", 33.5), ("Fase Y", "luego", 0), ("Fase Z", "luego", 0)])
        self.assertEqual(fases[0]["horas"], "1h / 2h")


class TestDashboard(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.b = proyecto_completo(self.ctx)

    def test_usa_las_fases_y_specs_del_lector(self):
        escribir(self.ctx.raiz, "_dashboard/dashboard.py", DASHBOARD)
        p = proyectos.proyecto(self.ctx, self.b)
        self.assertEqual([(f["n"], f["e"], f["pct"], f["horas"]) for f in p["fases"]],
                         [("Fase A", "ahora", 42, "10h / 20h"), ("Fase B", "próximo", 0, "0h / 30h")])
        self.assertEqual(p["w"], 42)
        self.assertEqual(p["specs"], [{"n": "SPEC-01", "fase": "F1", "aprobada": True, "hecho": 3, "total": 5},
                                      {"n": "SPEC-02", "fase": "F2", "aprobada": False, "hecho": 0, "total": 4}])

    def test_se_carga_una_sola_vez(self):
        escribir(self.ctx.raiz, "_dashboard/dashboard.py", DASHBOARD)
        primero = proyectos.dashboard(self.ctx)
        escribir(self.ctx.raiz, "_dashboard/dashboard.py", "def load(ruta):\n    return {}\n")
        self.assertIs(proyectos.dashboard(self.ctx), primero)

    def test_si_el_lector_falla_se_lee_la_tabla(self):
        for codigo in ("def load(ruta):\n    raise SystemExit(1)\n", "def load(ruta):\n    raise RuntimeError('x')\n",
                       "def load(ruta):\n    return 5\n"):
            with self.subTest(codigo=codigo):
                ctx = contexto_vacio(self)
                proyecto_completo(ctx)
                escribir(ctx.raiz, "_dashboard/dashboard.py", codigo)
                p = proyectos.proyecto(ctx, ctx.raiz / "Proy-vault")
                self.assertEqual([f["n"] for f in p["fases"]], ["Fase 1: MVP", "Fase 2: Integraciones", "Fase 3: Cierre"])
                self.assertEqual(p["specs"], [])

    def test_un_lector_roto_no_impide_arrancar(self):
        escribir(self.ctx.raiz, "_dashboard/dashboard.py", "def load(:\n")
        self.assertIsNone(proyectos.dashboard(self.ctx))
        self.assertEqual(proyectos.proyecto(self.ctx, self.b)["w"], 60)

    def test_sin_lector(self):
        self.assertIsNone(proyectos.dashboard(self.ctx))


class TestDias(unittest.TestCase):
    def test_dias_hasta(self):
        ctx = contexto_vacio(self)
        self.assertEqual(proyectos.dias_hasta(ctx, None), "Sin fecha")
        self.assertEqual(proyectos.dias_hasta(ctx, date(2026, 11, 4)), "Hoy")
        self.assertEqual(proyectos.dias_hasta(ctx, date(2026, 11, 9)), "5 días")
        self.assertEqual(proyectos.dias_hasta(ctx, date(2026, 11, 1)), "Hace 3 días")


if __name__ == "__main__":
    unittest.main()
