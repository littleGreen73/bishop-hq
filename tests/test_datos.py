"""Datos propios: normalización, archivo atómico, hábitos, apuntes, tareas sueltas y sesiones de foco."""
import json
import os
import threading
import unittest
from datetime import date, datetime
from unittest import mock

from mother_hq import datos

from .ayuda import HOY, Reloj, contexto_vacio, instantanea


def preparar(test, **conf):
    ctx = contexto_vacio(test, **conf)
    return ctx, Reloj(ctx)


def poner(ctx, contenido):
    """Deja un estado.json hecho a mano (dict → JSON; bytes → tal cual)."""
    ctx.datos.mkdir(parents=True, exist_ok=True)
    p = datos.ruta(ctx)
    p.write_bytes(contenido if isinstance(contenido, bytes) else json.dumps(contenido).encode("utf-8"))
    return p


def leido(ctx):
    return json.loads(datos.ruta(ctx).read_text(encoding="utf-8"))


def corruptos(ctx):
    return sorted(ctx.datos.glob("estado.corrupto-*.json"))


class OsFalso:
    """Hace que os.replace falle las primeras veces, como cuando un antivirus tiene el archivo abierto."""

    def __init__(self, fallos):
        self.fallos, self.llamadas = fallos, 0

    def __getattr__(self, nombre):
        return getattr(os, nombre)

    def replace(self, origen, destino):
        self.llamadas += 1
        if self.llamadas <= self.fallos:
            raise PermissionError("en uso")
        return os.replace(origen, destino)


class TestPorDefecto(unittest.TestCase):
    def test_sin_archivo_hay_valores_por_defecto_y_no_se_escribe_nada(self):
        ctx, _ = preparar(self)
        d = datos.cargar(ctx)
        self.assertEqual([a["id"] for a in d["areas"]], list(datos.AREAS))
        self.assertEqual([h["n"] for h in d["habitos"]][:2], ["Entreno", "Macros apuntadas"])
        self.assertEqual(len(d["habitos"]), 6)
        self.assertTrue(d["habitos"][0]["entreno"])
        self.assertEqual(d["habitos"][0]["meta_semana"], datos.META_ENTRENOS)
        self.assertEqual((d["tareas"], d["notas"], d["foco"]), ([], [], {"hist": [], "activo": None}))
        self.assertFalse(ctx.datos.exists())

    def test_las_areas_por_defecto_no_tienen_meta_inventada(self):
        d = datos.cargar(preparar(self)[0])
        for a in d["areas"]:
            self.assertEqual((a["meta"], a["prog"], a["plazo"]), ("Por definir", 0, "—"))
        self.assertEqual({a["id"]: a["tipo"] for a in d["areas"]}["finanzas"], "PENDIENTE")

    def test_cada_carga_devuelve_una_copia_independiente(self):
        ctx, _ = preparar(self)
        a = datos.cargar(ctx)
        a["habitos"].clear()
        self.assertEqual(len(datos.cargar(ctx)["habitos"]), 6)

    def test_una_lista_de_habitos_vacia_se_respeta(self):
        ctx, _ = preparar(self)
        poner(ctx, {"habitos": []})
        self.assertEqual(datos.cargar(ctx)["habitos"], [])


