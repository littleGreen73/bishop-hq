"""Mappy: bandeja de notas (carpeta en Mac y Windows; Notas de Apple solo en macOS) con propuestas que se eligen a mano."""
import json
import os
import unittest
from datetime import date, datetime
from unittest import mock

from bishop import datos, ia, mappy, registro

from .ayuda import Reloj, ServidorPrueba, contexto_vacio

HOY = date(2026, 12, 11)
SA, SC = mappy.SEP_NOTA, mappy.SEP_CAMPO


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None, mappy={"carpeta": "Bandeja", "notas_apple": False})
        Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))
        self.carpeta = self.ctx.raiz / "Bandeja"
        self.carpeta.mkdir()
        self.kb = self.ctx.raiz / "Kb-vault"
        # fuera de macOS en todas las máquinas: las pruebas no dependen de dónde corren
        p = mock.patch.object(mappy.sys, "platform", "linux")
        p.start()
        self.addCleanup(p.stop)

    def nota(self, nombre, texto, hace=0):
        f = self.carpeta / nombre
        f.write_text(texto, encoding="utf-8")
        t = datetime(2026, 12, 11, 9, 0, 0).timestamp() - hace
        os.utime(str(f), (t, t))
        return f


class TestCarpeta(Base):
    def test_lista_md_txt_y_fotos_la_mas_reciente_primero(self):
        self.nota("vieja.txt", "Llamar al dentista mañana", hace=3600)
        self.nota("nueva.md", "---\nx: 1\n---\n# Idea de charla\n\nSobre agentes.")
        self.nota("foto.jpg", "")
        self.nota("otra.pdf", "no")
        self.nota(".oculta.md", "no")
        r = mappy.listar(self.ctx)
        self.assertEqual([x["id"] for x in r["items"]], ["f:foto.jpg", "f:nueva.md", "f:vieja.txt"])
        nueva = r["items"][1]
        self.assertEqual((nueva["t"], nueva["texto"], nueva["origen"]), ("Idea de charla", "# Idea de charla\n\nSobre agentes.", "carpeta"))
        self.assertTrue(r["items"][0]["imagen"])
        self.assertEqual((r["pendientes"], r["sin_propuesta"]), (3, 3))
        self.assertEqual([f["id"] for f in r["fuentes"]], ["carpeta"])
        self.assertTrue(r["fuentes"][0]["ok"])

    def test_sin_carpeta_configurada_no_hay_fuentes(self):
        self.ctx.conf["mappy"]["carpeta"] = ""
        self.assertEqual(mappy.listar(self.ctx)["fuentes"], [])

    def test_carpeta_que_no_existe_sale_como_fuente_con_error(self):
        self.ctx.conf["mappy"]["carpeta"] = "NoEsta"
        f = mappy.listar(self.ctx)["fuentes"][0]
        self.assertEqual((f["ok"], f["motivo"]), (False, "no existe la carpeta"))

    def test_apagado_no_lee_nada(self):
        self.nota("a.md", "algo")
        self.ctx.conf["mappy"]["activo"] = False
        self.assertEqual(mappy.listar(self.ctx), {"activo": False, "fuentes": [], "items": [], "pendientes": 0, "sin_propuesta": 0})


