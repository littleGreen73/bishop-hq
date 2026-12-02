import os
import unittest

from mother_hq import conocimiento, registro

from .ayuda import contexto_vacio, escribir

KB = "Kb-vault"
IDEA = KB + "/wiki/conceptos/idea.md"
CAPTURA = KB + "/raw/inbox/2026-11-01-captura.md"
DESCARTABLE = KB + "/raw/inbox/2026-10-30-descartable.md"
ANTIGUA = 1_700_000_000_000_000_000        # instantes fijos: dos guardados seguidos pueden compartir mtime


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        r = self.ctx.raiz
        self.kb = r / KB
        escribir(r, CAPTURA, "# Captura uno\n\nTexto compartido.\n")
        escribir(r, KB + "/raw/web/articulo.md", "---\nfecha: 2026-11-03\n---\n# Artículo web\n")
        escribir(r, KB + "/raw/chats/2026-11-02-chat.md", "# Chat\n")
        escribir(r, KB + "/raw/inbox/2026-10-20-compilada.md", "# Ya compilada\n")
        escribir(r, DESCARTABLE, "# Descartable\n")
        escribir(r, IDEA, "---\ntipo: concepto\nfecha: 2026-11-02\nestado: vigente\nfuentes:\n"
                          "  - raw/inbox/2026-10-20-compilada.md\n---\n# Idea clave\n\nLa palabra-clave y lo compartido.\n")
        escribir(r, KB + "/log.md", "# Log\n\n2026-11-02 · compilación uno\n2026-11-04 · compilación dos\ntexto suelto\n")


class TestBoveda(Base):
    def test_resumen(self):
        b = conocimiento.boveda(self.ctx, self.kb)
        self.assertEqual((b["raw"], b["wiki"], b["nombre"]), (5, 1, KB))
        self.assertEqual([(p["t"], p["origen"], p["fecha"]) for p in b["pendientes"]],
                         [("Artículo web", "web", "2026-11-03"), ("Captura uno", "inbox", "2026-11-01"),
                          ("Descartable", "inbox", "2026-10-30")])
        self.assertEqual(b["grupos"], {"Conceptos": [["Idea clave", "vigente", "2026-11-02", 1, IDEA]]})
        self.assertEqual([(x["fecha"], x["t"]) for x in b["log"]],
                         [("2026-11-04", "compilación dos"), ("2026-11-02", "compilación uno")])
        self.assertEqual(b["notas_wiki"], [{"t": "Idea clave", "g": "Conceptos", "fecha": "2026-11-02", "archivo": IDEA}])
        self.assertEqual(b["biblia"], [])

    def test_las_capturas_ya_compiladas_y_los_chats_no_son_pendientes(self):
        archivos = [p["archivo"] for p in conocimiento.boveda(self.ctx, self.kb)["pendientes"]]
        self.assertNotIn(KB + "/raw/inbox/2026-10-20-compilada.md", archivos)
        self.assertNotIn(KB + "/raw/chats/2026-11-02-chat.md", archivos)

    def test_biblia_de_prompts(self):
        escribir(self.ctx.raiz, KB + "/raw/inbox/2026-11-01-biblia-de-prompts.md",
                 "# Biblia de prompts\n\n### PR-01 · Resumen ejecutivo\n\n```\nResume este texto en cinco líneas.\n```\n\n"
                 "### PR-02 · Revisión\n\n```text\nRevisa este diff.\nMarca riesgos.\n```\n")
        self.assertEqual(conocimiento.boveda(self.ctx, self.kb)["biblia"],
                         [["PR-01", "Resumen ejecutivo", "Resume este texto en cinco líneas."],
                          ["PR-02", "Revisión", "Revisa este diff.\nMarca riesgos."]])

    def test_boveda_sin_raw_ni_wiki(self):
        vacia = self.ctx.raiz / "Otra-vault"
        vacia.mkdir()
        b = conocimiento.boveda(self.ctx, vacia)
        self.assertEqual((b["raw"], b["wiki"], b["pendientes"], b["grupos"], b["log"]), (0, 0, [], {}, []))