class TestNormalizar(unittest.TestCase):
    def test_lo_invalido_se_descarta_sin_fallar(self):
        d = datos.normalizar({
            "areas": [{"id": "inventada", "n": "x"}, {"id": "salud", "n": "  Mi   salud ", "tipo": "RARO", "meta": "x" * 500,
                                                      "prog": 250, "plazo": 7}, "basura", None],
            "habitos": [{"id": 1, "n": "A", "ar": "nada", "dias": ["2026-11-03", "2026-11-03", "no", "2026-02-30", 5, "2026-11-01"]},
                        {"id": 1, "n": "B"}, {"id": True, "n": "C"}, {"n": ""}, "x", {"id": 9, "n": "D", "meta_semana": 99}],
            "tareas": [{"id": "u-1", "x": "Hacer", "min": 9999, "due": "mañana", "hecha": "sí"}, {"id": "u-1", "x": "Repetida"},
                       {"x": "Sin id"}, {"id": "u-2", "x": ""}],
            "notas": [{"id": "n1", "t": "Hola", "c": "2026-11-04T09:30"}, {"id": "n2", "t": "Sin fecha", "c": "ayer"},
                      {"id": "n1", "t": "Duplicada", "c": "2026-11-04T09:31"}, {"t": "Sin id", "c": "2026-11-04T09:31"}],
            "foco": {"hist": [{"t": "Bien", "ar": "estudio", "min": 25, "fecha": "2026-11-03", "h": "10:00"},
                              {"t": "Sin fecha", "min": 25}, {"t": "Hora rara", "fecha": "2026-11-03", "h": "25:99", "min": 0}],
                     "activo": {"t": "x", "ini": "2026-11-04T10:00:00", "fin": "2026-11-04T09:00:00"}}})
        salud = d["areas"][2]
        self.assertEqual([a["id"] for a in d["areas"]], list(datos.AREAS))
        self.assertEqual((salud["n"], salud["tipo"], len(salud["meta"]), salud["prog"], salud["plazo"]),
                         ("Mi salud", "PERSONAL", 140, 100, "—"))
        a, b, c, e = d["habitos"]
        self.assertEqual((a["id"], a["ar"], a["dias"]), (1, "personal", ["2026-11-01", "2026-11-03"]))
        self.assertEqual((b["n"], c["n"], e["n"]), ("B", "C", "D"))
        self.assertEqual(len({h["id"] for h in d["habitos"]}), 4)
        self.assertEqual(e["meta_semana"], 7)
        self.assertEqual(len(d["tareas"]), 1)
        t = d["tareas"][0]
        self.assertEqual((t["min"], t["due"], t["hecha"], t["hecha_en"], t["p"]), (datos.TAREA_MAX, "", False, "", "Madre CG"))
        self.assertEqual([n["id"] for n in d["notas"]], ["n1"])
        self.assertEqual([(s["t"], s["h"], s["min"]) for s in d["foco"]["hist"]], [("Bien", "10:00", 25), ("Hora rara", "00:00", 1)])
        self.assertIsNone(d["foco"]["activo"])

    def test_los_ids_de_habito_que_faltan_o_se_repiten_toman_el_siguiente_libre(self):
        d = datos.normalizar({"habitos": [{"id": 4, "n": "A"}, {"n": "B"}, {"id": "4", "n": "C"}, {"id": "dormir", "n": "D"}]})
        self.assertEqual([h["id"] for h in d["habitos"]], [4, 5, 6, "dormir"])

    def test_solo_un_habito_cuenta_como_entreno(self):
        d = datos.normalizar({"habitos": [{"id": 1, "n": "A", "entreno": True}, {"id": 2, "n": "B", "entreno": True}]})
        self.assertEqual([h.get("entreno") for h in d["habitos"]], [True, None])

    def test_se_conservan_las_claves_que_no_conoce(self):
        d = datos.normalizar({"mis_cosas": {"a": 1}, "version": 7})
        self.assertEqual(d["mis_cosas"], {"a": 1})
        self.assertEqual(d["version"], datos.VERSION)

    def test_los_textos_largos_de_un_archivo_a_mano_se_recortan(self):
        d = datos.normalizar({"notas": [{"id": "n1", "t": "x" * 900, "c": "2026-11-04T09:30"}]})
        self.assertEqual(len(d["notas"][0]["t"]), datos.MAX_NOTA)

    def test_los_booleanos_no_valen_como_numeros(self):
        d = datos.normalizar({"areas": [{"id": "salud", "prog": True}], "tareas": [{"id": "u-1", "x": "A", "min": True}]})
        self.assertEqual(d["areas"][2]["prog"], 0)
        self.assertEqual(d["tareas"][0]["min"], 25)