class TestApple(Base):
    def setUp(self):
        super().setUp()
        self.ctx.conf["mappy"] = {"carpeta": "", "notas_apple": True}
        mappy.sys.platform = "darwin"
        p = mock.patch.object(mappy.shutil, "which", return_value="/usr/bin/osascript")
        p.start()
        self.addCleanup(p.stop)

    def test_lee_la_bandeja_y_quita_el_html(self):
        salida = ("x-coredata://A/ICNote/p1" + SC + "Comprar pan" + SC + "2026-12-10T08:00:00" + SC +
                  "<div>Comprar pan</div><div>y leche &amp; huevos</div>" + SA +
                  "x-coredata://A/ICNote/p2" + SC + "Foto" + SC + "2026-12-11T08:00:00" + SC + "<div><img src='x'></div>" + SA + "\n")
        with mock.patch.object(mappy, "_osascript", return_value=salida) as osa:
            r = mappy.listar(self.ctx)
        self.assertIn('folder "Bandeja"', osa.call_args[0][0])
        self.assertEqual([x["id"] for x in r["items"]], ["a:x-coredata://A/ICNote/p2", "a:x-coredata://A/ICNote/p1"])
        self.assertEqual(r["items"][1]["texto"], "Comprar pan\ny leche & huevos")
        self.assertTrue(r["items"][0]["imagen"])
        self.assertEqual(r["fuentes"][0]["n"], "Notas de Apple · Bandeja")

    def test_un_fallo_de_osascript_sale_en_la_fuente(self):
        with mock.patch.object(mappy, "_osascript", side_effect=RuntimeError("Notas de Apple: sin permiso")):
            f = mappy.listar(self.ctx)["fuentes"][0]
        self.assertEqual((f["ok"], f["motivo"]), (False, "Notas de Apple: sin permiso"))

    def test_nombres_de_carpeta_raros_vuelven_al_valor_por_defecto(self):
        self.ctx.conf["mappy"]["bandeja_apple"] = 'Mala"; do shell script "x'
        with mock.patch.object(mappy, "_osascript", return_value="") as osa:
            mappy.listar(self.ctx)
        self.assertNotIn("do shell script", osa.call_args[0][0])

    def test_resolver_mueve_la_nota_a_procesadas(self):
        salida = "x-coredata://A/ICNote/p1" + SC + "Idea" + SC + "2026-12-10T08:00:00" + SC + "<div>Idea suelta</div>" + SA
        with mock.patch.object(mappy, "_osascript", return_value=salida) as osa:
            mappy.resolver(self.ctx, "a:x-coredata://A/ICNote/p1", "archivar")
        script = osa.call_args[0][0]
        self.assertIn('move note id "x-coredata://A/ICNote/p1" to folder "Procesadas"', script)

    def test_fuera_de_macos_no_se_intenta(self):
        mappy.sys.platform = "win32"
        with mock.patch.object(mappy, "_osascript") as osa:
            mappy.listar(self.ctx)
        osa.assert_not_called()


class TestPropuestas(Base):
    def test_reglas_tarea_con_fecha_y_area(self):
        p = mappy.proponer_por_reglas({"t": "Dentista", "texto": "Llamar al médico mañana", "imagen": False}, HOY)
        self.assertEqual((p["accion"], p["area"], p["fecha"], p["confianza"], p["origen"]), ("tarea", "salud", "2026-12-12", 40, "reglas"))

    def test_reglas_enlace_va_a_obsidian_e_idea_corta_a_apunte(self):
        self.assertEqual(mappy.proponer_por_reglas({"t": "Mira", "texto": "https://x.org/a", "imagen": False}, HOY)["accion"], "obsidian")
        self.assertEqual(mappy.proponer_por_reglas({"t": "Una idea", "texto": "Charla sobre agentes", "imagen": False}, HOY)["accion"], "apunte")

    def test_fechas_en_texto(self):
        self.assertEqual(mappy._fecha_en("el 2027-01-15", HOY), "2027-01-15")
        self.assertEqual(mappy._fecha_en("el 3/1", HOY), "2027-01-03")          # ya pasó este año: el que viene
        self.assertEqual(mappy._fecha_en("el 20/12", HOY), "2026-12-20")
        self.assertEqual(mappy._fecha_en("el 31/02", HOY), "")
        self.assertEqual(mappy._fecha_en("pasado mañana", HOY), "2026-12-13")

    def test_ollama_valida_y_limpia_la_respuesta(self):
        resp = 'Claro: {"accion": "tarea", "area": "inventada", "titulo": "  Pagar   seguro ", "fecha": "2026-13-40", "confianza": 180}'
        with mock.patch.object(ia, "preguntar_ollama", return_value=resp):
            p = mappy.proponer_uno(self.ctx, {"t": "seguro", "texto": "pagar seguro", "imagen": False})
        self.assertEqual((p["accion"], p["area"], p["titulo"], p["fecha"], p["confianza"], p["origen"]),
                         ("tarea", "personal", "Pagar seguro", "", 50, "ollama"))

    def test_ollama_propone_energia_y_minutos_solo_en_tareas(self):
        item = {"t": "x", "texto": "x", "imagen": False}
        with mock.patch.object(ia, "preguntar_ollama", return_value='{"accion": "tarea", "energia": "alta", "minutos": 45}'):
            p = mappy.proponer_uno(self.ctx, item)
        self.assertEqual((p["energia"], p["minutos"]), ("alta", 45))
        with mock.patch.object(ia, "preguntar_ollama", return_value='{"accion": "tarea", "energia": "mucha", "minutos": 9000}'):
            p = mappy.proponer_uno(self.ctx, item)
        self.assertEqual((p["energia"], p["minutos"]), ("", 0))
        with mock.patch.object(ia, "preguntar_ollama", return_value='{"accion": "apunte", "energia": "baja", "minutos": 5}'):
            p = mappy.proponer_uno(self.ctx, item)
        self.assertEqual((p["energia"], p["minutos"]), ("", 0))
        self.assertIn("energia (baja, media o alta", mappy._prompt({"t": "T", "texto": "X"}, HOY, []))

    def test_sin_ollama_o_con_basura_se_usan_reglas(self):
        item = {"t": "x", "texto": "comprar pan", "imagen": False}
        with mock.patch.object(ia, "preguntar_ollama", side_effect=ia.MotorApagado("apagado")):
            self.assertEqual(mappy.proponer_uno(self.ctx, item)["origen"], "reglas")
        with mock.patch.object(ia, "preguntar_ollama", return_value='{"accion": "borrar"}'):
            self.assertEqual(mappy.proponer_uno(self.ctx, item)["origen"], "reglas")

    def test_proponer_guarda_en_cache_y_se_invalida_si_cambia_la_nota(self):
        f = self.nota("a.txt", "comprar pan")
        self.nota("b.txt", "una idea")
        with mock.patch.object(ia, "preguntar_ollama", side_effect=ia.MotorApagado("apagado")):
            self.assertEqual(mappy.proponer(self.ctx), 2)
            self.assertEqual(mappy.proponer(self.ctx), 0)
        r = mappy.listar(self.ctx)
        self.assertEqual(r["sin_propuesta"], 0)
        self.assertEqual(r["items"][0]["propuesta"]["accion"], "tarea")
        f.write_text("comprar pan y leche", encoding="utf-8")
        self.assertEqual(mappy.listar(self.ctx)["sin_propuesta"], 1)

    def test_proponer_una_que_no_existe(self):
        with self.assertRaisesRegex(ValueError, "ya no está"):
            mappy.proponer(self.ctx, "f:nada.md")

    def test_el_prompt_lleva_areas_y_proyectos(self):
        texto = mappy._prompt({"t": "T", "texto": "X"}, HOY, ["Bishop"])
        self.assertIn("Bishop", texto)
        self.assertIn("finanzas", texto)
        self.assertIn("2026-12-11", texto)


