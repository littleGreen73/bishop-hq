"""panel.modelo(): el JSON que pinta la pantalla principal. Cada regla se comprueba por separado; el conjunto, sobre la demo."""
import copy
import json
import os
import unittest
from datetime import date, datetime, timedelta

from bishop import datos, panel, registro
from bishop import tareas as casillas
from bishop.estado import estado_cache

from .ayuda import HOY, Reloj, contexto_demo, contexto_vacio, escribir, instantanea

CLAVES = ["ahora", "areas", "bandeja", "biblia", "bloques", "capsula", "conocimiento", "correo", "decidir", "desgloses", "diario", "empezar_de_cero", "energia_hoy", "equilibrio", "eventos", "foco", "foco_semana", "fuente", "fuentes",
          "generado", "habitos", "hechas_hoy", "hoy", "motores", "notas", "personas", "proyectos", "puntuacion", "recursos", "semana", "stats", "tareas", "trimestral", "vencimientos"]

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
- [ ] Sin código uno
- [ ] Sin código dos
- [x] Cerrar el sprint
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

CORREOS = {"no_leidos": 5, "correos": [
    {"de": "Hoy con hora", "asunto": "A", "fecha": "2026-11-04", "hora": "08:15"},
    {"de": "Hoy sin hora", "asunto": "B", "fecha": "2026-11-04"},
    {"de": "Ayer", "asunto": "C", "fecha": "2026-11-03", "hora": "18:00"},
    {"de": "Antes", "asunto": "D", "fecha": "2026-11-02", "hora": "09:10"},
    {"de": "Sin fecha", "asunto": "E", "hora": "07:00"}]}


def iso(n=0):
    """El día de HOY más n días, como aaaa-mm-dd."""
    return (HOY + timedelta(days=n)).isoformat()


def fechar(ruta, dia):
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


def propios(ctx, **partes):
    """Escribe datos/estado.json con lo que se indique; lo que falte toma los valores por defecto."""
    escribir(ctx.datos, "estado.json", json.dumps(dict({"version": 1}, **partes), ensure_ascii=False, indent=2))


def propia(n, x, **campos):
    return dict({"id": "u-%d" % n, "x": x}, **campos)


def sesion(dia, minutos, hora="09:00"):
    return {"t": "Foco", "ar": "trabajo", "min": minutos, "fecha": dia, "h": hora}


def vaciar(v):
    """Destroza un modelo por dentro: si comparte algo con la caché de estado(), la caché también se rompe."""
    if isinstance(v, dict):
        for x in v.values():
            vaciar(x)
        v.clear()
    elif isinstance(v, list):
        for x in v:
            vaciar(x)
        v.clear()


class TestAreaDeTipo(unittest.TestCase):
    def test_cada_tipo_cae_en_su_area(self):
        casos = {"Cliente": "cliente", "cliente · Logística": "cliente", "Cliente personal": "cliente", "Salud": "salud",
                 "Entrenamiento": "salud", "Estudio": "estudio", "Formación": "estudio", "Curso": "estudio",
                 "Finanzas": "finanzas", "Financiero": "finanzas", "Personal": "personal"}
        for tipo, area in casos.items():
            with self.subTest(tipo=tipo):
                self.assertEqual(panel.area_de_tipo(tipo), area)

    def test_lo_demas_es_trabajo_y_no_basta_con_que_la_palabra_aparezca_por_dentro(self):
        for tipo in ("proyecto", "", None, "Software", "Recursos humanos", "Discurso"):
            with self.subTest(tipo=tipo):
                self.assertEqual(panel.area_de_tipo(tipo), "trabajo")


