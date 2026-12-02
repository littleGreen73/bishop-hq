import unittest

from mother_hq import registro, tareas

from .ayuda import contexto_vacio, escribir

TAREA = "- [ ] Llamar al cliente \U0001f4c5 2026-11-04"
HECHA = TAREA.replace("[ ]", "[x]") + " \u2705 2026-11-04"
NOTA = "Proy-vault/n.md"


def _bytes(texto, fin="\n", bom=False):
    return (b"\xef\xbb\xbf" if bom else b"") + texto.replace("\n", fin).encode("utf-8")


class TestCasillas(unittest.TestCase):
    def test_lista_solo_las_que_llevan_fecha(self):
        ctx = contexto_vacio(self)
        escribir(ctx.raiz, NOTA, "# Nota\n" + TAREA + " #voz\n"
                 "- [x] Hecho \u2705 2026-11-03 \U0001f4c5 2026-11-03\n"
                 "- [ ] Sin fecha\n"
                 "* [ ] Con asterisco \U0001f4c5 2026-11-10 #area/trabajo\n")
        escribir(ctx.raiz, "Proy-vault/tasks/pending/t.md", "- [ ] Excluida \U0001f4c5 2026-11-04\n")
        escribir(ctx.raiz, "Proy-vault/.trash/x.md", "- [ ] Papelera \U0001f4c5 2026-11-04\n")
        out = tareas.casillas(ctx, [ctx.raiz / "Proy-vault"])
        self.assertEqual([t["x"] for t in out], ["Llamar al cliente", "Hecho", "Con asterisco"])
        primera = out[0]
        self.assertEqual((primera["id"], primera["due"], primera["voz"], primera["hecha"]), (NOTA + ":1", "2026-11-04", True, False))
        self.assertTrue(out[1]["hecha"])
        self.assertEqual(primera["archivo"], NOTA)
        self.assertEqual(primera["linea"], 1)


class TestAlternar(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)

    def _nota(self, texto, fin="\n", bom=False):
        p = escribir(self.ctx.raiz, NOTA, "")
        p.write_bytes(_bytes(texto, fin, bom))
        return p

    def test_marca_y_desmarca_con_la_fecha_de_hoy(self):
        p = self._nota("# T\n" + TAREA + "\nfin\n")
        tareas.alternar(self.ctx, NOTA, 1, TAREA)
        self.assertEqual(p.read_bytes(), _bytes("# T\n" + HECHA + "\nfin\n"))
        tareas.alternar(self.ctx, NOTA, 1, HECHA)
        self.assertEqual(p.read_bytes(), _bytes("# T\n" + TAREA + "\nfin\n"))

    def test_deja_constancia_en_el_registro(self):
        self._nota(TAREA + "\n")
        tareas.alternar(self.ctx, NOTA, 0, TAREA)
        entrada = registro.leer(self.ctx)[-1]
        self.assertEqual((entrada["accion"], entrada["archivo"], entrada["hecha"]), ("casilla", NOTA, True))

    def test_conserva_crlf_y_bom(self):
        p = self._nota("# T\n" + TAREA + "\nfin\n", fin="\r\n", bom=True)
        tareas.alternar(self.ctx, NOTA, 1, TAREA)
        self.assertEqual(p.read_bytes(), _bytes("# T\n" + HECHA + "\nfin\n", fin="\r\n", bom=True))

    def test_con_saltos_de_linea_mezclados_solo_cambia_su_linea(self):
        p = escribir(self.ctx.raiz, NOTA, "")
        original = _bytes("a\n") + _bytes(TAREA + "\n", "\r\n") + _bytes("c\nd\n")
        p.write_bytes(original)
        tareas.alternar(self.ctx, NOTA, 1, TAREA)
        self.assertEqual(p.read_bytes(), original.replace(_bytes(TAREA), _bytes(HECHA)))

    def test_no_deja_temporales(self):
        p = self._nota(TAREA + "\n")
        tareas.alternar(self.ctx, NOTA, 0, TAREA)
        self.assertEqual(list(p.parent.glob(".mother-hq-*")), [])

    def test_rechaza_y_no_toca_nada(self):
        p = self._nota(TAREA + "\ntexto\n")
        antes = p.read_bytes()
        casos = [
            ("../fuera.md", 0, TAREA),
            ("Proy-vault/no-existe.md", 0, TAREA),
            (NOTA, -1, TAREA),
            (NOTA, 9, TAREA),
            (NOTA, True, TAREA),
            (NOTA, "0", TAREA),
            (NOTA, 0, None),
            (NOTA, 0, "- [ ] otra cosa distinta"),
            (NOTA, 1, "texto"),
        ]
        for archivo, linea, texto in casos:
            with self.subTest(archivo=archivo, linea=linea, texto=texto):
                with self.assertRaises(ValueError):
                    tareas.alternar(self.ctx, archivo, linea, texto)
        self.assertEqual(p.read_bytes(), antes)

    def test_rechaza_ficheros_que_no_son_md_ni_utf8(self):
        escribir(self.ctx.raiz, "Proy-vault/n.txt", TAREA + "\n")
        with self.assertRaises(ValueError):
            tareas.alternar(self.ctx, "Proy-vault/n.txt", 0, TAREA)
        p = escribir(self.ctx.raiz, NOTA, "")
        p.write_bytes(b"\xff\xfe " + TAREA.encode("utf-8"))
        with self.assertRaises(ValueError):
            tareas.alternar(self.ctx, NOTA, 0, TAREA)


if __name__ == "__main__":
    unittest.main()