class TestResolver(Base):
    def test_tarea_con_la_propuesta_por_defecto(self):
        self.nota("a.txt", "Llamar al médico mañana")
        with mock.patch.object(ia, "preguntar_ollama", side_effect=ia.MotorApagado("apagado")):
            mappy.proponer(self.ctx)
        r = mappy.resolver(self.ctx, "f:a.txt", "tarea")
        self.assertEqual(r, "tarea: Llamar al médico mañana")
        t = datos.cargar(self.ctx)["tareas"][0]
        self.assertEqual((t["p"], t["ar"], t["due"]), ("Mappy", "salud", "2026-12-12"))
        self.assertFalse((self.carpeta / "a.txt").exists())
        self.assertTrue((self.carpeta / "Procesadas" / "a.txt").exists())
        self.assertEqual(mappy.listar(self.ctx)["items"], [])
        ultimo = registro.leer(self.ctx)[-1]
        self.assertEqual((ultimo["accion"], ultimo["id"], ultimo["eleccion"]), ("mappy", "f:a.txt", "tarea"))

    def test_tarea_con_energia_y_minutos_de_la_propuesta_o_editados(self):
        self.nota("a.txt", "Preparar la presentación")
        self.nota("b.txt", "Llamar al banco")
        with mock.patch.object(ia, "preguntar_ollama", return_value='{"accion": "tarea", "titulo": "T", "energia": "alta", "minutos": 90}'):
            mappy.proponer(self.ctx)
        mappy.resolver(self.ctx, "f:a.txt", "tarea")
        mappy.resolver(self.ctx, "f:b.txt", "tarea", energia="baja", minutos=5)
        ts = datos.cargar(self.ctx)["tareas"]
        self.assertEqual([(t["energia"], t["min"]) for t in ts], [("alta", 90), ("baja", 5)])

    def test_lo_editado_manda_y_fecha_vacia_es_sin_fecha(self):
        self.nota("a.txt", "Llamar al médico mañana")
        mappy.resolver(self.ctx, "f:a.txt", "tarea", titulo="Pedir cita", area="trabajo", fecha="")
        t = datos.cargar(self.ctx)["tareas"][0]
        self.assertEqual((t["x"], t["ar"], t["due"]), ("Pedir cita", "trabajo", ""))

    def test_apunte(self):
        self.nota("idea.md", "Charla sobre agentes")
        mappy.resolver(self.ctx, "f:idea.md", "apunte")
        self.assertEqual(datos.cargar(self.ctx)["notas"][0]["t"], "Charla sobre agentes")

    def test_obsidian_escribe_en_raw_inbox(self):
        self.nota("link.md", "# Un artículo\n\nhttps://x.org/a")
        r = mappy.resolver(self.ctx, "f:link.md", "obsidian")
        self.assertEqual(r, "a conocimiento: Kb-vault/raw/inbox/2026-12-11-un-articulo.md")
        texto = (self.kb / "raw" / "inbox" / "2026-12-11-un-articulo.md").read_text(encoding="utf-8")
        self.assertTrue(texto.startswith("---\nfuente: mappy\norigen: carpeta de Mappy\nfecha: 2026-12-11\n---\n"))
        self.assertIn("https://x.org/a", texto)

    def test_procesadas_no_pisa_otro_fichero(self):
        (self.carpeta / "Procesadas").mkdir()
        (self.carpeta / "Procesadas" / "a.txt").write_text("antes", encoding="utf-8")
        self.nota("a.txt", "otra")
        mappy.resolver(self.ctx, "f:a.txt", "archivar")
        self.assertEqual((self.carpeta / "Procesadas" / "a-2.txt").read_text(encoding="utf-8"), "otra")

    def test_errores(self):
        self.nota("a.txt", "x")
        with self.assertRaisesRegex(ValueError, "accion"):
            mappy.resolver(self.ctx, "f:a.txt", "borrar")
        with self.assertRaisesRegex(ValueError, "ya no está"):
            mappy.resolver(self.ctx, "f:../fuera.txt", "archivar")
        with self.assertRaises(ValueError):
            mappy.resolver(self.ctx, "f:a.txt", "tarea", area="inventada")
        self.assertTrue((self.carpeta / "a.txt").exists())

    def test_si_no_se_puede_mover_no_se_aplica_dos_veces(self):
        self.nota("a.txt", "comprar pan")
        with mock.patch.object(mappy, "_mover_fichero", side_effect=OSError("bloqueado")):
            r = mappy.resolver(self.ctx, "f:a.txt", "tarea")
        self.assertIn("no pude sacarla de la bandeja: bloqueado", r)
        self.assertEqual(mappy.listar(self.ctx)["items"], [])
        self.assertEqual(len(datos.cargar(self.ctx)["tareas"]), 1)


