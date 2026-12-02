import unittest
from datetime import date

from mother_hq import md

from .ayuda import carpeta_temporal, escribir


class TestFechaDe(unittest.TestCase):
    def test_formatos_admitidos(self):
        self.assertEqual(md.fecha_de("entrega 2026-11-04 por la tarde"), date(2026, 11, 4))
        self.assertEqual(md.fecha_de("el 04/11/2026"), date(2026, 11, 4))

    def test_sin_fecha_o_fecha_imposible(self):
        for texto in ("", None, "sin fecha", "2026-13-45", "31/02/2026"):
            with self.subTest(texto=texto):
                self.assertIsNone(md.fecha_de(texto))


class TestListar(unittest.TestCase):
    def test_orden_estable_y_carpetas_ocultas(self):
        base = carpeta_temporal(self)
        for ruta in ("b.md", "a.md", "sub/c.md", ".trash/x.md", ".obsidian/y.md", "sub/.git/z.md"):
            escribir(base, ruta, "x")
        self.assertEqual([p.name for p in md.listar(base, "*.md")], ["a.md", "b.md"])
        recursivo = [p.relative_to(base).as_posix() for p in md.listar(base, "*.md", True)]
        self.assertEqual(recursivo, ["a.md", "b.md", "sub/c.md"])


class TestFrontmatter(unittest.TestCase):
    def test_claves_listas_y_cuerpo(self):
        txt = "---\ntipo: wiki\nfecha: 2026-11-04\netiquetas: [a, b]\nfuentes:\n  - raw/x.md\n  - \"raw/y.md\"\n---\n# Título\n"
        props, cuerpo = md.frontmatter(txt)
        self.assertEqual(props["tipo"], "wiki")
        self.assertEqual(props["fecha"], "2026-11-04")
        self.assertEqual(props["etiquetas"], ["a", "b"])
        self.assertEqual(props["fuentes"], ["raw/x.md", "raw/y.md"])
        self.assertTrue(cuerpo.startswith("# Título"))

    def test_con_bom_y_sin_cabecera(self):
        props, _ = md.frontmatter("\ufeff---\ntipo: x\n---\ncuerpo")
        self.assertEqual(props, {"tipo": "x"})
        self.assertEqual(md.frontmatter("# Hola"), ({}, "# Hola"))


class TestUtilidades(unittest.TestCase):
    def test_titulo(self):
        self.assertEqual(md.titulo("# Hola *mundo*\n", "x"), "Hola mundo")
        self.assertEqual(md.titulo("sin título", "x"), "x")

    def test_celdas_con_barra_escapada(self):
        self.assertEqual(md.celdas("| a | b \\| c | d |"), ["a", "b | c", "d"])

    def test_limpia_enlaces_y_formato(self):
        self.assertEqual(md.limpia("**Ver** [[nota|alias]] y [[otra]] y [web](http://x)"), "Ver alias y otra y web")
        self.assertEqual(md.limpia(None), "")

    def test_bullets_ignora_casillas_tachadas_y_ninguno(self):
        lineas = ["## Riesgos", "- uno", "- [ ] casilla", "- ~~tachado~~", "- Ninguno", "* dos", "## Otro", "- fuera"]
        self.assertEqual(md.bullets(lineas, "Riesgos"), ["uno", "dos"])
        self.assertEqual(md.bullets(lineas, "No existe"), [])

    def test_meta(self):
        self.assertEqual(md.meta("**Última actualización:** 2026-11-04", "Última actualización"), "2026-11-04")
        self.assertEqual(md.meta("nada", "Tipo"), "")

    def test_leer_quita_bom_y_tolera_ficheros_que_faltan(self):
        base = carpeta_temporal(self)
        p = base / "a.md"
        p.write_bytes(b"\xef\xbb\xbfhola")
        self.assertEqual(md.leer(p), "hola")
        self.assertEqual(md.leer(base / "no-existe.md"), "")

    def test_rel_usa_barras_normales(self):
        base = carpeta_temporal(self)
        self.assertEqual(md.rel(base, base / "a" / "b.md"), "a/b.md")


if __name__ == "__main__":
    unittest.main()
