"""Finanzas en solo lectura: un CSV de dos columnas (fichero o hoja publicada), con caché y sin escribir nunca."""
import unittest
from unittest import mock

from bishop import finanzas

from .ayuda import ServidorPrueba, carpeta_temporal, contexto_vacio

CSV = "Concepto;Valor\nPatrimonio;48.250 €\nAhorro del mes;620 €\nTasa de ahorro;18 %\n;\nsolo una\n"


class Respuesta:
    def __init__(self, crudo):
        self.crudo = crudo

    def read(self, n):
        return self.crudo[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestFinanzas(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        finanzas._cache.clear()
        self.f = carpeta_temporal(self) / "resumen.csv"
        self.f.write_text(CSV, encoding="utf-8")

    def test_sin_configurar(self):
        self.assertEqual(finanzas.ver(self.ctx), {"configurado": False, "ok": False, "motivo": "", "origen": "", "filas": [], "leido": ""})

    def test_fichero_con_cabecera_y_cache(self):
        self.ctx.conf["finanzas"] = {"fuente": str(self.f)}
        r = finanzas.ver(self.ctx)
        self.assertEqual((r["ok"], r["origen"], r["filas"]),
                         (True, "fichero", [["Patrimonio", "48.250 €"], ["Ahorro del mes", "620 €"], ["Tasa de ahorro", "18 %"]]))
        self.f.write_text("Patrimonio,1\n", encoding="utf-8")
        self.assertEqual(len(finanzas.ver(self.ctx)["filas"]), 3)            # guardado en memoria
        self.assertEqual(finanzas.ver(self.ctx, forzar=True)["filas"], [["Patrimonio", "1"]])

    def test_separadores(self):
        self.assertEqual(finanzas.filas("Patrimonio;48.250,00 €\nAhorro;620,50 €\n".encode()), [["Patrimonio", "48.250,00 €"], ["Ahorro", "620,50 €"]])
        self.assertEqual(finanzas.filas('Patrimonio,"48.250,00 €"\n'.encode()), [["Patrimonio", "48.250,00 €"]])
        self.assertEqual(finanzas.filas("A\t1\n".encode()), [["A", "1"]])

    def test_hoja_publicada(self):
        self.ctx.conf["finanzas"] = {"fuente": "https://docs.google.com/spreadsheets/d/e/x/pub?output=csv"}
        with mock.patch("urllib.request.urlopen", return_value=Respuesta(b"Patrimonio,\"48.250,00 \xe2\x82\xac\"\n")) as u:
            r = finanzas.ver(self.ctx)
        self.assertEqual((r["origen"], r["filas"]), ("hoja", [["Patrimonio", "48.250,00 €"]]))
        self.assertEqual(u.call_args[1]["timeout"], finanzas.ESPERA)

    def test_errores(self):
        for fuente, trozo in (("http://inseguro.com/x.csv", "https"), (str(self.f) + ".no", "No encuentro")):
            finanzas._cache.clear()
            self.ctx.conf["finanzas"] = {"fuente": fuente}
            r = finanzas.ver(self.ctx)
            self.assertFalse(r["ok"])
            self.assertIn(trozo, r["motivo"])
        self.f.write_text("una sola columna\n", encoding="utf-8")
        finanzas._cache.clear()
        self.ctx.conf["finanzas"] = {"fuente": str(self.f)}
        self.assertIn("dos columnas", finanzas.ver(self.ctx)["motivo"])

    def test_ruta(self):
        self.ctx.conf["finanzas"] = {"fuente": str(self.f)}
        r = ServidorPrueba(self, self.ctx).get("/api/finanzas?forzar=1")
        self.assertEqual((r.codigo, len(r.json()["filas"])), (200, 3))


if __name__ == "__main__":
    unittest.main()
