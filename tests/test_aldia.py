"""«Poner al día»: propuestas de STATUS por Decidir para todas las bóvedas de proyecto."""
import json
import os
import time
import unittest
from datetime import datetime
from unittest import mock

from bishop import aldia, decidir, ia

from .ayuda import Reloj, ServidorPrueba, contexto_vacio

STATUS = """# Proyecto: Proy

**Tipo:** proyecto · personal
**Fase Activa:** 🔄 Arranque
**Última actualización:** 2026-12-01

## Arranque
- Escribir el contexto
"""

RESUMEN = json.dumps({"estado": "Va bien: el prototipo ya funciona.", "hecho": ["Prototipo"], "siguiente": ["Probar con datos reales"],
                      "bloqueos": []})


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None, bovedas=("Proy-vault", "Otro-vault"))
        Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))
        self.b = self.ctx.raiz / "Proy-vault"
        st = self.b / "00_STATUS_CLIENTE.md"
        st.write_text(STATUS, encoding="utf-8")
        antes = time.time() - 3600
        os.utime(str(st), (antes, antes))
        (self.b / "notas").mkdir()
        (self.b / "notas" / "prototipo.md").write_text("# Prototipo\n\n- [x] Montar el prototipo\n- [ ] Probarlo\n", encoding="utf-8")


class TestProponer(Base):
    def test_sin_ollama_propone_lo_hecho_y_no_toca_el_status(self):
        r = aldia.poner_al_dia(self.ctx)
        filas = {f["id"]: f for f in r["bovedas"]}
        self.assertEqual(filas["Otro-vault"]["estado"], "sin_status")
        self.assertEqual(filas["Proy-vault"]["estado"], "propuesta")
        self.assertEqual(r["propuestas"], 1)
        p = self.ctx.raiz / filas["Proy-vault"]["propuesta"]
        texto = p.read_text(encoding="utf-8")
        self.assertIn("bishop: status", texto)
        self.assertIn("- Montar el prototipo", texto)
        self.assertIn("[[notas/prototipo]]", texto)
        self.assertEqual((self.b / "00_STATUS_CLIENTE.md").read_text(encoding="utf-8"), STATUS)
        self.assertTrue((self.b / "CONTEXTO.md").is_file())       # el contexto también se prepara
        cola = decidir.cola(self.ctx, [self.b], set())
        self.assertEqual([(c["tipo"], c["accion"]) for c in cola], [("STATUS", "status")])
        # otra pasada: ya hay una propuesta sin decidir, no se hace otra
        self.assertEqual({f["id"]: f["estado"] for f in aldia.poner_al_dia(self.ctx, aldia.decididos(self.ctx))["bovedas"]}["Proy-vault"],
                         "pendiente")

    def test_con_ollama_usa_el_resumen_y_el_contexto(self):
        with mock.patch.object(ia, "preguntar_ollama", return_value="```json\n%s\n```" % RESUMEN) as ol:
            r = aldia.proponer(self.ctx, "Proy-vault")
        self.assertTrue(r["destilado"])
        texto = (self.ctx.raiz / r["propuesta"]).read_text(encoding="utf-8")
        self.assertIn("Va bien: el prototipo ya funciona.", texto)
        self.assertIn("- Probar con datos reales", texto)
        self.assertIn("Prototipo", ol.call_args[0][1][-1]["content"])

    def test_al_dia_si_nada_cambio(self):
        os.utime(str(self.b / "notas" / "prototipo.md"), (time.time() - 7200,) * 2)
        self.assertEqual(aldia.proponer(self.ctx, "Proy-vault")["estado"], "al_dia")


class TestAplicar(Base):
    def test_aprobar_aplica_al_status_y_rechazar_no(self):
        pid = aldia.proponer(self.ctx, "Proy-vault")["propuesta"]
        r = decidir.decidir(self.ctx, pid, True)
        self.assertIn("STATUS actualizado", r)
        st = (self.b / "00_STATUS_CLIENTE.md").read_text(encoding="utf-8")
        self.assertIn("**Última actualización:** 2026-12-11", st)
        self.assertIn("## Puesta al día\n\n**Fecha:** 2026-12-11", st)
        self.assertIn("## Arranque", st)
        self.assertEqual(len(list(self.b.glob(".00_STATUS_CLIENTE.md.*.bak"))), 1)
        # una segunda puesta al día sustituye el apartado, no lo duplica
        os.utime(str(self.b / "00_STATUS_CLIENTE.md"), (time.time() - 3600,) * 2)
        (self.b / "notas" / "otra.md").write_text("# Otra\n\n- [x] Segunda cosa\n", encoding="utf-8")
        pid2 = aldia.proponer(self.ctx, "Proy-vault", aldia.decididos(self.ctx))["propuesta"]
        self.assertNotEqual(pid, pid2)
        decidir.decidir(self.ctx, pid2, True)
        st = (self.b / "00_STATUS_CLIENTE.md").read_text(encoding="utf-8")
        self.assertEqual(st.count("## Puesta al día"), 1)
        self.assertIn("Segunda cosa", st)

    def test_rechazar_no_toca_el_status(self):
        pid = aldia.proponer(self.ctx, "Proy-vault")["propuesta"]
        decidir.decidir(self.ctx, pid, False)
        self.assertEqual((self.b / "00_STATUS_CLIENTE.md").read_text(encoding="utf-8"), STATUS)

    def test_editada_se_aplica_lo_editado_y_respeta_crlf(self):
        st = self.b / "00_STATUS_CLIENTE.md"
        st.write_bytes(STATUS.replace("\n", "\r\n").encode("utf-8"))
        os.utime(str(st), (time.time() - 3600,) * 2)
        pid = aldia.proponer(self.ctx, "Proy-vault")["propuesta"]
        item = decidir.abrir(self.ctx, pid)
        texto = item["texto"].replace("- Montar el prototipo", "- Prototipo montado y probado")
        decidir.decidir(self.ctx, pid, True, texto, item["revision"])
        crudo = st.read_bytes()
        self.assertIn(b"- Prototipo montado y probado\r\n", crudo)
        self.assertNotIn(b"\n\n", crudo.replace(b"\r\n", b"\r"))       # no quedan saltos sueltos sin \r

    def test_por_el_servidor(self):
        self.ctx.conf["chats"] = {"claude": str(self.ctx.raiz / "no-existe")}      # sin chats de Claude Code
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/poner-al-dia", {})
        self.assertEqual(r.codigo, 200)
        al = r.json()["al_dia"]
        self.assertEqual(al["propuestas"], 1)
        self.assertIsNone(al["chats"])
        self.assertTrue(any(d["tipo"] == "STATUS" for d in r.json()["panel"]["decidir"]))


if __name__ == "__main__":
    unittest.main()