class TestServidor(Base):
    def test_rutas(self):
        self.nota("a.txt", "comprar pan")
        s = ServidorPrueba(self, self.ctx)
        j = s.get("/api/mappy").json()
        self.assertEqual(j["items"][0]["id"], "f:a.txt")
        with mock.patch.object(ia, "preguntar_ollama", side_effect=ia.MotorApagado("apagado")):
            j = s.post("/api/mappy/proponer", {}).json()
        self.assertEqual((j["propuestas"], j["items"][0]["propuesta"]["accion"]), (1, "tarea"))
        self.assertEqual(s.post("/api/mappy/resolver", {"id": "f:a.txt", "accion": "tarea", "area": 3}).codigo, 400)
        self.assertEqual(s.post("/api/mappy/resolver", {"id": "f:a.txt", "accion": "nada"}).codigo, 400)
        r = s.post("/api/mappy/resolver", {"id": "f:a.txt", "accion": "tarea"})
        self.assertEqual(r.codigo, 200)
        j = r.json()
        self.assertEqual((j["ok"], j["resultado"], j["mappy"]["pendientes"]), (True, "tarea: comprar pan", 0))
        self.assertIn("panel", j)
        self.assertEqual(json.loads((self.ctx.datos / "mappy.json").read_text(encoding="utf-8")), {})


class TestEditor(unittest.TestCase):
    def test_config_por_defecto(self):
        from bishop import config
        self.assertEqual(config.CONF_DEF["mappy"]["bandeja_apple"], "Bandeja")
        self.assertIn("mappy", config._CAMPOS_EDITOR)


if __name__ == "__main__":
    unittest.main()
