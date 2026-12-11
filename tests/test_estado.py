"""estado(): cómo se juntan proyectos, casillas, calendario, bandeja y conocimiento, más la caché, el resumen y el diagnóstico.

La paridad exacta con el monolito sobre la demo la vigila test_golden; aquí se comprueba cada regla por separado.
"""
import json
import os
import shutil
import sys
import threading
import time
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

import bishop.estado as modulo
from bishop import __version__, decidir, registro

from .ayuda import HOY, contexto_demo, contexto_vacio, escribir, instantanea

STATUS = """# Panel de control: Proyecto Faro

**Tipo:** Cliente · Logística
**Última actualización:** 2026-11-03
**📅 DEADLINE FINAL DEL PROYECTO:** 15/01/2027
**Fase Activa Actual:** 🔄 Fase 2: Integraciones

| Fase / Módulo | Responsable | Estado | Progreso | Horas | Deadline |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Fase 1: MVP** | Equipo | ✅ | ▓▓▓▓▓▓▓▓▓▓ (100%) | 120h / 110h | 04/10/2026 |
| **Fase 2: Integraciones** | Equipo | 🔄 | ▓▓▓▓▓▓░░░░ (60%) | 95h / 160h | 24/11/2026 |

#### 🛑 3. Bloqueos Actuales
* Esperando credenciales del ERP

#### ✅ 6. Siguientes pasos
- [ ] T-010 Preparar el piloto
- [x] Cerrar el sprint
"""

LIBRE = """# Software Factory

Actualizado: 2026-11-02

## Estado actual
- Cliente piloto en marcha

## Siguientes pasos
- Cerrar el alcance
"""

NOTA = """# Semana

- [ ] Llamar a Ana 📅 2026-11-03
- [ ] Enviar informe 📅 2026-11-04 #voz
- [ ] Preparar demo 📅 2026-11-10
- [x] Pagar tasa 📅 2026-11-01 ✅ 2026-11-02
- [ ] Fecha imposible 📅 2026-13-45
- [ ] Sin fecha
"""

