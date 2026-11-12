"""Interfaz (index.html): ejecuta las pruebas de node:test de tests/ui. Se salta si Node.js no está instalado.

    python -m unittest tests.test_ui -v        (equivale a:  node --test tests/ui)
"""
import os
import re
import shutil
import subprocess
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESPERA_MAX = 600


class PruebasInterfaz(unittest.TestCase):
    def test_node_test_tests_ui(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node.js no está instalado: no se pueden ejecutar las pruebas de la interfaz")
        self.assertTrue(os.path.isfile(os.path.join(RAIZ, "index.html")), "falta index.html en la raíz del repositorio")
        self.assertTrue(os.path.isdir(os.path.join(RAIZ, "tests", "ui")), "falta tests/ui")
        entorno = dict(os.environ, NO_COLOR="1", FORCE_COLOR="0")
        entorno.pop("NODE_TEST_CONTEXT", None)
        try:
            r = subprocess.run([node, "--test", "tests/ui"], cwd=RAIZ, env=entorno,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               universal_newlines=True, encoding="utf-8", errors="replace", timeout=ESPERA_MAX)
        except subprocess.TimeoutExpired as e:
            self.fail("node --test tests/ui no terminó en %d s.\n%s" % (ESPERA_MAX, e.stdout or ""))
        salida = r.stdout or ""
        if r.returncode != 0:
            self.fail("node --test tests/ui ha fallado (código %d):\n%s" % (r.returncode, salida))
        total = re.search(r"^(?:#|ℹ)\s+tests\s+(\d+)", salida, re.MULTILINE)
        if total is not None:
            self.assertGreater(int(total.group(1)), 0, "node no ejecutó ninguna prueba:\n%s" % salida)


if __name__ == "__main__":
    unittest.main()