class TestDescartar(Base):
    def test_descartar_y_deshacer(self):
        conocimiento.descartar_raw(self.ctx, DESCARTABLE)
        self.assertEqual([(r["accion"], r["archivo"]) for r in registro.leer(self.ctx)], [("raw_descartado", DESCARTABLE)])
        self.assertNotIn(DESCARTABLE, [p["archivo"] for p in conocimiento.boveda(self.ctx, self.kb)["pendientes"]])
        conocimiento.descartar_raw(self.ctx, DESCARTABLE, deshacer=True)
        self.assertEqual(registro.leer(self.ctx), [])
        self.assertIn(DESCARTABLE, [p["archivo"] for p in conocimiento.boveda(self.ctx, self.kb)["pendientes"]])

    def test_solo_acepta_md_de_raw(self):
        escribir(self.ctx.raiz, KB + "/raw/inbox/x.txt", "x")
        for malo in (IDEA, KB + "/log.md", KB + "/raw/inbox/x.txt", "../fuera/raw/a.md", "", None):
            with self.subTest(archivo=malo):
                with self.assertRaises(ValueError):
                    conocimiento.descartar_raw(self.ctx, malo)
        self.assertEqual(registro.leer(self.ctx), [])


class TestVer(Base):
    def test_ver_raw_corta_los_textos_largos(self):
        escribir(self.ctx.raiz, KB + "/raw/inbox/larga.md", "x" * 13000)
        v = conocimiento.ver_raw(self.ctx, KB + "/raw/inbox/larga.md")
        self.assertEqual((len(v["texto"]), v["cortado"], v["bytes"]), (conocimiento.MAX_RAW, True, 13000))
        corto = conocimiento.ver_raw(self.ctx, CAPTURA)
        self.assertEqual((corto["cortado"], corto["archivo"]), (False, CAPTURA))
        self.assertIn("Texto compartido", corto["texto"])

    def test_ver_raw_rechaza_lo_que_no_es_raw(self):
        for malo in (IDEA, "../x/raw/a.md", KB + "/raw/../log.md"):
            with self.subTest(archivo=malo):
                with self.assertRaises(ValueError):
                    conocimiento.ver_raw(self.ctx, malo)

    def test_ver_nota_wiki_es_editable_y_raw_no(self):
        n = conocimiento.ver_nota(self.ctx, IDEA)
        self.assertTrue(n["editable"])
        self.assertTrue(n["mtime"].isdigit())
        self.assertIn("palabra-clave", n["texto"])
        self.assertFalse(conocimiento.ver_nota(self.ctx, CAPTURA)["editable"])

    def test_ver_nota_normaliza_crlf_y_bom(self):
        p = escribir(self.ctx.raiz, KB + "/wiki/conceptos/windows.md", "# Windows\r\nlínea\r\n")
        p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes())
        self.assertEqual(conocimiento.ver_nota(self.ctx, KB + "/wiki/conceptos/windows.md")["texto"], "# Windows\nlínea\n")

    def test_ver_nota_con_texto_enorme_no_es_editable(self):
        escribir(self.ctx.raiz, KB + "/wiki/conceptos/enorme.md", "x" * (conocimiento.MAX_NOTA + 1))
        n = conocimiento.ver_nota(self.ctx, KB + "/wiki/conceptos/enorme.md")
        self.assertEqual((n["cortado"], n["editable"], len(n["texto"])), (True, False, conocimiento.MAX_NOTA))

    def test_ver_nota_rechaza(self):
        escribir(self.ctx.raiz, KB + "/wiki/conceptos/x.txt", "x")
        for malo in (KB + "/log.md", KB + "/wiki/conceptos/x.txt", KB + "/wiki/conceptos/no-existe.md", "../fuera.md"):
            with self.subTest(archivo=malo):
                with self.assertRaises(ValueError):
                    conocimiento.ver_nota(self.ctx, malo)