class TestTareas(unittest.TestCase):
    def libre(self, texto, hoy=HOY, ruta="tareas.md"):
        ctx = contexto_vacio(self, bovedas=("Libre-vault",), hoy=hoy)
        escribir(ctx.raiz / "Libre-vault", ruta, texto)
        return ctx

    def etiquetas(self, hoy, *fechas):
        ctx = self.libre("".join("- [ ] Tarea %d 📅 %s\n" % (i, f) for i, f in enumerate(fechas)), hoy=hoy)
        return {t["due"]: (t["col"], t["d"]) for t in panel.modelo(ctx)["tareas"]}

    def test_columna_y_etiqueta_en_un_miercoles(self):
        self.assertEqual(
            self.etiquetas(HOY, "2026-10-30", "2026-11-03", "2026-11-04", "2026-11-06", "2026-11-08", "2026-11-09", "2026-12-15"),
            {"2026-10-30": ("v", "30 oct"), "2026-11-03": ("v", "3 nov"), "2026-11-04": ("h", "hoy"), "2026-11-06": ("s", "vie"),
             "2026-11-08": ("s", "dom"), "2026-11-09": ("a", "9 nov"), "2026-12-15": ("a", "15 dic")})

    def test_el_domingo_lo_de_mañana_ya_es_de_la_semana_siguiente(self):
        self.assertEqual(self.etiquetas(date(2026, 11, 8), "2026-11-07", "2026-11-08", "2026-11-09"),
                         {"2026-11-07": ("v", "7 nov"), "2026-11-08": ("h", "hoy"), "2026-11-09": ("a", "9 nov")})

    def test_el_lunes_la_semana_llega_hasta_el_domingo(self):
        self.assertEqual(self.etiquetas(date(2026, 11, 2), "2026-11-01", "2026-11-02", "2026-11-03", "2026-11-08", "2026-11-09"),
                         {"2026-11-01": ("v", "1 nov"), "2026-11-02": ("h", "hoy"), "2026-11-03": ("s", "mar"),
                          "2026-11-08": ("s", "dom"), "2026-11-09": ("a", "9 nov")})

    def test_se_ordenan_por_columna_y_dia(self):
        ctx = self.libre("- [ ] Cinco 📅 2026-12-15\n- [ ] Tres 📅 2026-11-06\n- [ ] Uno 📅 2026-10-30\n"
                         "- [ ] Cuatro 📅 2026-11-09\n- [ ] Dos 📅 2026-11-04\n")
        t = panel.modelo(ctx)["tareas"]
        self.assertEqual([(x["x"], x["col"]) for x in t], [("Uno", "v"), ("Dos", "h"), ("Tres", "s"), ("Cuatro", "a"), ("Cinco", "a")])

    def test_la_tarjeta_de_una_casilla(self):
        ctx = self.libre("# Tareas\n\n- [ ] Enviar informe #trabajo #voz 📅 2026-11-04\n")
        t, = panel.modelo(ctx)["tareas"]
        self.assertEqual(t, {
            "id": "Libre-vault/tareas.md:2", "x": "Enviar informe", "p": "Tareas", "d": "hoy", "col": "h", "ar": "trabajo", "min": 25,
            "voz": True, "due": "2026-11-04", "hecha": False, "archivo": "Libre-vault/tareas.md", "linea": 2,
            "texto": "- [ ] Enviar informe #trabajo #voz 📅 2026-11-04", "pri": 2})

    def test_el_area_sale_de_la_etiqueta_de_la_carpeta_o_del_proyecto(self):
        ctx = contexto_vacio(self, bovedas=("Proy-vault", "Libre-vault"))
        proyecto(ctx)
        libre, faro = ctx.raiz / "Libre-vault", ctx.raiz / "Proy-vault"
        escribir(libre, "tareas.md", "".join("- [ ] %s 📅 2026-11-04\n" % x for x in (
            "Sin etiqueta", "Con alias #clientes", "Con mayúsculas #Salud", "Por voz #voz", "Etiqueta rara #otra")))
        escribir(libre, "salud/diario.md", "- [ ] En su carpeta 📅 2026-11-04\n- [ ] La etiqueta manda #estudio 📅 2026-11-04\n")
        escribir(faro, "notas.md", "- [ ] Del proyecto 📅 2026-11-04\n")
        escribir(faro, "salud/rutina.md", "- [ ] Carpeta dentro del proyecto 📅 2026-11-04\n")
        t = {x["x"]: x for x in panel.modelo(ctx)["tareas"] if not x.get("ro")}
        self.assertEqual({x: (v["ar"], v["p"]) for x, v in t.items()}, {
            "Sin etiqueta": ("personal", "Tareas"), "Con alias": ("cliente", "Tareas"), "Con mayúsculas": ("salud", "Tareas"),
            "Por voz": ("personal", "Tareas"), "Etiqueta rara": ("personal", "Tareas"), "En su carpeta": ("salud", "Salud"),
            "La etiqueta manda": ("estudio", "Salud"), "Del proyecto": ("cliente", "Proyecto Faro"),
            "Carpeta dentro del proyecto": ("salud", "Proyecto Faro")})
        self.assertEqual([x for x, v in t.items() if v["voz"]], ["Por voz"])

    def test_lo_hecho_hoy_se_queda_y_lo_anterior_se_va(self):
        ctx = self.libre("- [x] Hecha hoy 📅 2026-11-03 ✅ 2026-11-04\n- [x] Hecha ayer 📅 2026-11-04 ✅ 2026-11-03\n"
                         "- [x] Hecha sin sello 📅 2026-11-04\n- [ ] Pendiente 📅 2026-11-04\n")
        m = panel.modelo(ctx)
        self.assertEqual([(t["x"], t["col"], t["hecha"]) for t in m["tareas"]], [("Hecha hoy", "v", True), ("Pendiente", "h", False)])
        self.assertEqual(m["hechas_hoy"], [m["tareas"][0]["id"]])

    def test_marcar_una_casilla_la_deja_hecha_hoy(self):
        ctx = self.libre("- [ ] Llamar 📅 2026-11-04\n")
        t = panel.modelo(ctx)["tareas"][0]
        casillas.alternar(ctx, t["archivo"], t["linea"], t["texto"])
        m = panel.modelo(ctx, forzar=True)
        self.assertEqual((m["hechas_hoy"], m["tareas"][0]["hecha"], m["puntuacion"]["tareas"]), ([t["id"]], True, 8))

    def test_las_tareas_propias_entran_con_su_forma(self):
        ctx = contexto_vacio(self)
        propios(ctx, tareas=[propia(1, "Escribir el informe", p="BISHOP", ar="trabajo", min=40, due=iso(0), voz=True),
                             propia(2, "Sin día")])
        t = {x["id"]: x for x in panel.modelo(ctx)["tareas"]}
        self.assertEqual(t["u-1"], {"id": "u-1", "x": "Escribir el informe", "p": "BISHOP", "d": "hoy", "col": "h", "ar": "trabajo",
                                    "min": 40, "voz": True, "due": iso(0), "hecha": False, "propia": True, "pri": 2})
        self.assertEqual(t["u-2"], {"id": "u-2", "x": "Sin día", "p": "BISHOP", "d": "—", "col": "a", "ar": "personal", "min": 25,
                                    "voz": False, "due": "", "hecha": False, "propia": True, "pri": 2})

    def test_las_propias_hechas_siguen_la_misma_regla_que_las_casillas(self):
        ctx = contexto_vacio(self)
        propios(ctx, tareas=[propia(1, "Hoy", hecha=True, hecha_en=iso(0)), propia(2, "Ayer", hecha=True, hecha_en=iso(-1)),
                             propia(3, "Sin día", hecha=True)])
        m = panel.modelo(ctx)
        self.assertEqual([t["x"] for t in m["tareas"]], ["Hoy"])
        self.assertEqual(m["hechas_hoy"], ["u-1"])

    def test_a_igualdad_de_dia_va_primero_la_casilla_luego_la_propia_y_al_final_la_factoria(self):
        ctx = contexto_vacio(self, bovedas=("Proy-vault", "Libre-vault"))
        proyecto(ctx)
        escribir(ctx.raiz / "Libre-vault", "tareas.md", "- [ ] Casilla de hoy 📅 2026-11-04\n")
        propios(ctx, tareas=[propia(1, "Propia sin día"), propia(2, "Propia de hoy", due=iso(0))])
        t = panel.modelo(ctx)["tareas"]
        self.assertEqual([x["x"] for x in t[:3]], ["Casilla de hoy", "Propia de hoy", "Propia sin día"])
        self.assertTrue(all(x.get("ro") for x in t[3:]))
        self.assertEqual(len(t), 3 + 6)

    def test_las_tareas_de_la_factoria_van_de_solo_lectura_y_con_su_estado(self):
        ctx = contexto_vacio(self)
        proyecto(ctx)
        filas = panel.modelo(ctx)["tareas"]
        self.assertEqual([(t["id"], t["x"], t["est"], t["d"]) for t in filas], [
            ("Proy-vault/factoria/tasks/blocked/T-003-tres.md#T-003", "Tercera tarea", "bloqueada", "bloqueada"),
            ("Proy-vault/factoria/tasks/pending/T-001-uno.md#T-001", "Primera tarea", "pendiente", "T-001"),
            ("Proy-vault/factoria/tasks/pending/T-002-dos.md#T-002", "Segunda tarea", "en espera", "en espera"),
            ("Proy-vault/00_STATUS_CLIENTE.md#T-010", "T-010 Preparar el piloto", "pendiente", "T-010"),
            ("Proy-vault/00_STATUS_CLIENTE.md#STATUS", "Sin código uno", "pendiente", "—"),
            ("Proy-vault/00_STATUS_CLIENTE.md#STATUS~2", "Sin código dos", "pendiente", "—")])
        for t in filas:
            self.assertEqual((t["col"], t["ro"], t["ar"], t["p"], t["due"], t["min"], t["hecha"], t["voz"]),
                             ("a", True, "cliente", "Proyecto Faro", "", 25, False, False))
        self.assertEqual({t["id"]: t["motivo"] for t in filas if "motivo" in t},
                         {"Proy-vault/factoria/tasks/pending/T-002-dos.md#T-002": "Falta el visto bueno"})
        self.assertEqual(filas[0]["archivo"], "Proy-vault/factoria/tasks/blocked/T-003-tres.md")

    def test_lo_hecho_de_la_factoria_no_sale_en_la_lista(self):
        ctx = contexto_vacio(self)
        proyecto(ctx)
        self.assertNotIn("Cuarta tarea", [t["x"] for t in panel.modelo(ctx)["tareas"]])
        self.assertNotIn("Cerrar el sprint", [t["x"] for t in panel.modelo(ctx)["tareas"]])

    def test_los_ids_no_se_repiten_ni_con_dos_proyectos_iguales(self):
        m = panel.modelo(contexto_demo(self))
        ids = [t["id"] for t in m["tareas"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(any(i.endswith("#Tú~2") for i in ids))


class TestAhora(unittest.TestCase):
    def contexto(self, texto, propias=None):
        ctx = contexto_vacio(self, bovedas=("Libre-vault",))
        escribir(ctx.raiz / "Libre-vault", "tareas.md", texto)
        if propias:
            propios(ctx, tareas=propias)
        return ctx

    def test_primero_lo_vencido_y_lo_mas_antiguo_antes(self):
        ctx = self.contexto("- [ ] Vencida ayer 📅 2026-11-03\n- [ ] Vencida vieja 📅 2026-10-30\n- [ ] Para hoy 📅 2026-11-04\n",
                            [propia(1, "Propia de hoy", due=iso(0))])
        m = panel.modelo(ctx)
        a = m["ahora"]
        self.assertEqual((a["tarea"]["x"], a["pendientes"]), ("Vencida vieja", 4))
        self.assertEqual(a["motivo"], "Está vencida desde el 30 oct. Quitártela ahora libera el resto del día.")
        self.assertIn(a["tarea"]["id"], [t["id"] for t in m["tareas"]])

    def test_sin_vencidas_toca_lo_de_hoy(self):
        a = panel.modelo(self.contexto("- [ ] Para hoy 📅 2026-11-04\n- [ ] Para el viernes 📅 2026-11-06\n"))["ahora"]
        self.assertEqual((a["tarea"]["x"], a["pendientes"]), ("Para hoy", 1))
        self.assertEqual(a["motivo"], "Es para hoy y es lo siguiente de tu plan.")

    def test_marcar_la_primera_pasa_a_la_siguiente(self):
        ctx = self.contexto("- [ ] Vencida vieja 📅 2026-10-30\n- [ ] Vencida ayer 📅 2026-11-03\n")
        t = panel.modelo(ctx)["tareas"][0]
        casillas.alternar(ctx, t["archivo"], t["linea"], t["texto"])
        a = panel.modelo(ctx, forzar=True)["ahora"]
        self.assertEqual((a["tarea"]["x"], a["pendientes"]), ("Vencida ayer", 1))

    def test_las_propias_tambien_cuentan_y_al_marcarlas_dejan_de_tocar(self):
        ctx = self.contexto("", [propia(1, "Propia de hoy", due=iso(0))])
        self.assertEqual(panel.modelo(ctx)["ahora"]["tarea"]["id"], "u-1")
        datos.tarea_hecha(ctx, "u-1", True)
        self.assertIsNone(panel.modelo(ctx)["ahora"]["tarea"])

    def test_sin_nada_pendiente_lo_dice(self):
        self.assertEqual(panel.modelo(contexto_vacio(self))["ahora"], {
            "tarea": None, "pendientes": 0,
            "motivo": "Nada pendiente para hoy. Buen momento para avanzar en la factoría o revisar Decidir."})

    def test_la_factoria_y_lo_futuro_no_son_lo_que_toca_ahora(self):
        ctx = contexto_vacio(self, bovedas=("Proy-vault", "Libre-vault"))
        proyecto(ctx)
        escribir(ctx.raiz / "Libre-vault", "tareas.md", "- [ ] Para el viernes 📅 2026-11-06\n")
        self.assertEqual(panel.modelo(ctx)["ahora"]["pendientes"], 0)

    def test_la_tarea_de_ahora_es_una_copia(self):
        m = panel.modelo(self.contexto("- [ ] Para hoy 📅 2026-11-04\n"))
        m["ahora"]["tarea"]["x"] = "cambiada"
        self.assertEqual(m["tareas"][0]["x"], "Para hoy")

    def test_en_la_demo_toca_lo_mas_antiguo_que_esta_vencido(self):
        a = panel.modelo(contexto_demo(self))["ahora"]
        self.assertEqual((a["tarea"]["x"], a["tarea"]["col"], a["pendientes"]), ("Renovar el carné de la biblioteca", "v", 4))
        self.assertEqual(a["motivo"], "Está vencida desde el 30 oct. Quitártela ahora libera el resto del día.")


class TestHabitos(unittest.TestCase):
    def test_los_habitos_de_la_demo_traen_racha_hoy_y_mes(self):
        h = panel.modelo(contexto_demo(self))["habitos"]
        self.assertEqual([(x["id"], x["racha"], x["hoy"], x["mes"]) for x in h],
                         [(1, 2, False, 16), (2, 5, False, 10), (3, 1, False, 6), (4, 4, True, 4), (5, 2, False, 5), (6, 0, False, 4), (7, 6, False, 19)])
        self.assertEqual([x["ar"] for x in h], ["salud", "salud", "estudio", "trabajo", "personal", "cliente", "salud"])

    def test_solo_el_de_entreno_lleva_la_marca_y_su_meta(self):
        h = panel.modelo(contexto_demo(self))["habitos"]
        self.assertEqual([x["id"] for x in h if x.get("entreno")], [1])
        self.assertEqual(sorted(h[0]), ["ar", "entreno", "hoy", "id", "mes", "meta_semana", "n", "racha"])
        self.assertEqual(h[0]["meta_semana"], 4)
        self.assertEqual(sorted(h[1]), ["ar", "hoy", "id", "mes", "n", "racha"])

    def test_marcar_un_habito_se_ve_al_instante(self):
        ctx = contexto_demo(self)
        datos.habito_marcar(ctx, 1, True)
        h = panel.modelo(ctx)["habitos"][0]
        self.assertEqual((h["hoy"], h["racha"], h["mes"]), (True, 3, 17))

    def test_sin_fichero_propio_salen_los_seis_por_defecto(self):
        h = panel.modelo(contexto_vacio(self))["habitos"]
        self.assertEqual([(x["id"], x["n"], x["ar"]) for x in h], list(datos.HABITOS_DEF))
        self.assertEqual([(x["racha"], x["hoy"], x["mes"]) for x in h], [(0, False, 0)] * 6)


class TestFoco(unittest.TestCase):
    def test_la_demo_trae_la_sesion_de_hoy(self):
        self.assertEqual(panel.modelo(contexto_demo(self))["foco"], {
            "hist_hoy": [{"t": "Planificar el día", "ar": "trabajo", "min": 25, "h": "07:45"}], "activo": None,
            "min_hoy": 25, "sesiones_hoy": 1})

    def test_una_sesion_en_marcha_cuenta_hacia_atras_y_al_acabar_pasa_al_historial(self):
        ctx = contexto_demo(self)
        reloj = Reloj(ctx)
        datos.foco_iniciar(ctx, "Escribir informe", "trabajo", 25)
        f = panel.modelo(ctx)["foco"]
        self.assertEqual((f["activo"]["t"], f["activo"]["min"], f["activo"]["restante"]), ("Escribir informe", 25, 1500))
        self.assertEqual((f["min_hoy"], f["sesiones_hoy"]), (25, 1))
        reloj.avanzar(minutes=10)
        self.assertEqual(panel.modelo(ctx)["foco"]["activo"]["restante"], 900)
        reloj.avanzar(minutes=16)
        f = panel.modelo(ctx)["foco"]
        self.assertIsNone(f["activo"])
        self.assertEqual([(s["t"], s["h"]) for s in f["hist_hoy"]], [("Planificar el día", "07:45"), ("Escribir informe", "10:25")])
        self.assertEqual((f["min_hoy"], f["sesiones_hoy"]), (50, 2))

    def test_una_sesion_vencida_se_enseña_como_terminada_sin_tocar_el_fichero(self):
        ctx = contexto_vacio(self)
        Reloj(ctx)
        propios(ctx, foco={"hist": [], "activo": {"t": "Leer", "ar": "estudio", "min": 25, "ini": iso(0) + "T08:00:00",
                                                  "fin": iso(0) + "T08:25:00"}})
        antes = instantanea(ctx.datos)
        f = panel.modelo(ctx)["foco"]
        self.assertEqual((f["activo"], f["hist_hoy"]), (None, [{"t": "Leer", "ar": "estudio", "min": 25, "h": "08:25"}]))
        self.assertEqual(instantanea(ctx.datos), antes)

    def test_la_sesion_de_telegram_dice_su_origen_pero_no_el_chat(self):
        ctx = contexto_demo(self)
        Reloj(ctx)
        datos.foco_iniciar(ctx, "Desde el móvil", minutos=25, origen="telegram", chat=4242)
        activo = panel.modelo(ctx)["foco"]["activo"]
        self.assertEqual((activo["t"], activo["origen"], activo["restante"]), ("Desde el móvil", "telegram", 1500))
        self.assertNotIn("chat", activo)
        self.assertEqual(datos.cargar(ctx)["foco"]["activo"]["chat"], 4242)

    def test_solo_cuenta_lo_de_hoy(self):
        ctx = contexto_vacio(self)
        propios(ctx, foco={"hist": [sesion(iso(-1), 60), sesion(iso(0), 20, "08:00")], "activo": None})
        f = panel.modelo(ctx)["foco"]
        self.assertEqual((f["min_hoy"], f["sesiones_hoy"], [s["h"] for s in f["hist_hoy"]]), (20, 1, ["08:00"]))


class TestPuntuacion(unittest.TestCase):
    def test_la_de_la_demo(self):
        self.assertEqual(panel.modelo(contexto_demo(self))["puntuacion"], {"total": 20, "tareas": 8, "foco": 8, "hab": 4, "ent": 0})

    def test_marcar_el_entreno_suma_el_habito_y_los_diez_del_entreno(self):
        ctx = contexto_demo(self)
        datos.habito_marcar(ctx, 1, True)
        self.assertEqual(panel.modelo(ctx)["puntuacion"], {"total": 34, "tareas": 8, "foco": 8, "hab": 8, "ent": 10})

    def test_cada_parte_tiene_su_tope(self):
        ctx = contexto_vacio(self)
        propios(ctx, tareas=[propia(i, "Hecha %d" % i, hecha=True, hecha_en=iso(0)) for i in range(1, 7)],
                foco={"hist": [sesion(iso(0), 120), sesion(iso(0), 60)], "activo": None})
        for i in range(1, 7):
            datos.habito_marcar(ctx, i, True)
        self.assertEqual(panel.modelo(ctx)["puntuacion"], {"total": 100, "tareas": 40, "foco": 30, "hab": 20, "ent": 10})

    def test_el_foco_suma_un_punto_por_cada_tres_minutos_redondeando(self):
        for minutos, puntos in ((1, 0), (2, 1), (4, 1), (5, 2), (8, 3), (90, 30)):
            with self.subTest(minutos=minutos):
                ctx = contexto_vacio(self)
                propios(ctx, foco={"hist": [sesion(iso(0), minutos)], "activo": None})
                self.assertEqual(panel.modelo(ctx)["puntuacion"]["foco"], puntos)

    def test_el_entreno_solo_cuenta_si_es_el_habito_marcado_como_tal(self):
        ctx = contexto_vacio(self)
        datos.habito_marcar(ctx, 2, True)
        self.assertEqual(panel.modelo(ctx)["puntuacion"], {"total": 4, "tareas": 0, "foco": 0, "hab": 4, "ent": 0})


SEMANA_TAREAS = [
    propia(1, "Uno", due=iso(-2), hecha=True, hecha_en=iso(-2)),
    propia(2, "Dos", due=iso(-2), hecha=True, hecha_en=iso(-1)),
    propia(3, "Tres", due=iso(1), hecha=True, hecha_en=iso(-1)),
    propia(4, "Cuatro", due=iso(-1), hecha=True, hecha_en=iso(-2)),
    propia(5, "Cinco", due=iso(-1)),
    propia(6, "Seis", hecha=True, hecha_en=iso(-5)),        # viernes de la semana anterior
    propia(7, "Siete", hecha=True, hecha_en=iso(-10)),      # antes de la semana anterior
    propia(8, "Ocho", hecha=True, hecha_en=iso(-3)),        # domingo de la semana anterior
    propia(9, "Nueve", hecha=True, hecha_en=iso(0))]
SEMANA_HABITOS = [
    {"id": 1, "n": "Entreno", "ar": "salud", "entreno": True, "meta_semana": 3, "dias": [iso(-2)]},
    {"id": 2, "n": "Estudio", "ar": "estudio", "dias": [iso(-2), iso(-1)]}]
SEMANA_FOCO = {"hist": [sesion(iso(-2), 25), sesion(iso(-2), 50, "11:00"), sesion(iso(-1), 25), sesion(iso(-5), 40),
                        sesion(iso(-13), 30), sesion(iso(-14), 99), sesion(iso(0), 20)], "activo": None}


class TestSemana(unittest.TestCase):
    def historia(self, bovedas=("Proy-vault",)):
        ctx = contexto_vacio(self, bovedas=bovedas)
        propios(ctx, tareas=SEMANA_TAREAS, habitos=SEMANA_HABITOS, foco=SEMANA_FOCO)
        return ctx

    def semana(self, ctx):
        return panel.modelo(ctx)["semana"]

    def test_los_dias_cerrados_traen_lo_previsto_lo_hecho_y_la_puntuacion(self):
        s = self.semana(self.historia())
        self.assertEqual(s["tareas_prev"], [[3, 2], [3, 2]])
        self.assertEqual(s["scores"], [59, 28])

    def test_el_foco_de_las_dos_ultimas_semanas_y_lo_acumulado(self):
        s = self.semana(self.historia())
        self.assertEqual(s["foco_prev"], [30, 0, 0, 0, 0, 0, 0, 0, 40, 0, 0, 75, 25])
        self.assertEqual(s["tareas_ant"], 2)
        self.assertEqual(s["acum"], {"foco_min": 100, "sesiones": 3, "entrenos": 1, "entrenos_meta": 3, "entrenos_faltan": 2})

    def test_constancia_desglosa_trabajo_personal_tareas_entrenos_y_foco_por_dia(self):
        ctx = contexto_vacio(self)
        propios(ctx,
                tareas=[propia(1, "Trabajo", hecha=True, hecha_en=iso(0), ar="trabajo"),
                        propia(2, "Personal", hecha=True, hecha_en=iso(0), ar="salud")],
                habitos=[{"id": 1, "n": "Entreno", "ar": "salud", "entreno": True, "dias": [iso(0)]},
                         {"id": 2, "n": "Leer", "ar": "personal", "dias": [iso(0)]}],
                foco={"hist": [sesion(iso(0), 45)], "activo": None})
        detalle = self.semana(ctx)["heat_detail"]
        indice_hoy = 15 * 7 + ctx.hoy().weekday()
        self.assertEqual(len(detalle), 112)
        self.assertEqual(detalle[indice_hoy], {"trabajo": 1, "personal": 2, "tareas": 2, "entrenos": 1, "foco": 45})
        self.assertTrue(all(set(dia) == {"trabajo", "personal", "tareas", "entrenos", "foco"} for dia in detalle))

    def test_el_resumen_lo_cerrado_va_de_lo_mas_reciente_a_lo_mas_antiguo(self):
        s = self.semana(self.historia())
        self.assertEqual(s["resumen"]["titular"], "5 tareas cerradas · 0 atascadas")
        self.assertEqual(s["resumen"]["cerrado"], ["Nueve", "Dos", "Tres", "Uno", "Cuatro"])
        self.assertEqual(s["resumen"]["atascado"], ["Nada atascado"])
        self.assertEqual(s["kpis"][0], ["Tareas cerradas", "5", "esta semana"])

    def test_la_factoria_y_la_bitacora_tambien_cuentan_en_el_resumen(self):
        ctx = self.historia()
        b = proyecto(ctx)
        escribir(b, "factoria/BITACORA.md", BITACORA)
        s = self.semana(ctx)
        self.assertEqual(s["resumen"]["titular"], "7 tareas cerradas · 3 atascadas")
        self.assertEqual(s["resumen"]["cerrado"], ["Nueve", "Dos", "Tres", "Uno", "Cuatro", "Cuarta tarea", "Cerrar el sprint",
                                                   "Revisión de sprint"])
        self.assertEqual(s["resumen"]["atascado"], ["Tercera tarea (Proyecto Faro)", "Segunda tarea (Proyecto Faro)",
                                                    "Esperando credenciales del ERP"])
        self.assertEqual(s["kpis"][0], ["Tareas cerradas", "7", "esta semana"])

    def test_el_titular_y_el_primer_indicador_dicen_lo_mismo_que_la_lista(self):
        ctx = contexto_vacio(self)
        propios(ctx, tareas=[propia(1, "Única", hecha=True, hecha_en=iso(0))])
        s = self.semana(ctx)
        self.assertEqual(s["resumen"]["titular"], "1 tarea cerrada · 0 atascadas")
        self.assertEqual((s["kpis"][0][1], s["resumen"]["cerrado"]), ("1", ["Única"]))

    def test_el_lunes_todavia_no_hay_dias_cerrados(self):
        ctx = contexto_vacio(self, hoy=date(2026, 11, 2))
        propios(ctx)
        s = self.semana(ctx)
        self.assertEqual((s["scores"], s["tareas_prev"]), ([], []))
        self.assertEqual(s["acum"], {"foco_min": 0, "sesiones": 0, "entrenos": 0, "entrenos_meta": 4, "entrenos_faltan": 4})
        self.assertEqual(len(s["foco_prev"]), 13)
        self.assertEqual(s["resumen"]["titular"], "0 tareas cerradas · 0 atascadas")
        self.assertEqual(s["resumen"]["cerrado"], ["Nada cerrado todavía esta semana"])

    def test_el_domingo_hay_seis_dias_cerrados(self):
        ctx = contexto_vacio(self, hoy=date(2026, 11, 8))
        s = self.semana(ctx)
        self.assertEqual((len(s["scores"]), len(s["tareas_prev"])), (6, 6))

    def test_la_semana_de_la_demo(self):
        s = self.semana(contexto_demo(self))
        self.assertEqual(s["titulo"], "Semana 45 · desde el 02/11")
        self.assertEqual(s["kpis"], [["Tareas cerradas", "4", "esta semana"], ["Wiki", "+2", "notas nuevas"],
                                     ["Raw", "+3", "capturas nuevas"], ["Bitácora", "5", "entradas de proyecto"]])
        self.assertEqual((s["scores"], s["tareas_prev"], s["tareas_ant"]), ([63, 63], [[1, 1], [2, 1]], 1))
        self.assertEqual(s["foco_prev"], [50, 75, 0, 25, 100, 25, 0, 75, 75, 75, 50, 75, 75])
        self.assertEqual(s["acum"], {"foco_min": 150, "sesiones": 4, "entrenos": 2, "entrenos_meta": 4, "entrenos_faltan": 2})
        self.assertEqual(len(s["heat"]), 112)
        self.assertEqual(s["resumen"]["titular"], "4 tareas cerradas · 9 atascadas")
        self.assertEqual(len(s["resumen"]["atascado"]), 9)
        self.assertEqual(sorted(s), ["acum", "foco_prev", "heat", "heat_detail", "kpis", "resumen", "scores", "tareas_ant", "tareas_prev", "titulo"])


class TestEventos(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, bovedas=("Proy-vault", "Libre-vault"))
        proyecto(self.ctx)
        libre = self.ctx.raiz / "Libre-vault"
        escribir(libre, "salud/diario.md", "- [ ] Revisión médica 📅 2026-11-06\n")
        escribir(libre, "tareas.md", "- [x] Ya hecha 📅 2026-11-06 ✅ 2026-11-04\n- [ ] Sin área 📅 2026-11-10\n")
        ics = escribir(self.ctx.raiz.parent, "calendario.ics", ICS, fin="\r\n")
        self.ctx.conf["calendario"] = {"activo": True, "ics": str(ics), "dias": 45}
        propios(self.ctx, tareas=[propia(1, "Propia con día", ar="trabajo", due=iso(2)),
                                  propia(2, "Propia hecha", due=iso(2), hecha=True, hecha_en=iso(0)), propia(3, "Propia sin día")])

    def test_cada_evento_lleva_el_area_de_lo_que_sea(self):
        self.assertEqual(panel.modelo(self.ctx)["eventos"], {
            "2026-10-04": [["Proyecto Faro · fin de Fase 1: MVP", "todo el día", "cliente"]],
            "2026-11-05": [["Reunión con Ana", "09:30", "personal"]],
            "2026-11-06": [["Revisión médica", "tarea", "salud"], ["Propia con día", "tarea", "trabajo"]],
            "2026-11-10": [["Sin área", "tarea", "personal"]],
            "2026-11-24": [["Entrega, fase 2", "todo el día", "personal"],
                           ["Proyecto Faro · fin de Fase 2: Integraciones", "todo el día", "cliente"]]})

    def test_el_area_de_una_fase_es_la_del_tipo_de_su_proyecto(self):
        with_tipo = STATUS.replace("**Tipo:** Cliente", "**Tipo:** Salud")
        escribir(self.ctx.raiz / "Proy-vault", "00_STATUS_CLIENTE.md", with_tipo)
        ev = panel.modelo(self.ctx, forzar=True)["eventos"]
        self.assertEqual(ev["2026-11-24"][1], ["Proyecto Faro · fin de Fase 2: Integraciones", "todo el día", "salud"])

    def test_en_la_demo_todas_las_areas_existen(self):
        ev = panel.modelo(contexto_demo(self))["eventos"]
        self.assertEqual(len(ev), 19)
        self.assertTrue(all(ar in datos.AREAS for lista in ev.values() for _, _, ar in lista))
        self.assertEqual([x for x in ev["2026-11-04"] if x[1] == "tarea"],
                         [["Pagar el seguro del coche", "tarea", "personal"], ["Preparar la reunión de seguimiento", "tarea", "trabajo"]])


class TestProyectos(unittest.TestCase):
    def test_los_proyectos_de_la_demo(self):
        p = panel.modelo(contexto_demo(self))["proyectos"]
        self.assertEqual([(x["n"], x["id"], x["a"], x["ar"], x["hace"], x["dias"], x["sig"], x["w"]) for x in p], [
            ("Proyecto Faro", "Hodie-vault", "Cliente", "cliente", "ayer", 1, "Integración con el ERP del cliente", 60),
            ("Software Factory", "Software-Factory-vault", "proyecto", "trabajo", "hace 2 días", 2, "", 0),
            ("Proyecto Ámbar", "Criba-vault", "Personal", "personal", "hace 9 días", 9, "T-003 Pantalla de búsqueda rápida", 35)])

    def test_un_proyecto_lleva_exactamente_lo_que_pinta_la_pantalla(self):
        p = panel.modelo(contexto_demo(self))["proyectos"][0]
        self.assertEqual(sorted(p), ["a", "adr", "ar", "b", "c", "dias", "f", "hace", "hitos", "id", "n", "repo", "sig", "tareas", "w"])
        self.assertEqual([h[1] for h in p["hitos"]], ["hecho", "ahora", "próximo"])
        self.assertEqual(p["repo"], "github.com/ejemplo/faro")

    def test_la_bitacora_mas_reciente_que_el_status_es_la_que_manda(self):
        ctx = contexto_vacio(self)
        b = proyecto(ctx)
        escribir(b, "factoria/BITACORA.md", "# Bitácora\n\n## [2026-11-04] - Hoy se cierra\n")
        p, = panel.modelo(ctx)["proyectos"]
        self.assertEqual((p["hace"], p["dias"], p["c"]), ("hoy", 0, "Hoy se cierra"))

    def test_un_proyecto_sin_tocar_cuenta_los_dias(self):
        ctx = contexto_vacio(self)
        b = proyecto(ctx)
        escribir(b, "00_STATUS_CLIENTE.md", STATUS.replace("2026-11-03", "2026-10-25"))
        p, = panel.modelo(ctx)["proyectos"]
        self.assertEqual((p["hace"], p["dias"]), ("hace 10 días", 10))

    def test_lo_siguiente_es_la_primera_tarea_abierta(self):
        ctx = contexto_vacio(self)
        proyecto(ctx)
        p, = panel.modelo(ctx)["proyectos"]
        self.assertTrue(p["tareas"])
        self.assertEqual(p["sig"], p["tareas"][0])

    def test_sin_ninguna_fecha_no_se_inventa_nada(self):
        base = {"id": "x-vault", "n": "X", "a": "proyecto", "f": "", "w": 0, "repo": "—", "b": "x-vault", "c": "", "hace": "",
                "bitacora": [], "tareas": [], "hitos": [], "adr": []}
        p, = panel._proyectos({"proyectos": [base]}, HOY)
        self.assertEqual((p["hace"], p["dias"], p["sig"], p["ar"]), ("sin fecha", 0, "", "trabajo"))

    def test_estancado_son_siete_dias_sin_tocar_salvo_que_este_en_pausa(self):
        for fase, dias, esperado in (("Fase 1", 6, False), ("Fase 1", 7, True), ("Fase 1", 30, True), ("", 9, True),
                                     ("Pausado", 30, False), ("Pausado", 0, False), ("Fase 1", 0, False)):
            with self.subTest(fase=fase, dias=dias):
                self.assertIs(panel.estancado({"f": fase, "dias": dias}), esperado)
        self.assertEqual(panel.DIAS_ESTANCADO, 7)

    def test_en_la_demo_solo_Ambar_esta_estancado(self):
        p = panel.modelo(contexto_demo(self))["proyectos"]
        self.assertEqual([x["n"] for x in p if panel.estancado(x)], ["Proyecto Ámbar"])


class TestCorreo(unittest.TestCase):
    def test_sin_configurar_no_hay_correo_y_dice_por_que(self):
        self.assertEqual(panel.modelo(contexto_vacio(self))["correo"],
                         {"ok": False, "no_leidos": 0, "motivo": "sin configurar", "triado": False, "items": []})

    def test_cada_correo_lleva_la_forma_de_la_bandeja_de_entrada(self):
        ctx = contexto_vacio(self)
        f = escribir(ctx.raiz.parent, "correos.json", json.dumps(CORREOS))
        ctx.conf["gmail"] = {"activo": True, "archivo": str(f)}
        c = panel.modelo(ctx)["correo"]
        self.assertEqual((c["ok"], c["no_leidos"], c["triado"]), (True, 5, False))
        self.assertEqual([m["id"] for m in c["items"]], [1, 2, 3, 4, 5])
        self.assertEqual(c["items"][0], {"id": 1, "m": "v", "de": "Hoy con hora", "as": "A", "r": "", "h": "08:15", "hist": "", "b": ""})
        self.assertEqual([m["h"] for m in c["items"]], ["08:15", "hoy", "ayer", "2 nov", "07:00"])

    def test_un_fichero_roto_explica_el_motivo(self):
        ctx = contexto_vacio(self)
        ctx.conf["gmail"] = {"activo": True, "archivo": str(ctx.raiz.parent / "no-existe.json")}
        c = panel.modelo(ctx)["correo"]
        self.assertEqual((c["ok"], c["items"]), (False, []))
        self.assertIn("no-existe.json", c["motivo"])

    def test_en_la_demo_los_de_hoy_traen_su_hora_y_los_de_antes_su_dia(self):
        c = panel.modelo(contexto_demo(self))["correo"]
        self.assertEqual((c["ok"], c["no_leidos"], len(c["items"])), (True, 9, 6))
        self.assertEqual([m["h"] for m in c["items"]], ["08:42", "07:15", "ayer", "ayer", "2 nov", "1 nov"])


class TestStats(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        conocimiento(self.ctx)

    def test_el_embudo_pasa_a_las_cifras_de_la_pantalla(self):
        s = panel.modelo(self.ctx)["stats"]
        self.assertEqual(s["conocimiento"], {"captado": 3, "revisado": 1, "util": 1, "wiki": 3, "descartado": 0, "hoy": 1,
                                             "pendientes": 2, "prompts": 0, "repos": 0})
        self.assertEqual(s["bandeja"], {"captados": 3, "utiles": 1, "por_revisar": 2, "descartados": 0})

    def test_lo_descartado_sale_de_los_pendientes_y_no_cuenta_como_util(self):
        registro.apuntar(self.ctx, accion="raw_descartado", archivo="Kb-vault/raw/inbox/idea.md")
        s = panel.modelo(self.ctx, forzar=True)["stats"]
        self.assertEqual(s["conocimiento"], {"captado": 3, "revisado": 2, "util": 1, "wiki": 3, "descartado": 1, "hoy": 0,
                                             "pendientes": 1, "prompts": 0, "repos": 0})
        self.assertEqual(s["bandeja"], {"captados": 3, "utiles": 1, "por_revisar": 1, "descartados": 1})

    def test_descartar_dos_veces_lo_mismo_cuenta_una(self):
        for _ in range(2):
            registro.apuntar(self.ctx, accion="raw_descartado", archivo="Kb-vault/raw/inbox/idea.md")
        self.assertEqual(panel.modelo(self.ctx, forzar=True)["stats"]["conocimiento"]["descartado"], 1)

    def test_las_cifras_de_la_demo(self):
        s = panel.modelo(contexto_demo(self))["stats"]
        self.assertEqual(s["conocimiento"], {"captado": 17, "revisado": 11, "util": 10, "wiki": 9, "descartado": 1, "hoy": 0,
                                             "pendientes": 6, "prompts": 5, "repos": 2})
        self.assertEqual(s["bandeja"], {"captados": 17, "utiles": 10, "por_revisar": 6, "descartados": 1})


class TestNotas(unittest.TestCase):
    def test_van_de_la_mas_nueva_a_la_mas_vieja_con_su_area(self):
        ctx = contexto_vacio(self)
        propios(ctx, notas=[{"id": "n1", "t": "Primera", "c": "2026-11-01T09:00", "ar": "trabajo"},
                            {"id": "n2", "t": "Tercera", "c": "2026-11-03T18:20", "ar": "salud"},
                            {"id": "n3", "t": "Segunda", "c": "2026-11-02T08:00"}])
        n = panel.modelo(ctx)["notas"]
        self.assertEqual([(x["id"], x["ar"]) for x in n], [("n2", "salud"), ("n3", "personal"), ("n1", "trabajo")])
        self.assertEqual(n[0], {"id": "n2", "t": "Tercera", "ar": "salud", "c": "2026-11-03T18:20"})

    def test_un_apunte_nuevo_sale_el_primero(self):
        ctx = contexto_vacio(self)
        reloj = Reloj(ctx)
        datos.nota_nueva(ctx, "Primera idea", "estudio")
        reloj.avanzar(minutes=5)
        datos.nota_nueva(ctx, "Segunda idea")
        self.assertEqual([(n["t"], n["ar"]) for n in panel.modelo(ctx)["notas"]], [("Segunda idea", "personal"), ("Primera idea", "estudio")])

    def test_las_de_la_demo(self):
        n = panel.modelo(contexto_demo(self))["notas"]
        self.assertEqual([x["id"] for x in n], ["ndemo05", "ndemo03", "ndemo04", "ndemo02", "ndemo01", "ndemo06"])


class TestCache(unittest.TestCase):
    def test_lo_propio_se_lee_siempre_y_las_bovedas_se_cachean(self):
        ctx = contexto_vacio(self, bovedas=("Libre-vault",))
        tareas = ctx.raiz / "Libre-vault"
        escribir(tareas, "tareas.md", "- [ ] Una 📅 2026-11-04\n")
        self.assertEqual([t["x"] for t in panel.modelo(ctx)["tareas"]], ["Una"])
        escribir(tareas, "tareas.md", "- [ ] Una 📅 2026-11-04\n- [ ] Otra 📅 2026-11-04\n")
        datos.tarea_nueva(ctx, "Propia")
        self.assertEqual([t["x"] for t in panel.modelo(ctx)["tareas"]], ["Una", "Propia"])
        self.assertEqual([t["x"] for t in panel.modelo(ctx, forzar=True)["tareas"]], ["Una", "Otra", "Propia"])


class TestNoMuta(unittest.TestCase):
    def test_romper_el_modelo_no_rompe_la_cache_de_estado(self):
        ctx = contexto_demo(self)
        antes = copy.deepcopy(estado_cache(ctx))
        vaciar(panel.modelo(ctx))
        self.assertEqual(estado_cache(ctx), antes)

    def test_dos_llamadas_dan_lo_mismo(self):
        ctx = contexto_demo(self)
        Reloj(ctx)
        self.assertEqual(panel.modelo(ctx), panel.modelo(ctx))


class TestSinEscribir(unittest.TestCase):
    def test_leer_en_la_demo_no_toca_ningun_fichero(self):
        ctx = contexto_demo(self)
        antes = instantanea(ctx.raiz, ctx.datos, ctx.aqui)
        panel.modelo(ctx)
        panel.modelo(ctx, forzar=True)
        self.assertEqual(instantanea(ctx.raiz, ctx.datos, ctx.aqui), antes)

    def test_sin_fichero_propio_leer_no_lo_crea(self):
        ctx = contexto_vacio(self, bovedas=("Proy-vault", "Libre-vault"))
        proyecto(ctx)
        conocimiento(ctx)
        antes = instantanea(ctx.raiz)
        panel.modelo(ctx)
        self.assertEqual(instantanea(ctx.raiz), antes)
        self.assertFalse(ctx.datos.exists())


class TestModeloVacio(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        Reloj(self.ctx)
        self.m = panel.modelo(self.ctx)

    def test_tiene_exactamente_las_claves_del_contrato(self):
        self.assertEqual(sorted(self.m), CLAVES)

    def test_lo_basico(self):
        self.assertEqual((self.m["fuente"], self.m["hoy"], self.m["generado"]), ("real", "2026-11-04", "2026-11-04T10:00:00"))

    def test_trae_las_seis_areas_por_defecto(self):
        self.assertEqual([a["id"] for a in self.m["areas"]], list(datos.AREAS))
        self.assertEqual(sorted(self.m["areas"][0]), ["id", "largo", "meta", "n", "objetivos", "plazo", "prog", "tipo"])
        self.assertEqual({a["meta"] for a in self.m["areas"]}, {"Por definir"})

    def test_sin_nada_todo_esta_vacio_o_a_cero(self):
        m = self.m
        self.assertEqual((m["tareas"], m["hechas_hoy"], m["notas"], m["proyectos"], m["eventos"]), ([], [], [], [], {}))
        self.assertEqual(m["puntuacion"], {"total": 0, "tareas": 0, "foco": 0, "hab": 0, "ent": 0})
        self.assertEqual(m["foco"], {"hist_hoy": [], "activo": None, "min_hoy": 0, "sesiones_hoy": 0})
        self.assertIsNone(m["ahora"]["tarea"])
        self.assertEqual(m["semana"]["resumen"]["atascado"], ["Nada atascado"])

    def test_se_puede_mandar_como_json_sin_perder_nada(self):
        self.assertEqual(json.loads(json.dumps(self.m)), self.m)


class TestModeloDeLaDemo(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_demo(self)
        Reloj(self.ctx)
        self.m = panel.modelo(self.ctx)

    def test_tiene_exactamente_las_claves_del_contrato(self):
        self.assertEqual(sorted(self.m), CLAVES)
        self.assertEqual((self.m["fuente"], self.m["hoy"]), ("demo", "2026-11-04"))

    def test_lo_que_viene_de_estado_pasa_sin_cambios(self):
        e = estado_cache(self.ctx)
        self.assertEqual((self.m["decidir"], self.m["bandeja"], self.m["conocimiento"], self.m["biblia"]),
                         (e["decidir"], e["bandeja"], e["conocimiento"], e["biblia"]))
        sin_enrutador = [m for m in self.m["motores"] if m[0] not in ("ChatGPT", "Antigravity")]
        self.assertEqual([m[0] for m in sin_enrutador], [m[0] for m in e["ia"]["motores"]])
        self.assertEqual([m for m in sin_enrutador if m[0] != "Claude"], [m for m in e["ia"]["motores"] if m[0] != "Claude"])
        self.assertEqual([m[0] for m in self.m["motores"]][1:4], ["Claude", "ChatGPT", "Antigravity"])
        self.assertEqual(self.m["fuentes"], e["fuentes"])

    def test_las_areas_son_las_de_los_datos_propios(self):
        self.assertEqual(self.m["areas"], datos.cargar(self.ctx)["areas"])
        self.assertEqual({a["id"]: a["prog"] for a in self.m["areas"]},
                         {"trabajo": 60, "cliente": 40, "salud": 70, "estudio": 55, "personal": 30, "finanzas": 0})

    def test_las_referencias_cuadran_entre_si(self):
        ids = [t["id"] for t in self.m["tareas"]]
        self.assertTrue(all(t["col"] in "vhsa" and t["ar"] in datos.AREAS for t in self.m["tareas"]))
        self.assertTrue(set(self.m["hechas_hoy"]) <= set(ids))
        self.assertIn(self.m["ahora"]["tarea"]["id"], ids)
        self.assertTrue(all(h["ar"] in datos.AREAS for h in self.m["habitos"]))
        self.assertEqual(len({h["id"] for h in self.m["habitos"]}), len(self.m["habitos"]))

    def test_se_puede_mandar_como_json_sin_perder_nada(self):
        self.assertEqual(json.loads(json.dumps(self.m)), self.m)


if __name__ == "__main__":
    unittest.main()
