import threading
import unittest

from mother_hq import registro

from .ayuda import contexto_vacio, escribir


class TestRegistro(unittest.TestCase):
    def test_apuntar_y_leer(self):
        ctx = contexto_vacio(self)
        registro.apuntar(ctx, accion="x", n=1)
        registro.apuntar(ctx, accion="y", texto="ñ → ✅")
        r = registro.leer(ctx)
        self.assertEqual([d["accion"] for d in r], ["x", "y"])
        self.assertEqual(r[1]["texto"], "ñ → ✅")
        self.assertIn("cuando", r[0])
        self.assertNotIn(b"\r", ctx.ruta_registro.read_bytes())

    def test_registro_inexistente(self):
        self.assertEqual(registro.leer(contexto_vacio(self)), [])

    def test_lectura_tolerante_a_lineas_rotas(self):
        ctx = contexto_vacio(self)
        escribir(ctx.datos, "decisiones.jsonl", '{"accion": "a"}\nbasura\n[1, 2]\n\n{"accion": "b"}\n')
        self.assertEqual([d["accion"] for d in registro.leer(ctx)], ["a", "b"])

    def test_quitar_marcas_solo_toca_las_de_ese_fichero(self):
        ctx = contexto_vacio(self)
        registro.apuntar(ctx, accion="raw_descartado", archivo="K/raw/a.md")
        registro.apuntar(ctx, accion="raw_descartado", archivo="K/raw/b.md")
        registro.apuntar(ctx, accion="raw_recuperado", archivo="K/raw/a.md")
        registro.apuntar(ctx, accion="decision", id="x")
        self.assertEqual(registro.quitar_marcas(ctx, "K/raw/a.md"), 2)
        quedan = [(d["accion"], d.get("archivo")) for d in registro.leer(ctx)]
        self.assertEqual(quedan, [("raw_descartado", "K/raw/b.md"), ("decision", None)])
        self.assertEqual(registro.quitar_marcas(ctx, "no/existe.md"), 0)

    def test_quitar_marcas_sin_registro(self):
        self.assertEqual(registro.quitar_marcas(contexto_vacio(self), "a.md"), 0)

    def test_apuntar_desde_varios_hilos_no_mezcla_lineas(self):
        ctx = contexto_vacio(self)

        def trabajo(i):
            for j in range(25):
                registro.apuntar(ctx, accion="c", i=i, j=j)

        hilos = [threading.Thread(target=trabajo, args=(i,)) for i in range(4)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        self.assertEqual(len(registro.leer(ctx)), 100)


if __name__ == "__main__":
    unittest.main()