class TestGuardar(Base):
    def setUp(self):
        Base.setUp(self)
        self.p = self.ctx.raiz / IDEA
        os.utime(str(self.p), ns=(ANTIGUA, ANTIGUA))

    def test_guarda_y_deja_constancia(self):
        v = conocimiento.ver_nota(self.ctx, IDEA)
        nuevo = conocimiento.guardar_nota(self.ctx, IDEA, "# Nuevo\n", v["mtime"])
        self.assertEqual(self.p.read_bytes(), b"# Nuevo\n")
        self.assertEqual(nuevo, str(self.p.stat().st_mtime_ns))
        self.assertEqual([(r["accion"], r["archivo"]) for r in registro.leer(self.ctx)], [("nota_editada", IDEA)])
        self.assertEqual(list(self.p.parent.glob(".mother-hq-*")), [])

    def test_conserva_crlf_y_bom(self):
        self.p.write_bytes(b"\xef\xbb\xbf# Viejo\r\nlinea\r\n")
        os.utime(str(self.p), ns=(ANTIGUA, ANTIGUA))
        v = conocimiento.ver_nota(self.ctx, IDEA)
        conocimiento.guardar_nota(self.ctx, IDEA, "# A\nB\n", v["mtime"])
        self.assertEqual(self.p.read_bytes(), b"\xef\xbb\xbf# A\r\nB\r\n")

    def test_no_pisa_una_nota_que_cambio_en_el_disco(self):
        v = conocimiento.ver_nota(self.ctx, IDEA)
        antes = self.p.read_bytes()
        os.utime(str(self.p), ns=(ANTIGUA + 1_000_000_000, ANTIGUA + 1_000_000_000))
        with self.assertRaises(ValueError):
            conocimiento.guardar_nota(self.ctx, IDEA, "# Nuevo\n", v["mtime"])
        self.assertEqual(self.p.read_bytes(), antes)
        self.assertEqual(registro.leer(self.ctx), [])

    def test_no_guarda_con_una_compilacion_en_marcha(self):
        v = conocimiento.ver_nota(self.ctx, IDEA)
        self.ctx.trabajo["estado"] = "corriendo"
        with self.assertRaises(ValueError):
            conocimiento.guardar_nota(self.ctx, IDEA, "# Nuevo\n", v["mtime"])

    def test_rechaza_texto_no_valido_y_rutas_que_no_son_del_wiki(self):
        v = conocimiento.ver_nota(self.ctx, IDEA)
        for texto in (None, 5, "x" * 2000001):
            with self.subTest(tipo=type(texto).__name__):
                with self.assertRaises(ValueError):
                    conocimiento.guardar_nota(self.ctx, IDEA, texto, v["mtime"])
        for malo in (CAPTURA, KB + "/log.md", "../fuera.md"):
            with self.subTest(archivo=malo):
                with self.assertRaises(ValueError):
                    conocimiento.guardar_nota(self.ctx, malo, "x", "0")
        self.assertIn("palabra-clave", self.p.read_text(encoding="utf-8"))


class TestBuscar(Base):
    def test_primero_el_wiki_y_luego_raw(self):
        res = conocimiento.buscar_conocimiento(self.ctx, "compartido")
        self.assertEqual([(r["archivo"], r["origen"]) for r in res], [(IDEA, "wiki"), (CAPTURA, "raw")])
        self.assertEqual(res[0]["titulo"], "Idea clave")
        self.assertIn("compartido", res[1]["extracto"])

    def test_ignora_mayusculas_y_aplica_el_limite(self):
        self.assertEqual(len(conocimiento.buscar_conocimiento(self.ctx, "PALABRA-CLAVE")), 1)
        self.assertEqual(len(conocimiento.buscar_conocimiento(self.ctx, "compartido", limite=1)), 1)
        self.assertEqual(conocimiento.buscar_conocimiento(self.ctx, "no aparece en ninguna parte"), [])

    def test_el_limite_maximo_es_30(self):
        for i in range(35):
            escribir(self.ctx.raiz, KB + "/raw/inbox/muchas-%02d.md" % i, "repetido")
        self.assertEqual(len(conocimiento.buscar_conocimiento(self.ctx, "repetido", limite=1000)), 30)
        self.assertEqual(len(conocimiento.buscar_conocimiento(self.ctx, "repetido", limite=0)), 10)

    def test_el_extracto_junta_los_espacios(self):
        escribir(self.ctx.raiz, KB + "/raw/inbox/espacios.md", "uno\n\n   dos   hallazgo\ttres\n")
        res = conocimiento.buscar_conocimiento(self.ctx, "hallazgo")
        self.assertEqual(res[0]["extracto"], "uno dos hallazgo tres")

    def test_consulta_demasiado_corta(self):
        for q in ("a", "", "  ", None):
            with self.subTest(consulta=q):
                with self.assertRaises(ValueError):
                    conocimiento.buscar_conocimiento(self.ctx, q)

    def test_sin_carpetas_no_falla(self):
        self.assertEqual(conocimiento.buscar_conocimiento(contexto_vacio(self), "algo"), [])


if __name__ == "__main__":
    unittest.main()