class TestArchivo(unittest.TestCase):
    def test_guardar_crea_la_carpeta_y_no_deja_temporales(self):
        ctx, _ = preparar(self)
        datos.guardar(ctx, datos.cargar(ctx))
        self.assertEqual(sorted(p.name for p in ctx.datos.iterdir()), ["estado.json"])
        self.assertEqual(leido(ctx)["version"], datos.VERSION)

    def test_el_json_es_legible_a_mano(self):
        ctx, _ = preparar(self)
        d = datos.cargar(ctx)
        d["habitos"][0]["dias"] = ["2026-11-01", "2026-11-02", "2026-11-03"]
        datos.guardar(ctx, d)
        texto = datos.ruta(ctx).read_text(encoding="utf-8")
        self.assertIn('"dias": ["2026-11-01", "2026-11-02", "2026-11-03"]', texto)
        self.assertIn('"meta": "Por definir"', texto)
        self.assertTrue(texto.endswith("\n"))
        self.assertEqual(json.loads(texto)["habitos"][0]["dias"][2], "2026-11-03")

    def test_la_copia_es_la_ultima_version_valida(self):
        ctx, _ = preparar(self)
        d = datos.cargar(ctx)
        datos.guardar(ctx, d)
        self.assertFalse((ctx.datos / "estado.json.bak").exists())
        d["notas"].append({"id": "n1", "t": "Hola", "c": "2026-11-04T09:30", "ar": "personal"})
        datos.guardar(ctx, d)
        self.assertEqual(json.loads((ctx.datos / "estado.json.bak").read_text(encoding="utf-8"))["notas"], [])
        self.assertEqual(len(leido(ctx)["notas"]), 1)

    def test_un_archivo_roto_no_pisa_una_copia_buena(self):
        ctx, _ = preparar(self)
        datos.guardar(ctx, datos.cargar(ctx))
        d = datos.cargar(ctx)
        datos.guardar(ctx, d)
        buena = (ctx.datos / "estado.json.bak").read_bytes()
        datos.ruta(ctx).write_bytes(b"{roto")
        datos.guardar(ctx, d)
        self.assertEqual((ctx.datos / "estado.json.bak").read_bytes(), buena)
        self.assertEqual(leido(ctx)["version"], datos.VERSION)

    def test_un_cambio_que_no_cambia_nada_no_crea_el_archivo(self):
        ctx, _ = preparar(self)
        self.assertIsNone(datos.foco_cerrar(ctx))
        self.assertFalse(datos.nota_borrar(ctx, "n-que-no-existe"))
        self.assertFalse(ctx.datos.exists())

    def test_el_primer_cambio_real_guarda_tambien_los_habitos_por_defecto(self):
        ctx, _ = preparar(self)
        datos.nota_nueva(ctx, "Una nota")
        d = leido(ctx)
        self.assertEqual(len(d["habitos"]), 6)
        self.assertEqual(len(d["notas"]), 1)

    def test_no_reescribe_si_nada_cambia(self):
        ctx, _ = preparar(self)
        datos.nota_nueva(ctx, "Una nota")
        antes = instantanea(ctx.datos)
        datos.nota_borrar(ctx, "no-existe")
        datos.foco_cerrar(ctx)
        self.assertEqual(instantanea(ctx.datos), antes)

    def test_leer_no_escribe(self):
        ctx, _ = preparar(self)
        datos.nota_nueva(ctx, "Una nota")
        antes = instantanea(ctx.datos)
        datos.cargar(ctx)
        datos.foco_por_avisar(ctx)
        self.assertEqual(instantanea(ctx.datos), antes)

    def test_se_lee_con_marca_de_orden_de_bytes(self):
        ctx, _ = preparar(self)
        poner(ctx, b"\xef\xbb\xbf" + json.dumps({"notas": [{"id": "n1", "t": "Hola", "c": "2026-11-04T09:30"}]}).encode("utf-8"))
        self.assertEqual(datos.cargar(ctx)["notas"][0]["t"], "Hola")

    def test_reintenta_si_windows_tiene_el_archivo_ocupado(self):
        ctx, _ = preparar(self)
        falso = OsFalso(2)
        with mock.patch.object(datos, "os", falso):
            datos.nota_nueva(ctx, "Con reintentos")
        self.assertEqual(falso.llamadas, 3)
        self.assertEqual(leido(ctx)["notas"][0]["t"], "Con reintentos")
        self.assertEqual(sorted(p.name for p in ctx.datos.iterdir()), ["estado.json"])

    def test_si_siempre_esta_ocupado_falla_y_no_deja_basura(self):
        ctx, _ = preparar(self)
        with mock.patch.object(datos, "os", OsFalso(99)):
            with self.assertRaises(PermissionError):
                datos.nota_nueva(ctx, "Imposible")
        self.assertEqual(list(ctx.datos.iterdir()) if ctx.datos.exists() else [], [])


