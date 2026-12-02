"""Paridad con el monolito original: estado() sobre la demo debe dar exactamente lo que dio entonces (golden master).

Para regenerar el golden a propósito (por ejemplo, tras cambiar un texto fijo de estado()):

    $env:MOTHER_HQ_GOLDEN = "escribir"
    python -m unittest tests.test_golden
"""
import json
import os
import unittest

from mother_hq.estado import estado

from .ayuda import GOLDEN, contexto_demo


def _normal(x):
    return json.loads(json.dumps(x, ensure_ascii=False))


class TestGolden(unittest.TestCase):
    def test_estado_de_la_demo(self):
        e = estado(contexto_demo(self))
        e.pop("generado")
        e = _normal(e)
        if os.environ.get("MOTHER_HQ_GOLDEN") == "escribir":
            GOLDEN.write_bytes((json.dumps(e, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
            self.skipTest("golden regenerado")
        esperado = json.loads(GOLDEN.read_text(encoding="utf-8"))
        self.assertEqual(sorted(e), sorted(esperado))
        for clave in esperado:
            with self.subTest(seccion=clave):
                self.assertEqual(e[clave], esperado[clave])


if __name__ == "__main__":
    unittest.main()
