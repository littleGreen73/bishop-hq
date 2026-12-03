import unittest
from unittest import mock

from bishop import decidir, registro

from .ayuda import contexto_vacio, escribir

REVISAR = "Proy-vault/revisar/pregunta.md"
PROPUESTA = "Proy-vault/_para_conocimiento/idea.md"


class TestDecidir(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        escribir(self.ctx.raiz, REVISAR, "# ¿Qué nombre?\n\n- Elegir entre dos opciones\n")
        escribir(self.ctx.raiz, "Proy-vault/revisar/otra copia.md", "# Duplicada\n")
        escribir(self.ctx.raiz, PROPUESTA, "---\nfecha: 2026-11-02\n---\n# Idea útil\n\nTexto.\n")
        self.bovedas = [self.ctx.raiz / "Proy-vault"]

    def test_cola(self):
        cola = decidir.cola(self.ctx, self.bovedas, set())
        self.assertEqual([(d["id"], d["tipo"], d["accion"]) for d in cola],
                         [(REVISAR, "Revisar", "registrar"), (PROPUESTA, "Wiki", "a_conocimiento")])
        self.assertEqual(cola[0]["t"], "¿Qué nombre?")
        self.assertEqual(cola[0]["p"], "Elegir entre dos opciones")
        self.assertIn("2026-11-02", cola[1]["o"])

    def test_resueltas_trae_lo_decidido_con_su_resultado_y_lo_mas_nuevo_primero(self):
        self.assertEqual(decidir.resueltas(self.ctx), [])
        decidir.decidir(self.ctx, REVISAR, False)
        decidir.decidir(self.ctx, PROPUESTA, True)
        r = decidir.resueltas(self.ctx)
        self.assertEqual([(x["id"], x["t"], x["aprobado"], x["tipo"], x["existe"]) for x in r],
                         [(PROPUESTA, "Idea útil", True, "Wiki", True), (REVISAR, "¿Qué nombre?", False, "Revisar", True)])
        self.assertEqual(r[0]["resultado"], "copiado a Kb-vault/raw/inbox/idea.md")
        self.assertTrue(r[0]["cuando"].startswith("20"))

    def test_resueltas_marca_los_ficheros_que_ya_no_estan_y_no_repite_ids(self):
        decidir.decidir(self.ctx, REVISAR, True)
        decidir.decidir(self.ctx, REVISAR, False)
        (self.ctx.raiz / REVISAR).unlink()
        r = decidir.resueltas(self.ctx)
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["t"], r[0]["aprobado"], r[0]["existe"]), ("pregunta", False, False))

    def test_cola_sin_los_ya_decididos(self):
        cola = decidir.cola(self.ctx, self.bovedas, {REVISAR})
        self.assertEqual([d["id"] for d in cola], [PROPUESTA])

    def test_aprobar_una_propuesta_la_copia_a_raw_inbox_una_sola_vez(self):
        destino = self.ctx.raiz / "Kb-vault" / "raw" / "inbox" / "idea.md"
        self.assertEqual(decidir.decidir(self.ctx, PROPUESTA, True), "copiado a Kb-vault/raw/inbox/idea.md")
        self.assertTrue(destino.exists())
        destino.write_text("editado a mano", encoding="utf-8")
        self.assertEqual(decidir.decidir(self.ctx, PROPUESTA, True), "ya estaba en raw/inbox")
        self.assertEqual(destino.read_text(encoding="utf-8"), "editado a mano")

    def test_rechazar_o_revisar_solo_registra(self):
        self.assertEqual(decidir.decidir(self.ctx, PROPUESTA, False), "registrado")
        self.assertEqual(decidir.decidir(self.ctx, REVISAR, True), "registrado")
        self.assertFalse((self.ctx.raiz / "Kb-vault" / "raw" / "inbox").exists())
        entradas = [d for d in registro.leer(self.ctx) if d["accion"] == "decision"]
        self.assertEqual([(d["id"], d["aprobado"]) for d in entradas], [(PROPUESTA, False), (REVISAR, True)])

    def test_abrir_devuelve_documento_completo_y_revision(self):
        resultado = decidir.abrir(self.ctx, REVISAR)
        self.assertEqual(resultado["texto"], "# ¿Qué nombre?\n\n- Elegir entre dos opciones\n")
        self.assertEqual(len(resultado["revision"]), 64)

    def test_resumen_usa_ollama_local_y_rechaza_un_host_remoto(self):
        original = decidir.abrir(self.ctx, REVISAR)
        with mock.patch("bishop.decidir.ia.preguntar_ollama", return_value="Síntesis local") as ollama:
            self.assertEqual(decidir.resumir(self.ctx, REVISAR, original["texto"] + "\nAmpliación.\n",
                                             original["revision"]), "Síntesis local")
        self.assertEqual(ollama.call_args.args[1][0]["role"], "system")
        self.ctx.conf["ollama"]["url"] = "https://ollama.example"
        with mock.patch("bishop.decidir.ia.preguntar_ollama") as ollama:
            with self.assertRaisesRegex(ValueError, "solo puede usar Ollama en este equipo"):
                decidir.resumir(self.ctx, REVISAR, original["texto"], original["revision"])
        ollama.assert_not_called()

    def test_resumir_rechaza_original_cambiado(self):
        original = decidir.abrir(self.ctx, REVISAR)
        escribir(self.ctx.raiz, REVISAR, "# Cambió\n")
        with mock.patch("bishop.decidir.ia.preguntar_ollama") as ollama:
            with self.assertRaises(decidir.ConflictoDecision):
                decidir.resumir(self.ctx, REVISAR, original["texto"], original["revision"])
        ollama.assert_not_called()

    def test_aprobar_edicion_actualiza_revision_y_conserva_original(self):
        original = decidir.abrir(self.ctx, REVISAR)
        editado = "# Nombre decidido\n\n- La opción elegida es BISHOP.\n"
        resultado = decidir.decidir(self.ctx, REVISAR, True, editado, original["revision"])
        p = self.ctx.raiz / REVISAR
        respaldo = p.with_name(".pregunta.md.%s.original.bak" % original["revision"][:12])
        self.assertIn("actualizado", resultado)
        self.assertEqual(p.read_text(encoding="utf-8"), editado)
        self.assertEqual(respaldo.read_text(encoding="utf-8"), original["texto"])
        self.assertEqual(registro.leer(self.ctx)[-1]["resultado"], resultado)

    def test_aprobar_edicion_de_wiki_copia_borrador_y_conserva_fuente(self):
        original = decidir.abrir(self.ctx, PROPUESTA)
        editado = original["texto"] + "\nRevisado localmente.\n"
        resultado = decidir.decidir(self.ctx, PROPUESTA, True, editado, original["revision"])
        destino = self.ctx.raiz / "Kb-vault" / "raw" / "inbox" / "idea.md"
        fuente = self.ctx.raiz / PROPUESTA
        self.assertIn("copiado a Kb-vault/raw/inbox/idea.md", resultado)
        self.assertEqual(destino.read_text(encoding="utf-8"), editado)
        self.assertEqual(fuente.read_text(encoding="utf-8"), original["texto"])
        self.assertTrue(list(fuente.parent.glob(".*.original.bak")))

    def test_edicion_conflictiva_no_aplica_ni_registra(self):
        original = decidir.abrir(self.ctx, REVISAR)
        escribir(self.ctx.raiz, REVISAR, "# Cambió fuera del panel\n")
        with self.assertRaises(decidir.ConflictoDecision):
            decidir.decidir(self.ctx, REVISAR, True, "# Borrador\n", original["revision"])
        self.assertEqual(registro.leer(self.ctx), [])

    def test_rechazar_borrador_editado_no_guarda(self):
        original = decidir.abrir(self.ctx, REVISAR)
        with self.assertRaisesRegex(ValueError, "solo se puede aplicar al aprobar"):
            decidir.decidir(self.ctx, REVISAR, False, "# Borrador\n", original["revision"])
        self.assertEqual((self.ctx.raiz / REVISAR).read_text(encoding="utf-8"),
                         "# ¿Qué nombre?\n\n- Elegir entre dos opciones\n")
        self.assertEqual(registro.leer(self.ctx), [])

    def test_error_al_registrar_revierte_edicion_y_respaldo(self):
        original = decidir.abrir(self.ctx, REVISAR)
        p = self.ctx.raiz / REVISAR
        with mock.patch("bishop.decidir.registro.apuntar", side_effect=OSError("registro no disponible")):
            with self.assertRaisesRegex(OSError, "registro no disponible"):
                decidir.decidir(self.ctx, REVISAR, True, "# Borrador aprobado\n", original["revision"])
        self.assertEqual(p.read_bytes(), original["texto"].encode("utf-8"))
        self.assertEqual(list(p.parent.glob(".*.original.bak")), [])

    def test_solo_acepta_md_de_revisar_o_para_conocimiento(self):
        escribir(self.ctx.raiz, "Proy-vault/otra/x.md", "x")
        escribir(self.ctx.raiz, "Proy-vault/revisar/sub/x.md", "x")
        escribir(self.ctx.raiz, "Proy-vault/revisar/x.txt", "x")
        escribir(self.ctx.raiz, "Ajena-vault/revisar/x.md", "x")
        (self.ctx.raiz / "Proy-vault" / "revisar" / "carpeta.md").mkdir()
        for malo in ("Proy-vault/otra/x.md", "Proy-vault/revisar/sub/x.md", "Proy-vault/revisar/x.txt",
                     "Ajena-vault/revisar/x.md", "Proy-vault/revisar/carpeta.md", "Proy-vault/revisar/no-existe.md",
                     "../Proy-vault/revisar/pregunta.md", "Proy-vault/revisar/../../fuera.md", ""):
            with self.subTest(id=malo):
                with self.assertRaises(ValueError):
                    decidir.decidir(self.ctx, malo, True)
        self.assertEqual(registro.leer(self.ctx), [])


if __name__ == "__main__":
    unittest.main()