class TestReparacion(unittest.TestCase):
    def test_un_archivo_roto_se_aparta_y_se_usan_los_valores_por_defecto(self):
        ctx, _ = preparar(self)
        p = poner(ctx, b"{esto no es json")
        d = datos.cargar(ctx)
        self.assertEqual(len(d["habitos"]), 6)
        self.assertFalse(p.exists())
        (apartado,) = corruptos(ctx)
        self.assertEqual(apartado.read_bytes(), b"{esto no es json")

    def test_un_archivo_que_no_es_un_objeto_tambien_se_aparta(self):
        ctx, _ = preparar(self)
        poner(ctx, b"[1, 2, 3]")
        datos.cargar(ctx)
        self.assertEqual(len(corruptos(ctx)), 1)

    def test_si_hay_copia_valida_se_restaura(self):
        ctx, _ = preparar(self)
        datos.nota_nueva(ctx, "Primera")
        datos.nota_nueva(ctx, "Segunda")
        datos.ruta(ctx).write_bytes(b"\x00\x01 basura")
        d = datos.cargar(ctx)
        self.assertEqual([n["t"] for n in d["notas"]], ["Primera"])
        self.assertEqual(len(leido(ctx)["notas"]), 1)
        self.assertEqual(len(corruptos(ctx)), 1)

    def test_una_copia_rota_no_se_usa(self):
        ctx, _ = preparar(self)
        poner(ctx, b"{roto")
        (ctx.datos / "estado.json.bak").write_bytes(b"{tambien roto")
        d = datos.cargar(ctx)
        self.assertEqual(d["notas"], [])
        self.assertFalse(datos.ruta(ctx).exists())

    def test_dos_roturas_seguidas_no_se_pisan(self):
        ctx, _ = preparar(self)
        poner(ctx, b"{uno")
        datos.cargar(ctx)
        poner(ctx, b"{dos")
        datos.cargar(ctx)
        self.assertEqual(sorted(p.read_bytes() for p in corruptos(ctx)), [b"{dos", b"{uno"])

    def test_si_no_se_puede_apartar_se_avisa(self):
        ctx, _ = preparar(self)
        poner(ctx, b"{roto")
        with mock.patch.object(datos, "_reemplazar", side_effect=PermissionError("bloqueado")):
            with self.assertRaises(RuntimeError) as e:
                datos.cargar(ctx)
        self.assertIn("estado.json", str(e.exception))


class TestHabitos(unittest.TestCase):
    def test_marcar_es_idempotente_y_solo_afecta_a_hoy(self):
        ctx, _ = preparar(self)
        h = datos.habito_marcar(ctx, 2, True)
        self.assertEqual((h["n"], h["hoy"], h["racha"], h["mes"]), ("Macros apuntadas", True, 1, 1))
        datos.habito_marcar(ctx, 2, True)
        self.assertEqual(leido(ctx)["habitos"][1]["dias"], [HOY.isoformat()])
        h = datos.habito_marcar(ctx, 2, False)
        self.assertEqual((h["hoy"], h["racha"], h["mes"]), (False, 0, 0))
        self.assertEqual(leido(ctx)["habitos"][1]["dias"], [])

    def test_el_id_puede_llegar_como_texto(self):
        ctx, _ = preparar(self)
        self.assertTrue(datos.habito_marcar(ctx, "3", True)["hoy"])

    def test_ids_y_valores_que_no_valen(self):
        ctx, _ = preparar(self)
        for malo in (99, "nada", None, True, [1], {"id": 1}):
            with self.assertRaises(ValueError, msg=repr(malo)):
                datos.habito_marcar(ctx, malo, True)
        for malo in ("true", 1, None):
            with self.assertRaises(ValueError, msg=repr(malo)):
                datos.habito_marcar(ctx, 1, malo)
        self.assertFalse(ctx.datos.exists())

    def test_racha_seguida_hasta_hoy(self):
        ctx, _ = preparar(self)
        poner(ctx, {"habitos": [{"id": 1, "n": "A", "dias": ["2026-11-01", "2026-11-02", "2026-11-03"]}]})
        h = datos.habito_marcar(ctx, 1, True)
        self.assertEqual((h["racha"], h["hoy"], h["mes"]), (4, True, 4))

    def test_la_racha_sigue_viva_hasta_ayer_aunque_hoy_no_este_hecho(self):
        h = {"dias": ["2026-11-01", "2026-11-02", "2026-11-03"]}
        self.assertEqual(datos.estadisticas(h, HOY), {"racha": 3, "hoy": False, "mes": 3})

    def test_un_dia_en_blanco_corta_la_racha(self):
        h = {"dias": ["2026-10-30", "2026-11-01", "2026-11-04"]}
        self.assertEqual(datos.estadisticas(h, HOY), {"racha": 1, "hoy": True, "mes": 3})
        self.assertEqual(datos.estadisticas({"dias": ["2026-10-30"]}, HOY)["racha"], 0)

    def test_el_mes_cuenta_los_ultimos_30_dias_con_hoy(self):
        dias = [date(2026, 11, 4).toordinal() - i for i in (0, 29, 30, 45)]
        h = {"dias": [date.fromordinal(n).isoformat() for n in dias]}
        self.assertEqual(datos.estadisticas(h, HOY)["mes"], 2)

    def test_hoy_sale_del_reloj(self):
        ctx, reloj = preparar(self)
        datos.habito_marcar(ctx, 1, True)
        reloj.avanzar(days=1)
        self.assertFalse(datos.estadisticas(datos.cargar(ctx)["habitos"][0], ctx.hoy())["hoy"])
        h = datos.habito_marcar(ctx, 1, True)
        self.assertEqual((h["racha"], h["dias"]), (2, ["2026-11-04", "2026-11-05"]))