BITACORA = """# Bitácora

## [2026-11-03] - Revisión de sprint
* Se acepta el cambio.

## [2026-10-01] - Arranque
"""

ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20261105T093000
SUMMARY:Reunión con Ana
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20261124
SUMMARY:Entrega\\, fase 2
END:VEVENT
END:VCALENDAR
"""

CORREOS = {"no_leidos": 12, "correos": [
    {"de": "Ana", "asunto": "Contrato", "fecha": "2026-11-03", "hora": "09:10"},
    {"de": "Luis", "asunto": "Factura", "fecha": "2026-11-02", "hora": "18:00"}]}

VERDE, APAGADO, ROJO = "var(--ok)", "var(--mu)", "var(--bad)"


def fechar(ruta, dia):
    """Fecha de modificación: el mediodía (hora local) de ese día, para que mdate() no dependa de cuándo se ejecute la prueba."""
    t = datetime(dia.year, dia.month, dia.day, 12).timestamp()
    os.utime(str(ruta), (t, t))
    return ruta


def proyecto(ctx):
    b = ctx.raiz / "Proy-vault"
    fechar(escribir(b, "00_STATUS_CLIENTE.md", STATUS), HOY - timedelta(days=1))
    escribir(b, "factoria/tasks/pending/T-001-uno.md", "---\nid: T-001\ntitulo: Primera tarea\n---\n")
    escribir(b, "factoria/tasks/pending/T-002-dos.md",
             "---\nid: T-002\ntitulo: Segunda tarea\nen_espera: true\nen_espera_motivo: Falta el visto bueno\n---\n")
    escribir(b, "factoria/tasks/blocked/T-003-tres.md", "---\nid: T-003\ntitulo: Tercera tarea\n---\n")
    fechar(escribir(b, "factoria/tasks/done/T-004-cuatro.md", "---\nid: T-004\ntitulo: Cuarta tarea\n---\n"), HOY - timedelta(days=2))
    return b


def conocimiento(ctx):
    kb = ctx.raiz / "Kb-vault"
    escribir(kb, "raw/inbox/idea.md", "---\nfecha: 2026-11-04\n---\n# Idea suelta\n\ntexto\n")
    escribir(kb, "raw/inbox/vieja.md", "---\nfecha: 2026-10-01\n---\n# Captura vieja\n")
    escribir(kb, "raw/web/compilada.md", "# Ya compilada\n")
    escribir(kb, "wiki/conceptos/a.md", "---\nfecha: 2026-11-03\nestado: vigente\nfuentes: [raw/web/compilada.md]\n---\n# Nota A\n")
    escribir(kb, "wiki/conceptos/b.md", "---\nfecha: 2026-10-27\n---\n# Nota B\n")
    escribir(kb, "wiki/decisiones/c.md", "---\nfecha: 2026-10-28\n---\n# Nota C\n")
    escribir(kb, "log.md", "# Log\n\n2026-11-03 · Compilación de 3 notas\n2026-10-01 · Compilación antigua\n")
    return kb


class TestTareas(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.b = proyecto(self.ctx)

    def tareas(self):
        return modulo.estado(self.ctx)["tareas"]

    def por_texto(self):
        return {t["x"]: t for t in self.tareas()}

    def test_las_tareas_de_la_factoria_y_del_status_van_a_su_columna_en_orden(self):
        self.assertEqual([(t["col"], t["x"]) for t in self.tareas()],
                         [("b", "Tercera tarea"), ("p", "Primera tarea"), ("e", "Segunda tarea"), ("d", "Cuarta tarea"),
                          ("p", "T-010 Preparar el piloto"), ("d", "Cerrar el sprint")])

    def test_cada_tarea_lleva_su_proyecto_su_area_y_el_texto_de_la_tarjeta(self):
        t = self.por_texto()
        self.assertEqual({(x["p"], x["a"]) for x in t.values()}, {("Proyecto Faro", "Cliente")})
        self.assertEqual(t["Primera tarea"]["d"], "T-001")
        self.assertEqual(t["Segunda tarea"]["d"], "T-002 · Falta el visto bueno")
        self.assertRegex(t["T-010 Preparar el piloto"]["d"], r"^T-010 · .*Siguientes pasos$")

    def test_las_hechas_de_hace_mas_de_siete_dias_no_salen(self):
        fechar(escribir(self.b, "factoria/tasks/done/T-005-justa.md", "---\nid: T-005\ntitulo: Justo siete días\n---\n"),
               HOY - timedelta(days=7))
        fechar(escribir(self.b, "factoria/tasks/done/T-006-vieja.md", "---\nid: T-006\ntitulo: Hace ocho días\n---\n"),
               HOY - timedelta(days=8))
        hechas = [t["x"] for t in self.tareas() if t["col"] == "d"]
        self.assertEqual(sorted(hechas), ["Cerrar el sprint", "Cuarta tarea", "Justo siete días"])

    def test_las_casillas_hechas_del_status_caducan_con_su_fichero(self):
        fechar(self.b / "00_STATUS_CLIENTE.md", HOY - timedelta(days=30))
        t = self.por_texto()
        self.assertNotIn("Cerrar el sprint", t)
        self.assertIn("T-010 Preparar el piloto", t)

    def test_lo_que_sigue_abierto_no_caduca(self):
        for ruta in ("pending/T-001-uno.md", "pending/T-002-dos.md", "blocked/T-003-tres.md"):
            fechar(self.b / "factoria" / "tasks" / ruta, HOY - timedelta(days=400))
        self.assertEqual([t["x"] for t in self.tareas() if t["col"] in ("b", "p", "e")],
                         ["Tercera tarea", "Primera tarea", "Segunda tarea", "T-010 Preparar el piloto"])

    def test_las_casillas_con_fecha_se_reparten_por_vencimiento(self):
        escribir(self.b, "notas/semana.md", NOTA)
        t = self.por_texto()
        self.assertEqual({x: t[x]["col"] for x in ("Llamar a Ana", "Enviar informe", "Preparar demo", "Pagar tasa")},
                         {"Llamar a Ana": "v", "Enviar informe": "v", "Preparar demo": "p", "Pagar tasa": "d"})
        self.assertNotIn("Fecha imposible", t)
        self.assertNotIn("Sin fecha", t)

    def test_la_tarjeta_de_una_casilla(self):
        escribir(self.b, "notas/semana.md", NOTA)
        c = self.por_texto()["Enviar informe"]
        self.assertEqual((c["d"], c["a"], c["p"], c["voz"], c["nota"], c["due"], c["hecha"]),
                         ("04/11", "casilla", "semana", True, False, "2026-11-04", False))
        self.assertEqual((c["archivo"], c["linea"]), ("Proy-vault/notas/semana.md", 3))

    def test_las_casillas_van_despues_de_las_tareas_de_los_proyectos(self):
        escribir(self.b, "notas/semana.md", NOTA)
        self.assertEqual([t["a"] for t in self.tareas()], ["Cliente"] * 6 + ["casilla"] * 4)

    def test_las_casillas_se_leen_tambien_de_bovedas_sin_proyecto(self):
        ctx = contexto_vacio(self, bovedas=("Libre-vault",))
        escribir(ctx.raiz / "Libre-vault", "diario.md", "- [ ] Comprar pan 📅 2026-11-04\n")
        e = modulo.estado(ctx)
        self.assertEqual([(t["x"], t["col"]) for t in e["tareas"]], [("Comprar pan", "v")])
        self.assertEqual(e["proyectos"], [])

    def test_la_boveda_de_conocimiento_no_aporta_casillas_si_no_esta_en_bovedas(self):
        escribir(self.ctx.raiz / "Kb-vault", "wiki/a.md", "- [ ] Algo 📅 2026-11-04\n")
        self.assertNotIn("Algo", self.por_texto())

    def test_las_bovedas_que_no_existen_se_saltan(self):
        self.ctx.conf["bovedas"].append("Falta-vault")
        e = modulo.estado(self.ctx)
        self.assertEqual(e["fuentes"]["bovedas"], ["Proy-vault"])
        self.assertEqual(len(e["proyectos"]), 1)


class TestEventos(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.base = self.ctx.raiz.parent
        proyecto(self.ctx)
        escribir(self.ctx.raiz / "Proy-vault", "notas/semana.md", NOTA)

    def eventos(self):
        return modulo.estado(self.ctx)["eventos"]

    def con_calendario(self):
        ics = escribir(self.base, "calendario.ics", ICS, fin="\r\n")
        self.ctx.conf["calendario"] = {"activo": True, "ics": str(ics), "dias": 45}

    def test_sin_calendario_quedan_las_fases_y_las_casillas(self):
        self.assertEqual(self.eventos(), {
            "2026-10-04": [["Proyecto Faro · fin de Fase 1: MVP", "todo el día", "trabajo"]],
            "2026-11-24": [["Proyecto Faro · fin de Fase 2: Integraciones", "todo el día", "trabajo"]],
            "2026-11-03": [["Llamar a Ana", "tarea", "estudio"]],
            "2026-11-04": [["Enviar informe", "tarea", "estudio"]],
            "2026-11-10": [["Preparar demo", "tarea", "estudio"]]})

    def test_las_casillas_hechas_no_son_eventos(self):
        self.assertNotIn("2026-11-01", self.eventos())

    def test_el_calendario_se_junta_con_lo_demas_y_va_primero_cada_dia(self):
        self.con_calendario()
        ev = self.eventos()
        self.assertEqual(ev["2026-11-05"], [["Reunión con Ana", "09:30", "personal"]])
        self.assertEqual(ev["2026-11-24"], [["Entrega, fase 2", "todo el día", "personal"],
                                            ["Proyecto Faro · fin de Fase 2: Integraciones", "todo el día", "trabajo"]])

    def test_un_calendario_roto_no_tumba_el_estado(self):
        self.ctx.conf["calendario"] = {"activo": True, "ics": str(self.base / "no-existe.ics"), "dias": 45}
        e = modulo.estado(self.ctx)
        self.assertIn("2026-11-24", e["eventos"])
        self.assertIsInstance(e["fuentes"]["calendario"], str)
        self.assertNotEqual(e["fuentes"]["calendario"], "sin configurar")


class TestBandeja(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.base = self.ctx.raiz.parent

    def bandeja(self):
        return modulo.estado(self.ctx)["bandeja"]

    def correos(self, correos, no_leidos=None):
        f = escribir(self.base, "correos.json", json.dumps({"no_leidos": no_leidos or len(correos), "correos": correos}))
        self.ctx.conf["gmail"] = {"activo": True, "archivo": str(f)}

    def test_junta_correo_capturas_y_propuestas_y_ordena_por_fecha(self):
        conocimiento(self.ctx)
        escribir(self.ctx.raiz / "Proy-vault", "_para_conocimiento/aprendizaje.md", "---\nfecha: 2026-11-01\n---\n# Aprendizaje del piloto\n")
        self.correos(CORREOS["correos"], 12)
        self.assertEqual(self.bandeja(), [
            ["raw/inbox", "#9DB4FF", "Idea suelta", "2026-11-04"],
            ["Gmail", "#E8735A", "Ana: Contrato", "2026-11-03"],
            ["Gmail", "#E8735A", "Luis: Factura", "2026-11-02"],
            ["Proy → conocimiento", "#B894E0", "Aprendizaje del piloto", "2026-11-01"],
            ["raw/inbox", "#9DB4FF", "Captura vieja", "2026-10-01"]])

    def test_vacia_si_no_hay_nada(self):
        self.assertEqual(self.bandeja(), [])

    def test_lo_ya_compilado_no_esta_en_la_bandeja(self):
        conocimiento(self.ctx)
        self.assertNotIn("Ya compilada", [x[2] for x in self.bandeja()])

    def test_cada_origen_aporta_como_mucho_ocho_y_la_bandeja_doce(self):
        kb = self.ctx.raiz / "Kb-vault"
        for i in range(10):
            escribir(kb, "raw/inbox/captura-%02d.md" % i, "---\nfecha: 2026-11-02\n---\n# Captura %02d\n" % i)
        self.correos([{"de": "Ana", "asunto": "Asunto %d" % i, "fecha": "2026-11-03"} for i in range(10)])
        b = self.bandeja()
        self.assertEqual(len(b), 12)
        self.assertEqual([x[0] for x in b].count("Gmail"), 8)
        self.assertEqual([x[0] for x in b].count("raw/inbox"), 4)
        self.assertEqual([x[0] for x in b[:8]], ["Gmail"] * 8)

    def test_el_correo_completo_va_en_su_propia_clave(self):
        self.correos(CORREOS["correos"], 12)
        self.assertEqual(modulo.estado(self.ctx)["correo"],
                         {"ok": True, "no_leidos": 12, "motivo": "", "correos": CORREOS["correos"]})

    def test_la_clave_correo_no_se_limita_a_los_ocho_de_la_bandeja(self):
        self.correos([{"de": "Ana", "asunto": "Asunto %d" % i, "fecha": "2026-11-03"} for i in range(10)])
        e = modulo.estado(self.ctx)
        self.assertEqual((len(e["correo"]["correos"]), len(e["bandeja"])), (10, 8))

    def test_correo_sin_configurar_o_roto_no_da_correos_y_explica_por_que(self):
        self.assertEqual(modulo.estado(self.ctx)["correo"], {"ok": False, "no_leidos": 0, "motivo": "sin configurar", "correos": []})
        self.ctx.conf["gmail"] = {"activo": True, "archivo": str(self.base / "no-existe.json")}
        c = modulo.estado(self.ctx)["correo"]
        self.assertEqual((c["ok"], c["no_leidos"], c["correos"]), (False, 0, []))
        self.assertIn("no-existe.json", c["motivo"])


class TestConocimiento(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        conocimiento(self.ctx)

    def estado(self):
        return modulo.estado(self.ctx)

    def test_el_embudo_cuenta_capturas_pendientes_notas_y_compilaciones(self):
        self.assertEqual(self.estado()["conocimiento"]["embudo"], [
            ["Captado", 3, "ficheros en raw/"], ["Por compilar", 2, "sin nota en el wiki"],
            ["En el wiki", 3, "notas compiladas"], ["Compilaciones", 2, "entradas en log.md"]])

    def test_los_grupos_van_primero_lo_pendiente_y_despues_el_wiki_del_mayor_al_menor(self):
        g = self.estado()["conocimiento"]["grupos"]
        self.assertEqual([(x["t"], x["b"]) for x in g], [("Por compilar (raw)", "Kb-vault"), ("Conceptos", "Kb-vault/wiki"),
                                                          ("Decisiones", "Kb-vault/wiki")])
        self.assertEqual(g[0]["items"], [["Idea suelta", "inbox", "2026-11-04", 0, "Kb-vault/raw/inbox/idea.md"],
                                         ["Captura vieja", "inbox", "2026-10-01", 0, "Kb-vault/raw/inbox/vieja.md"]])
        self.assertEqual(g[1]["items"], [["Nota A", "vigente", "2026-11-03", 1, "Kb-vault/wiki/conceptos/a.md"],
                                         ["Nota B", "wiki", "2026-10-27", 1, "Kb-vault/wiki/conceptos/b.md"]])
        self.assertEqual(g[2]["items"], [["Nota C", "wiki", "2026-10-28", 1, "Kb-vault/wiki/decisiones/c.md"]])

    def test_sin_nada_pendiente_no_hay_grupo_de_pendientes(self):
        shutil.rmtree(str(self.ctx.raiz / "Kb-vault" / "raw" / "inbox"))
        g = self.estado()["conocimiento"]["grupos"]
        self.assertEqual([x["t"] for x in g], ["Conceptos", "Decisiones"])

    def test_el_grupo_de_pendientes_los_lista_todos(self):
        for i in range(35):
            escribir(self.ctx.raiz / "Kb-vault", "raw/lote/n-%02d.md" % i, "# Nota %02d\n" % i)
        c = self.estado()["conocimiento"]
        self.assertEqual(len(c["grupos"][0]["items"]), 37)
        self.assertEqual(len(c["pendientes"]), 37)
        self.assertEqual(c["embudo"][1][1], 37)

    def test_ultima_compilacion_y_boveda(self):
        c = self.estado()["conocimiento"]
        self.assertEqual((c["ultima"], c["boveda"]), ("2026-11-03", "Kb-vault"))
        self.assertEqual([x["archivo"] for x in c["pendientes"]], ["Kb-vault/raw/inbox/idea.md", "Kb-vault/raw/inbox/vieja.md"])

    def test_sin_la_boveda_de_conocimiento_todo_queda_a_cero(self):
        shutil.rmtree(str(self.ctx.raiz / "Kb-vault"))
        c = self.estado()["conocimiento"]
        self.assertEqual((c["grupos"], c["pendientes"], c["ultima"], c["boveda"], c["puede_compilar"]), ([], [], "", "", False))
        self.assertEqual([x[1] for x in c["embudo"]], [0, 0, 0, 0])

    def test_una_nota_descartada_deja_de_estar_pendiente(self):
        registro.apuntar(self.ctx, accion="raw_descartado", archivo="Kb-vault/raw/inbox/idea.md")
        self.assertEqual([x["archivo"] for x in self.estado()["conocimiento"]["pendientes"]], ["Kb-vault/raw/inbox/vieja.md"])

    def test_la_biblia_junta_los_prompts_del_wiki_y_los_de_cada_boveda(self):
        escribir(self.ctx.raiz / "Kb-vault", "raw/web/2026-10-01-biblia-de-prompts.md",
                 "# Biblia\n\n### GEN-1 · Resumir\n\n```\nResume en tres líneas.\n```\n")
        escribir(self.ctx.raiz / "Proy-vault", "prompts/revision.md", "# Prompt: Revisión de spec\n\nRevisa la spec y lista dudas.\n")
        self.assertEqual(self.estado()["biblia"], [["GEN-1", "Resumir", "Resume en tres líneas."],
                                                   ["PROY", "Revisión de spec", "Revisa la spec y lista dudas."]])


class TestSemana(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        proyecto(self.ctx)
        conocimiento(self.ctx)
        escribir(self.ctx.raiz / "Proy-vault", "factoria/BITACORA.md", BITACORA)

    def semana(self):
        return modulo.estado(self.ctx)["semana"]

    def test_titulo(self):
        self.assertEqual(self.semana()["titulo"], "Semana 45 · desde el 02/11")

    def test_los_indicadores_cuentan_solo_los_ultimos_siete_dias(self):
        self.assertEqual(self.semana()["kpis"], [["Tareas cerradas", "2", "últimos 7 días"], ["Wiki", "+2", "notas nuevas"],
                                                 ["Raw", "+1", "capturas nuevas"], ["Bitácora", "1", "entradas de proyecto"]])

    def test_cerrado_atascado_y_aprendido(self):
        s = self.semana()
        self.assertEqual(s["cerrado"], ["Cuarta tarea", "Cerrar el sprint", "Revisión de sprint"])
        self.assertEqual(s["atascado"], ["Tercera tarea (Proyecto Faro)", "Segunda tarea (Proyecto Faro)", "Esperando credenciales del ERP"])
        self.assertEqual(s["aprendido"], ["Nota A", "Nota C", "Compilación de 3 notas"])

    def test_sin_actividad_hay_frases_de_relleno(self):
        s = modulo.estado(contexto_vacio(self))["semana"]
        self.assertEqual((s["cerrado"], s["atascado"], s["aprendido"]),
                         (["Nada cerrado todavía esta semana"], ["Nada atascado"], ["Sin notas nuevas en el wiki"]))
        self.assertEqual([k[1] for k in s["kpis"]], ["0", "+0", "+0", "0"])

    def test_el_mapa_de_constancia_tiene_16_semanas(self):
        self.assertEqual(len(self.semana()["heat"]), 112)


class TestInicio(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.b = proyecto(self.ctx)
        conocimiento(self.ctx)
        escribir(self.b, "notas/semana.md", NOTA)
        escribir(self.b, "revisar/2026-11-03-alcance.md", "# Alcance\n\n- Confirmar el alcance del piloto\n")

    def inicio(self):
        return modulo.estado(self.ctx)["inicio"]

    def test_areas_una_por_proyecto_y_la_del_conocimiento(self):
        self.assertEqual(self.inicio()["areas"], [
            ["Proyecto Faro", "CLIENTE", [["60 %", "fase activa"], ["4", "tareas abiertas"], ["72 días", "hasta la fecha límite"]]],
            ["Conocimiento", "BÓVEDA", [["3", "notas en el wiki"], ["2", "por compilar"], ["1", "compilaciones 7 días"]]]])

    def test_un_proyecto_sin_fases_no_muestra_porcentaje(self):
        ctx = contexto_vacio(self, bovedas=("Libre-vault",))
        escribir(ctx.raiz / "Libre-vault", "00_STATUS_CLIENTE.md", LIBRE)
        self.assertEqual(modulo.estado(ctx)["inicio"]["areas"][0],
                         ["Libre", "PROYECTO", [["—", "fase activa"], ["0", "tareas abiertas"], ["Sin fecha", "hasta la fecha límite"]]])

    def test_embudo_y_resumen(self):
        i = self.inicio()
        self.assertEqual(i["embudo"], [["Correo sin leer", "—", "Gmail sin conectar"], ["Raw por compilar", 2, "bóveda conocimiento"],
                                       ["Te toca decidir", 1, "revisar/ y propuestas"], ["Bloqueadas", 2, "tareas de la factoría"]])
        self.assertEqual(i["resumen"], "2 vencidas · 1 por decidir")

    def test_con_correo_conectado_se_ve_cuantos_hay_sin_leer(self):
        f = escribir(self.ctx.raiz.parent, "correos.json", json.dumps(CORREOS))
        self.ctx.conf["gmail"] = {"activo": True, "archivo": str(f)}
        self.assertEqual(self.inicio()["embudo"][0], ["Correo sin leer", 12, "Gmail"])

    def test_lo_decidido_sale_de_la_cola_y_queda_en_las_ordenes(self):
        e = modulo.estado(self.ctx)
        self.assertEqual([d["id"] for d in e["decidir"]], ["Proy-vault/revisar/2026-11-03-alcance.md"])
        decidir.decidir(self.ctx, "Proy-vault/revisar/2026-11-03-alcance.md", True)
        e = modulo.estado(self.ctx)
        self.assertEqual(e["decidir"], [])
        self.assertEqual(e["ia"]["ordenes"][0]["x"], "Aprobado: 2026-11-03-alcance")
        self.assertEqual(e["inicio"]["resumen"], "2 vencidas · 0 por decidir")


class TestMotores(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.base = self.ctx.raiz.parent
        proyecto(self.ctx)

    def ia(self, modelos=None, claude=None):
        with mock.patch.object(modulo, "ollama_ok", return_value=modelos), mock.patch.object(modulo, "claude_cmd", return_value=claude):
            return modulo.estado(self.ctx)

    def motores(self, **kw):
        return {m[0]: m for m in self.ia(**kw)["ia"]["motores"]}

    def test_instalacion_sin_nada_conectado(self):
        e = self.ia()
        self.assertEqual(e["ia"]["motores"], [
            ["Ollama", "apagado", "http://localhost:11434", ROJO], ["Claude", "sin puente", "claude -p en local", APAGADO],
            ["Gmail", "no", "sin configurar", APAGADO], ["Calendario", "no", "sin configurar", APAGADO],
            ["Bóvedas", "1", "Proy-vault", VERDE]])
        self.assertEqual(e["fuentes"], {"bovedas": ["Proy-vault"], "gmail": "sin configurar", "calendario": "sin configurar",
                                        "ollama": False, "claude": False})

    def test_ollama_con_modelos(self):
        e = self.ia(modelos=["qwen2.5:7b", "llama3"])
        self.assertEqual(e["ia"]["motores"][0], ["Ollama", "qwen2.5:7b", "2 modelos", VERDE])
        self.assertIs(e["fuentes"]["ollama"], True)

    def test_claude_listo_solo_si_esta_activo_y_se_encuentra(self):
        self.ctx.conf["claude"]["activo"] = True
        self.assertEqual(self.motores(claude=["claude"])["Claude"], ["Claude", "listo", "claude -p en local", VERDE])
        self.assertEqual(self.motores(claude=None)["Claude"], ["Claude", "no encuentro claude", "claude -p en local", APAGADO])
        self.ctx.conf["claude"]["activo"] = False
        self.assertEqual(self.motores(claude=["claude"])["Claude"], ["Claude", "sin puente", "claude -p en local", APAGADO])

    def test_se_puede_compilar_con_claude_y_bóveda(self):
        self.ctx.conf["claude"]["activo"] = True
        self.assertIs(self.ia(claude=["claude"])["conocimiento"]["puede_compilar"], True)
        self.assertIs(self.ia(claude=None)["conocimiento"]["puede_compilar"], False)
        shutil.rmtree(str(self.ctx.raiz / "Kb-vault"))
        self.assertIs(self.ia(claude=["claude"])["conocimiento"]["puede_compilar"], False)

    def test_correo_y_calendario_conectados(self):
        self.ctx.conf["gmail"] = {"activo": True, "archivo": str(escribir(self.base, "correos.json", json.dumps(CORREOS)))}
        self.ctx.conf["calendario"] = {"activo": True, "ics": str(escribir(self.base, "c.ics", ICS)), "dias": 45}
        e = self.ia()
        m = {x[0]: x for x in e["ia"]["motores"]}
        self.assertEqual(m["Gmail"], ["Gmail", "conectado", "12 sin leer", VERDE])
        self.assertEqual(m["Calendario"], ["Calendario", "conectado", "2 eventos", VERDE])
        self.assertEqual((e["fuentes"]["gmail"], e["fuentes"]["calendario"]), (True, True))

    def test_correo_que_falla_muestra_el_motivo(self):
        self.ctx.conf["gmail"] = {"activo": True, "archivo": str(self.base / "no-existe.json")}
        e = self.ia()
        gmail = {x[0]: x for x in e["ia"]["motores"]}["Gmail"]
        self.assertEqual((gmail[1], gmail[3]), ("no", APAGADO))
        self.assertIn("no-existe.json", gmail[2])
        self.assertEqual(e["fuentes"]["gmail"], gmail[2])

    def test_las_bovedas_que_faltan_no_se_cuentan(self):
        self.ctx.conf["bovedas"].append("Falta-vault")
        self.assertEqual(self.motores()["Bóvedas"], ["Bóvedas", "1", "Proy-vault", VERDE])


class TestPipelineYOrdenes(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.b = proyecto(self.ctx)
        conocimiento(self.ctx)
        escribir(self.b, "notas/semana.md", NOTA)
        escribir(self.b, "revisar/2026-11-03-alcance.md", "# Alcance\n")

    def ia(self):
        return modulo.estado(self.ctx)["ia"]

    def test_el_pipeline_cuenta_solo_tareas_de_notas_y_las_casillas_no_entran(self):
        self.assertEqual(self.ia()["pipe"], [["Pendiente", "2"], ["En espera", "1"], ["Bloqueada", "1"], ["Hecha · 7 días", "2"],
                                             ["Por decidir", "1"]])

    def test_los_flujos_son_el_log_de_compilaciones_y_se_cortan_a_seis_y_a_70_letras(self):
        escribir(self.ctx.raiz / "Kb-vault", "log.md", "".join("2026-11-0%d · %s\n" % (i, "x" * 100) for i in range(1, 9)))
        f = self.ia()["flujos"]
        self.assertEqual(len(f), 6)
        self.assertEqual(f[0], ["2026-11-08", "x" * 70, "log", VERDE])

    def test_sin_log_no_hay_flujos(self):
        os.remove(str(self.ctx.raiz / "Kb-vault" / "log.md"))
        self.assertEqual(self.ia()["flujos"], [])

    def test_las_ordenes_son_las_ultimas_ocho_con_la_mas_reciente_primero(self):
        for i in range(10):
            registro.apuntar(self.ctx, accion="casilla", hecha=True, texto="Tarea %d" % i)
        self.assertEqual([o["x"] for o in self.ia()["ordenes"]], ["Hecha: Tarea %d" % i for i in range(9, 1, -1)])

    def test_sin_registro_no_hay_ordenes(self):
        self.assertEqual(self.ia()["ordenes"], [])


class TestOrden(unittest.TestCase):
    def orden(self, **r):
        r.setdefault("cuando", "2026-11-04T09:30:15")
        return modulo._orden(r)

    def test_decisiones(self):
        self.assertEqual(self.orden(accion="decision", aprobado=True, id="Proy-vault/revisar/2026-11-02-pendientes.md",
                                    resultado="registrado"),
                         {"t": "09:30", "x": "Aprobado: 2026-11-02-pendientes", "r": "registrado"})
        self.assertEqual(self.orden(accion="decision", aprobado=False, id="Proy-vault/revisar/a.md")["x"], "Rechazado: a")

    def test_una_decision_sin_id_no_rompe(self):
        self.assertEqual(self.orden(accion="decision", aprobado=True)["x"], "Aprobado: ")

    def test_notas_y_capturas(self):
        self.assertEqual(self.orden(accion="raw_descartado", archivo="Kb-vault/raw/inbox/a.md"),
                         {"t": "09:30", "x": "Descartada del wiki: a", "r": "Kb-vault/raw/inbox/a.md"})
        self.assertEqual(self.orden(accion="nota_editada", archivo="Kb-vault/wiki/conceptos/idea.md")["x"], "Nota editada: idea")

    def test_compilacion(self):
        self.assertEqual(self.orden(accion="compilacion", estado="hecho", fuentes=["a", "b"], resultado="6 → 4 por compilar"),
                         {"t": "09:30", "x": "Compilación (hecho): 2 fuentes", "r": "6 → 4 por compilar"})
        self.assertEqual(self.orden(accion="compilacion", estado="error")["x"], "Compilación (error): 0 fuentes")

    def test_casillas(self):
        self.assertEqual(self.orden(accion="casilla", hecha=True, texto="Pagar tasa")["x"], "Hecha: Pagar tasa")
        self.assertEqual(self.orden(accion="casilla", hecha=False, texto="Pagar tasa")["x"], "Reabierta: Pagar tasa")

    def test_sin_fecha_la_hora_queda_vacia(self):
        self.assertEqual(modulo._orden({"accion": "casilla", "hecha": True, "texto": "x"})["t"], "")


class TestActividad(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.b = self.ctx.raiz / "Proy-vault"
        self.inicio = HOY - timedelta(days=HOY.weekday() + 105)          # lunes de hace 15 semanas

    def nota(self, dia, nombre="nota.md"):
        return fechar(escribir(self.b, nombre, "# x\n"), dia)

    def heat(self, *bovedas):
        return modulo._actividad(self.ctx, list(bovedas) or [self.b], HOY)

    def pos(self, dia):
        return (dia - self.inicio).days

    def test_son_dieciseis_semanas_y_sin_actividad_todo_es_cero(self):
        h = self.heat()
        self.assertEqual((len(h), set(h)), (112, {0}))

    def test_la_ultima_semana_es_la_actual(self):
        self.nota(HOY)
        h = self.heat()
        self.assertEqual(self.pos(HOY), 107)
        self.assertEqual(h[107], 1)
        self.assertEqual(sum(h), 1)

    def test_la_ventana_empieza_el_lunes_de_hace_quince_semanas(self):
        self.nota(self.inicio)
        h = self.heat()
        self.assertEqual((h[0], sum(h)), (1, 1))

    def test_lo_anterior_a_la_ventana_no_se_ve(self):
        self.nota(self.inicio - timedelta(days=1))
        self.assertEqual(sum(self.heat()), 0)

    def test_los_dias_futuros_valen_cero(self):
        self.nota(HOY + timedelta(days=1))
        self.assertEqual(sum(self.heat()), 0)

    def test_el_nivel_depende_de_cuantas_notas_se_tocan_ese_dia(self):
        casos = [(1, 1), (2, 2), (4, 2), (5, 3), (9, 3), (10, 4), (15, 4)]
        for i, (n, _) in enumerate(casos):
            for k in range(n):
                self.nota(HOY - timedelta(days=i), "dia%d-%d.md" % (i, k))
        h = self.heat()
        self.assertEqual([h[self.pos(HOY - timedelta(days=i))] for i in range(len(casos))], [nivel for _, nivel in casos])

    def test_solo_cuentan_los_markdown_y_no_las_carpetas_ocultas(self):
        fechar(escribir(self.b, ".obsidian/workspace.md", "x"), HOY)
        fechar(escribir(self.b, "foto.png", "x"), HOY)
        fechar(escribir(self.b, "datos.txt", "x"), HOY)
        self.assertEqual(sum(self.heat()), 0)

    def test_suma_todas_las_bovedas(self):
        otra = self.ctx.raiz / "Kb-vault"
        self.nota(HOY)
        fechar(escribir(otra, "nota.md", "# y\n"), HOY)
        self.assertEqual(self.heat(self.b, otra)[self.pos(HOY)], 2)


class TestCache(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.reloj = [1000.0]
        self.llamadas = []

        def falso(ctx):
            self.llamadas.append(ctx)
            return {"n": len(self.llamadas)}

        self.estado = mock.patch.object(modulo, "estado", side_effect=falso).start()
        mock.patch.object(modulo, "time", SimpleNamespace(time=lambda: self.reloj[0])).start()
        self.addCleanup(mock.patch.stopall)

    def test_dentro_de_los_veinte_segundos_no_se_recalcula(self):
        a = modulo.estado_cache(self.ctx)
        self.reloj[0] += modulo.CACHE_SEGUNDOS
        self.assertIs(modulo.estado_cache(self.ctx), a)
        self.assertEqual(len(self.llamadas), 1)

    def test_pasado_el_plazo_se_recalcula(self):
        modulo.estado_cache(self.ctx)
        self.reloj[0] += modulo.CACHE_SEGUNDOS + 0.5
        self.assertEqual(modulo.estado_cache(self.ctx), {"n": 2})

    def test_forzar_recalcula_y_renueva_el_plazo(self):
        modulo.estado_cache(self.ctx)
        self.reloj[0] += 15
        self.assertEqual(modulo.estado_cache(self.ctx, forzar=True), {"n": 2})
        self.reloj[0] += 15
        self.assertEqual(modulo.estado_cache(self.ctx), {"n": 2})

    def test_invalidar_obliga_a_recalcular(self):
        modulo.estado_cache(self.ctx)
        self.ctx.invalidar()
        self.assertEqual(modulo.estado_cache(self.ctx), {"n": 2})

    def test_la_cache_es_de_cada_contexto(self):
        otro = contexto_vacio(self)
        modulo.estado_cache(self.ctx)
        modulo.estado_cache(otro)
        self.assertEqual(self.llamadas, [self.ctx, otro])

    def test_un_fallo_no_deja_la_cache_a_medias_ni_el_candado_cogido(self):
        self.estado.side_effect = [OSError("disco"), {"n": 7}]
        with self.assertRaises(OSError):
            modulo.estado_cache(self.ctx)
        self.assertEqual(modulo.estado_cache(self.ctx), {"n": 7})

    def test_peticiones_simultaneas_calculan_una_sola_vez(self):
        def lento(ctx):
            self.llamadas.append(ctx)
            time.sleep(0.1)
            return {"n": len(self.llamadas)}

        self.estado.side_effect = lento
        salida, salida_lock, salida_ok = [], threading.Lock(), threading.Barrier(8)

        def pedir():
            salida_ok.wait()
            e = modulo.estado_cache(self.ctx)
            with salida_lock:
                salida.append(e)

        hilos = [threading.Thread(target=pedir) for _ in range(8)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(10)
        self.assertEqual(len(self.llamadas), 1)
        self.assertEqual(len(salida), 8)
        self.assertTrue(all(e is salida[0] for e in salida))


class TestResumen(unittest.TestCase):
    E = {"generado": "2026-11-04T09:30", "proyectos": [
        {"n": "Faro", "f": "Fase 2", "sin_fases": False, "w": 60, "falta": "72 días"},
        {"n": "Libre", "f": "—", "sin_fases": True, "w": 0, "falta": "Sin fecha"}],
        "tareas": [{"col": "v"}, {"col": "v"}, {"col": "p"}, {"col": "b"}, {"col": "d"}],
        "decidir": [1, 2, 3], "conocimiento": {"embudo": [["Captado", 9, ""], ["Por compilar", 4, ""]]}}

    def test_texto_pensado_para_telegram(self):
        self.assertEqual(modulo.resumen(self.E), "\n".join([
            "🤖 BISHOP · BISHOP · 2026-11-04 09:30",
            "📁 Faro: Fase 2 (60 %) · fin en 72 días",
            "📁 Libre: —",
            "✅ Vencidas 2 · pendientes 1 · bloqueadas 1",
            "✋ Por decidir: 3",
            "🧠 Por compilar en conocimiento: 4"]))

    def test_sin_proyectos_ni_tareas(self):
        e = dict(self.E, proyectos=[], tareas=[], decidir=[])
        self.assertEqual(modulo.resumen(e).split("\n")[1:], ["✅ Vencidas 0 · pendientes 0 · bloqueadas 0", "✋ Por decidir: 0",
                                                            "🧠 Por compilar en conocimiento: 4"])

    def test_el_resumen_de_la_demo(self):
        e = modulo.estado(contexto_demo(self))
        lineas = modulo.resumen(e).split("\n")
        self.assertTrue(lineas[0].startswith("🤖 BISHOP · BISHOP · " + e["generado"][:10]))
        self.assertEqual(sum(l.startswith("📁 ") for l in lineas), 3)
        self.assertEqual(lineas[-3:], ["✅ Vencidas 3 · pendientes 9 · bloqueadas 1", "✋ Por decidir: 6",
                                       "🧠 Por compilar en conocimiento: 6"])


class TestDiagnostico(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, bovedas=("Proy-vault", "Falta-vault"))
        shutil.rmtree(str(self.ctx.raiz / "Falta-vault"))
        self.claude = mock.patch.object(modulo, "claude_cmd", return_value=None).start()
        self.ollama = mock.patch.object(modulo, "ollama_ok", return_value=None).start()
        self.addCleanup(mock.patch.stopall)

    def test_campos_y_valores(self):
        self.claude.return_value = ["claude"]
        self.ollama.return_value = ["qwen2.5:7b"]
        d = modulo.diagnostico(self.ctx)
        self.assertEqual(sorted(d), sorted(["version", "python", "raiz", "datos", "bovedas", "bovedas_sin_encontrar", "claude",
                                            "claude_activo", "codex", "codex_activo", "antigravity", "antigravity_activo", "ollama", "gmail", "calendario", "dashboard_py", "error_conf"]))
        self.assertEqual((d["version"], d["python"]), (__version__, sys.version.split()[0]))
        self.assertEqual((d["raiz"], d["datos"]), (str(self.ctx.raiz), str(self.ctx.datos)))
        self.assertEqual((d["bovedas"], d["bovedas_sin_encontrar"]), (["Proy-vault"], ["Falta-vault"]))
        self.assertEqual((d["claude"], d["claude_activo"], d["ollama"]), (["claude"], False, ["qwen2.5:7b"]))
        self.assertEqual((d["gmail"], d["calendario"], d["dashboard_py"], d["error_conf"]), ("sin configurar", "sin configurar", False, None))
        json.dumps(d)

    def test_claude_activo_es_siempre_booleano(self):
        self.ctx.conf["claude"]["activo"] = "sí"
        self.assertIs(modulo.diagnostico(self.ctx)["claude_activo"], True)

    def test_ollama_apagado(self):
        self.assertIsNone(modulo.diagnostico(self.ctx)["ollama"])

    def test_dashboard_py_si_esta_junto_a_las_bovedas(self):
        escribir(self.ctx.raiz, "_dashboard/dashboard.py", "def load(ruta):\n    return {}\n")
        self.assertIs(modulo.diagnostico(self.ctx)["dashboard_py"], True)

    def test_error_de_configuracion(self):
        self.ctx.error_conf = "bishop.json no es un JSON válido: x"
        self.assertEqual(modulo.diagnostico(self.ctx)["error_conf"], "bishop.json no es un JSON válido: x")

    def test_fuentes_conectadas(self):
        base = self.ctx.raiz.parent
        self.ctx.conf["gmail"] = {"activo": True, "archivo": str(escribir(base, "correos.json", json.dumps(CORREOS)))}
        self.ctx.conf["calendario"] = {"activo": True, "ics": str(escribir(base, "c.ics", ICS)), "dias": 45}
        d = modulo.diagnostico(self.ctx)
        self.assertEqual((d["gmail"], d["calendario"]), ("ok", "ok"))


class TestEstadoDeCero(unittest.TestCase):
    CLAVES = ["bandeja", "biblia", "columnas", "conocimiento", "correo", "decidir", "eventos", "fuentes", "generado", "hoy", "ia",
              "inicio", "proyectos", "recursos", "semana", "tareas"]

    def test_una_instalacion_vacia_da_un_estado_completo_y_legible(self):
        ctx = contexto_vacio(self, bovedas=())
        shutil.rmtree(str(ctx.raiz / "Kb-vault"))
        e = modulo.estado(ctx)
        self.assertEqual(sorted(e), self.CLAVES)
        self.assertEqual((e["hoy"], e["tareas"], e["proyectos"], e["eventos"], e["bandeja"], e["decidir"], e["biblia"]),
                         ("2026-11-04", [], [], {}, [], [], []))
        self.assertEqual([c[0] for c in e["columnas"]], ["v", "p", "b", "e", "d"])
        self.assertEqual(e["inicio"]["areas"], [])
        self.assertEqual(e["inicio"]["resumen"], "0 vencidas · 0 por decidir")
        self.assertEqual(e["conocimiento"]["trabajo"], {"estado": "libre"})
        self.assertEqual(e["ia"]["pipe"], [["Pendiente", "0"], ["En espera", "0"], ["Bloqueada", "0"], ["Hecha · 7 días", "0"],
                                           ["Por decidir", "0"]])
        self.assertEqual(e["ia"]["motores"][-1], ["Bóvedas", "0", "", VERDE])
        self.assertEqual(e["fuentes"]["bovedas"], [])

    def test_el_estado_se_puede_serializar(self):
        ctx = contexto_vacio(self)
        proyecto(ctx)
        conocimiento(ctx)
        json.dumps(modulo.estado(ctx), ensure_ascii=False)

    def test_leer_el_estado_no_escribe_nada(self):
        ctx = contexto_demo(self)
        antes = instantanea(ctx.raiz, ctx.datos)
        modulo.estado(ctx)
        modulo.diagnostico(ctx)
        self.assertEqual(instantanea(ctx.raiz, ctx.datos), antes)


if __name__ == "__main__":
    unittest.main()