class TestApuntes(unittest.TestCase):
    def test_nueva_nota(self):
        ctx, _ = preparar(self)
        n = datos.nota_nueva(ctx, "  Comprar\n  pan  ", "salud")
        self.assertEqual((n["t"], n["ar"], n["c"]), ("Comprar pan", "salud", "2026-11-04T10:00"))
        self.assertRegex(n["id"], r"^n[0-9a-z]+$")
        self.assertEqual(leido(ctx)["notas"], [n])
        self.assertEqual(datos.nota_nueva(ctx, "Otra")["ar"], "personal")

    def test_los_ids_no_se_repiten_aunque_el_reloj_no_avance(self):
        ctx, _ = preparar(self)
        ids = [datos.nota_nueva(ctx, "Nota %d" % i)["id"] for i in range(4)]
        self.assertEqual(len(set(ids)), 4)

    def test_lo_que_se_pide_se_rechaza_no_se_recorta(self):
        ctx, _ = preparar(self)
        for malo, parte in (("", "Escribe la nota"), ("  \n ", "Escribe la nota"), (None, "Escribe la nota"), (5, "Escribe la nota"),
                            ("x" * (datos.MAX_NOTA + 1), "Máximo 500")):
            with self.assertRaises(ValueError, msg=repr(malo)) as e:
                datos.nota_nueva(ctx, malo)
            self.assertIn(parte, str(e.exception))
        with self.assertRaises(ValueError):
            datos.nota_nueva(ctx, "Hola", "inventada")
        with self.assertRaises(ValueError):
            datos.nota_nueva(ctx, "Hola", 7)
        self.assertEqual(len(datos.nota_nueva(ctx, "x" * datos.MAX_NOTA)["t"]), datos.MAX_NOTA)
        self.assertEqual(len(datos.cargar(ctx)["notas"]), 1)

    def test_borrar(self):
        ctx, _ = preparar(self)
        a, b = datos.nota_nueva(ctx, "A"), datos.nota_nueva(ctx, "B")
        self.assertTrue(datos.nota_borrar(ctx, a["id"]))
        self.assertFalse(datos.nota_borrar(ctx, a["id"]))
        self.assertEqual([n["id"] for n in datos.cargar(ctx)["notas"]], [b["id"]])
        for malo in ("", None, 3):
            with self.assertRaises(ValueError):
                datos.nota_borrar(ctx, malo)

    def test_hay_un_tope_de_apuntes(self):
        ctx, _ = preparar(self)
        with mock.patch.object(datos, "MAX_ELEMENTOS", 2):
            datos.nota_nueva(ctx, "A")
            datos.nota_nueva(ctx, "B")
            with self.assertRaises(ValueError) as e:
                datos.nota_nueva(ctx, "C")
        self.assertIn("demasiados", str(e.exception))

    def test_varios_hilos_escribiendo_no_pierden_nada(self):
        ctx = contexto_vacio(self)
        errores = []

        def poner_notas(hilo):
            try:
                for i in range(5):
                    datos.nota_nueva(ctx, "hilo %d nota %d" % (hilo, i))
            except Exception as e:      # noqa: BLE001 - se comprueba abajo
                errores.append(e)
        hilos = [threading.Thread(target=poner_notas, args=(i,)) for i in range(8)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(60)
        self.assertEqual(errores, [])
        notas = leido(ctx)["notas"]
        self.assertEqual(len(notas), 40)
        self.assertEqual(len({n["id"] for n in notas}), 40)


class TestTareasPropias(unittest.TestCase):
    def test_nueva_tarea(self):
        ctx, _ = preparar(self)
        t = datos.tarea_nueva(ctx, "  Llamar  al banco ", "finanzas", 15, "2026-11-06", "Telegram", True)
        self.assertEqual((t["x"], t["ar"], t["min"], t["due"], t["p"], t["voz"], t["hecha"], t["creada"]),
                         ("Llamar al banco", "finanzas", 15, "2026-11-06", "Telegram", True, False, "2026-11-04"))
        self.assertRegex(t["id"], r"^u-[0-9a-z]+$")
        self.assertEqual(leido(ctx)["tareas"], [t])

    def test_valores_por_defecto(self):
        t = datos.tarea_nueva(preparar(self)[0], "Algo")
        self.assertEqual((t["ar"], t["min"], t["due"], t["p"], t["voz"]), ("personal", 25, "", "Madre CG", False))

    def test_lo_que_se_pide_se_rechaza(self):
        ctx, _ = preparar(self)
        casos = (dict(texto=""), dict(texto="x" * (datos.MAX_TEXTO + 1)), dict(texto="A", area="otra"), dict(texto="A", minutos=0),
                 dict(texto="A", minutos=datos.TAREA_MAX + 1), dict(texto="A", minutos=True), dict(texto="A", minutos="25"),
                 dict(texto="A", minutos=2.5), dict(texto="A", due="mañana"), dict(texto="A", due="2026-02-30"),
                 dict(texto="A", due="2026-1-5"), dict(texto="A", voz="sí"))
        for c in casos:
            with self.assertRaises(ValueError, msg=repr(c)):
                datos.tarea_nueva(ctx, **c)
        self.assertFalse(ctx.datos.exists())

    def test_hecha_guarda_el_dia_y_no_lo_cambia_al_repetir(self):
        ctx, reloj = preparar(self)
        t = datos.tarea_nueva(ctx, "A")
        h = datos.tarea_hecha(ctx, t["id"], True)
        self.assertEqual((h["hecha"], h["hecha_en"]), (True, "2026-11-04"))
        reloj.avanzar(days=2)
        self.assertEqual(datos.tarea_hecha(ctx, t["id"], True)["hecha_en"], "2026-11-04")
        h = datos.tarea_hecha(ctx, t["id"], False)
        self.assertEqual((h["hecha"], h["hecha_en"]), (False, ""))
        self.assertEqual(datos.tarea_hecha(ctx, t["id"], True)["hecha_en"], "2026-11-06")

    def test_tareas_que_no_existen_o_valores_malos(self):
        ctx, _ = preparar(self)
        t = datos.tarea_nueva(ctx, "A")
        for malo in ("u-nada", None, 4, ["x"]):
            with self.assertRaises(ValueError, msg=repr(malo)):
                datos.tarea_hecha(ctx, malo, True)
        with self.assertRaises(ValueError):
            datos.tarea_hecha(ctx, t["id"], "true")

    def test_hay_un_tope_de_tareas(self):
        ctx, _ = preparar(self)
        with mock.patch.object(datos, "MAX_ELEMENTOS", 1):
            datos.tarea_nueva(ctx, "A")
            with self.assertRaises(ValueError):
                datos.tarea_nueva(ctx, "B")


class TestFoco(unittest.TestCase):
    def test_iniciar_y_ver_cuanto_queda(self):
        ctx, reloj = preparar(self)
        a = datos.foco_iniciar(ctx, "Escribir el informe", "estudio", 25, "telegram")
        self.assertEqual((a["t"], a["ar"], a["min"], a["origen"]), ("Escribir el informe", "estudio", 25, "telegram"))
        self.assertEqual((a["ini"], a["fin"]), ("2026-11-04T10:00:00", "2026-11-04T10:25:00"))
        self.assertEqual(datos.restante(a, reloj.cuando), 25 * 60)
        reloj.avanzar(minutes=10, seconds=30)
        self.assertEqual(datos.restante(datos.cargar(ctx)["foco"]["activo"], reloj.cuando), 14 * 60 + 30)

    def test_valores_por_defecto(self):
        a = datos.foco_iniciar(preparar(self)[0])
        self.assertEqual((a["t"], a["ar"], a["min"], a["origen"]), ("Sesión libre", "trabajo", 25, "panel"))

    def test_los_segundos_sueltos_del_reloj_no_cuentan(self):
        ctx, reloj = preparar(self)
        reloj.cuando = datetime(2026, 11, 4, 10, 0, 7, 123456)
        self.assertEqual(datos.foco_iniciar(ctx, minutos=5)["ini"], "2026-11-04T10:00:07")

    def test_no_se_puede_empezar_otra_con_una_en_marcha(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Primera", minutos=25)
        reloj.avanzar(minutes=5)
        with self.assertRaises(ValueError) as e:
            datos.foco_iniciar(ctx, "Segunda")
        self.assertIn("en marcha", str(e.exception))
        self.assertEqual(datos.cargar(ctx)["foco"]["activo"]["t"], "Primera")

    def test_valores_que_no_valen(self):
        ctx, _ = preparar(self)
        for c in (dict(minutos=0), dict(minutos=datos.FOCO_MAX + 1), dict(minutos=True), dict(minutos="25"), dict(area="otra")):
            with self.assertRaises(ValueError, msg=repr(c)):
                datos.foco_iniciar(ctx, **c)
        self.assertFalse(ctx.datos.exists())

    def test_una_sesion_vencida_se_cierra_sola_al_leer_sin_escribir(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Informe", "estudio", 25)
        reloj.avanzar(minutes=40)
        antes = instantanea(ctx.datos)
        d = datos.cargar(ctx)
        self.assertEqual(instantanea(ctx.datos), antes)
        self.assertIsNone(d["foco"]["activo"])
        self.assertEqual(d["foco"]["hist"], [{"t": "Informe", "ar": "estudio", "min": 25, "fecha": "2026-11-04", "h": "10:25"}])
        self.assertIsNotNone(leido(ctx)["foco"]["activo"])

    def test_una_sesion_vencida_se_guarda_cuando_hay_otro_cambio(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Informe", minutos=25)
        reloj.avanzar(minutes=40)
        datos.nota_nueva(ctx, "Algo")
        d = leido(ctx)
        self.assertIsNone(d["foco"]["activo"])
        self.assertEqual(d["foco"]["hist"][0]["h"], "10:25")

    def test_iniciar_otra_tras_vencer_la_anterior_funciona(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Primera", minutos=5)
        reloj.avanzar(minutes=6)
        datos.foco_iniciar(ctx, "Segunda", minutos=5)
        d = datos.cargar(ctx)
        self.assertEqual(([s["t"] for s in d["foco"]["hist"]], d["foco"]["activo"]["t"]), (["Primera"], "Segunda"))

    def test_cerrar_completa_la_anota_aunque_falte_un_poco(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Informe", "estudio", 25)
        reloj.avanzar(minutes=24, seconds=40)
        s = datos.foco_cerrar(ctx)
        self.assertEqual(s, {"t": "Informe", "ar": "estudio", "min": 25, "fecha": "2026-11-04", "h": "10:24"})
        d = leido(ctx)
        self.assertEqual((d["foco"]["activo"], d["foco"]["hist"]), (None, [s]))

    def test_cerrar_antes_de_tiempo_anota_los_minutos_que_llevaba(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Informe", "estudio", 30)
        reloj.avanzar(minutes=10)
        s = datos.foco_cerrar(ctx)
        self.assertEqual(s, {"t": "Informe", "ar": "estudio", "min": 10, "fecha": "2026-11-04", "h": "10:10"})
        self.assertEqual(leido(ctx)["foco"]["hist"], [s])

    def test_los_minutos_de_una_sesion_parada_se_redondean_al_mas_cercano(self):
        for segundos, esperado in ((30, 1), (89, 1), (90, 2), (14 * 60 + 29, 14), (14 * 60 + 30, 15)):
            with self.subTest(segundos=segundos):
                ctx, reloj = preparar(self)
                datos.foco_iniciar(ctx, minutos=25)
                reloj.avanzar(seconds=segundos)
                self.assertEqual(datos.foco_cerrar(ctx)["min"], esperado)

    def test_parar_a_los_pocos_segundos_no_anota_nada(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Informe", minutos=25)
        reloj.avanzar(seconds=29)
        self.assertIsNone(datos.foco_cerrar(ctx))
        d = leido(ctx)
        self.assertEqual((d["foco"]["activo"], d["foco"]["hist"]), (None, []))

    def test_los_minutos_anotados_nunca_pasan_de_los_previstos(self):
        ctx, reloj = preparar(self)
        poner(ctx, {"foco": {"activo": {"t": "Larga", "min": 5, "ini": "2026-11-04T10:00:00", "fin": "2026-11-04T11:00:00"}}})
        reloj.avanzar(minutes=20)
        self.assertEqual(datos.foco_cerrar(ctx)["min"], 5)

    def test_una_sesion_vencida_se_anota_con_los_minutos_previstos(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Informe", minutos=25)
        reloj.avanzar(minutes=40)
        self.assertIsNone(datos.foco_cerrar(ctx))
        self.assertEqual([(s["min"], s["h"]) for s in leido(ctx)["foco"]["hist"]], [(25, "10:25")])

    def test_la_sesion_de_telegram_guarda_el_chat_y_lo_pasa_al_historial(self):
        ctx, reloj = preparar(self)
        a = datos.foco_iniciar(ctx, "Informe", minutos=25, origen="telegram", chat=-1001234)
        self.assertEqual((a["origen"], a["chat"]), ("telegram", -1001234))
        self.assertEqual(leido(ctx)["foco"]["activo"]["chat"], -1001234)
        reloj.avanzar(minutes=5)
        s = datos.foco_cerrar(ctx)
        self.assertEqual((s["origen"], s["chat"], s["min"]), ("telegram", -1001234, 5))
        self.assertEqual(leido(ctx)["foco"]["hist"], [s])

    def test_la_sesion_del_panel_no_deja_ni_origen_ni_chat(self):
        ctx, reloj = preparar(self)
        a = datos.foco_iniciar(ctx, "Informe", minutos=25)
        self.assertNotIn("chat", a)
        reloj.avanzar(minutes=5)
        s = datos.foco_cerrar(ctx)
        self.assertEqual(sorted(s), ["ar", "fecha", "h", "min", "t"])

    def test_el_chat_pasa_al_historial_tambien_cuando_la_sesion_vence(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Informe", minutos=5, origen="telegram", chat=42)
        reloj.avanzar(minutes=6)
        (s,) = datos.cargar(ctx)["foco"]["hist"]
        self.assertEqual((s["origen"], s["chat"], s["min"]), ("telegram", 42, 5))

    def test_un_chat_que_no_es_un_numero_se_rechaza(self):
        ctx, _ = preparar(self)
        for chat in (True, "42", 4.5, [42]):
            with self.assertRaises(ValueError, msg=repr(chat)):
                datos.foco_iniciar(ctx, minutos=5, origen="telegram", chat=chat)
        self.assertFalse(ctx.datos.exists())

    def test_un_chat_roto_en_el_archivo_se_descarta(self):
        ctx, _ = preparar(self)
        poner(ctx, {"foco": {
            "activo": {"t": "A", "min": 5, "ini": "2026-11-04T10:00:00", "fin": "2026-11-04T10:05:00", "chat": True},
            "hist": [{"t": "B", "min": 5, "fecha": "2026-11-03", "h": "10:00", "chat": "7", "origen": "telegram"}]}})
        f = datos.cargar(ctx)["foco"]
        self.assertNotIn("chat", f["activo"])
        self.assertEqual((f["hist"][0]["origen"], "chat" in f["hist"][0]), ("telegram", False))

    def test_parar_la_descarta(self):
        ctx, _ = preparar(self)
        datos.foco_iniciar(ctx, "Informe")
        self.assertIsNone(datos.foco_cerrar(ctx, completa=False))
        d = leido(ctx)
        self.assertEqual((d["foco"]["activo"], d["foco"]["hist"]), (None, []))

    def test_cerrar_sin_sesion_no_hace_nada_y_pide_un_booleano(self):
        ctx, _ = preparar(self)
        self.assertIsNone(datos.foco_cerrar(ctx))
        with self.assertRaises(ValueError):
            datos.foco_cerrar(ctx, completa="si")

    def test_el_historial_tiene_tope(self):
        ctx, _ = preparar(self)
        poner(ctx, {"foco": {"hist": [{"t": "S%d" % i, "min": 5, "fecha": "2026-11-03", "h": "10:00"} for i in range(datos.MAX_HIST + 5)]}})
        hist = datos.cargar(ctx)["foco"]["hist"]
        self.assertEqual((len(hist), hist[-1]["t"]), (datos.MAX_HIST, "S%d" % (datos.MAX_HIST + 4)))


class TestAvisos(unittest.TestCase):
    def test_se_avisa_una_vez(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Informe", minutos=5)
        reloj.avanzar(minutes=7)
        (s,) = datos.foco_por_avisar(ctx)
        self.assertEqual((s["t"], s["h"]), ("Informe", "10:05"))
        datos.foco_avisado(ctx, [datos.clave_sesion(s)])
        self.assertEqual(datos.foco_por_avisar(ctx), [])
        self.assertTrue(leido(ctx)["foco"]["hist"][0]["avisado"])

    def test_las_sesiones_viejas_no_se_avisan(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Informe", minutos=5)
        reloj.avanzar(minutes=5 + datos.VENTANA_AVISO + 1)
        self.assertEqual(datos.foco_por_avisar(ctx), [])

    def test_avisa_de_las_sesiones_de_cualquier_origen(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Desde el móvil", minutos=5, origen="telegram", chat=42)
        reloj.avanzar(minutes=6)
        (s,) = datos.foco_por_avisar(ctx)
        self.assertEqual((s["t"], s["origen"], s["chat"]), ("Desde el móvil", "telegram", 42))

    def test_tambien_avisa_de_las_del_panel_y_dicen_que_lo_son(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Desde el panel", minutos=5)
        reloj.avanzar(minutes=6)
        (s,) = datos.foco_por_avisar(ctx)
        self.assertEqual((s["t"], s.get("origen", "panel"), s.get("chat")), ("Desde el panel", "panel", None))

    def test_avisar_de_una_que_no_existe_no_cambia_nada(self):
        ctx, reloj = preparar(self)
        datos.foco_iniciar(ctx, "Informe", minutos=5)
        reloj.avanzar(minutes=6)
        datos.foco_avisado(ctx, ["2020-01-01T00:00"])
        self.assertEqual(len(datos.foco_por_avisar(ctx)), 1)


if __name__ == "__main__":
    unittest.main()
