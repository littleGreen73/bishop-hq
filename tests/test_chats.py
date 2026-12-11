"""Recolector de chats: sesiones de Claude Code → nota destilada en la bóveda del proyecto, y tareas y aprendizajes a Decidir."""
import json
import os
import time
import unittest
from datetime import datetime
from unittest import mock

from bishop import chats, ia

from .ayuda import Reloj, ServidorPrueba, carpeta_temporal, contexto_vacio

DESTILADO = json.dumps({"titulo": "Arreglar el login", "resumen": "Se arregló el login.", "decisiones": ["Usar cookies"],
                        "tareas": ["Probar en Safari"], "aprendizajes": ["subprocess sin stdin se cuelga"], "preguntas": []})


def linea(tipo, contenido, cwd, **extra):
    d = {"type": tipo, "message": {"role": tipo, "content": contenido}, "cwd": cwd, "sessionId": "s1",
         "timestamp": "2026-12-10T09:00:00Z"}
    d.update(extra)
    return json.dumps(d)


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))
        self.claude = carpeta_temporal(self)
        self.ctx.conf["chats"] = {"claude": str(self.claude), "minutos": 15}
        self.proy = self.ctx.raiz / "Proy-vault"

    def sesion(self, nombre, cwd, lineas=None, hace=3600):
        d = self.claude / "-carpeta"
        d.mkdir(exist_ok=True)
        f = d / (nombre + ".jsonl")
        lineas = lineas if lineas is not None else [
            linea("user", "Arregla el login, falla con cookies", cwd),
            linea("assistant", [{"type": "text", "text": "Lo miro."}, {"type": "tool_use", "name": "Bash", "input": {}}], cwd),
            linea("user", [{"type": "tool_result", "content": "salida enorme"}], cwd),
            linea("user", "contexto inyectado", cwd, isMeta=True),
            "esto no es json",
            linea("assistant", "Arreglado.", cwd)]
        f.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        t = time.time() - hace
        os.utime(str(f), (t, t))
        return f


class TestLeer(Base):
    def test_solo_texto_de_usuario_y_asistente(self):
        s = chats.leer_sesion(self.sesion("s1", "/x"))
        self.assertEqual(s["mensajes"], [("Tú", "Arregla el login, falla con cookies"), ("Claude", "Lo miro."), ("Claude", "Arreglado.")])
        self.assertEqual((s["cwd"], s["sesion"], s["inicio"][:10]), ("/x", "s1", "2026-12-10"))

    def test_pendientes_ignora_las_recientes(self):
        self.sesion("vieja", "/x")
        self.sesion("nueva", "/x", hace=60)
        self.assertEqual([p.stem for p in chats.sesiones(self.ctx)], ["vieja"])

    def test_sin_carpeta_no_hay_nada(self):
        self.ctx.conf["chats"]["claude"] = str(self.claude / "no-esta")
        self.assertEqual(chats.sesiones(self.ctx), [])
        self.assertFalse(chats.ver(self.ctx)["existe"])


class TestProyecto(Base):
    def test_por_boveda_por_repo_o_la_principal(self):
        self.assertEqual(chats.boveda_de(self.ctx, str(self.proy / "sub")), "Proy-vault")
        self.assertEqual(chats.boveda_de(self.ctx, "C:\\Users\\yo\\code\\bishop-hq", [{"repo": "littleGreen73/bishop-hq", "b": "Proy-vault"}]),
                         "Proy-vault")       # rutas de Windows también
        self.assertEqual(chats.boveda_de(self.ctx, "/otro/sitio"), "Kb-vault")
        self.assertEqual(chats.boveda_de(self.ctx, ""), "Kb-vault")


class TestRecoger(Base):
    def test_destila_escribe_la_nota_y_manda_a_decidir(self):
        self.sesion("s1", str(self.proy))
        with mock.patch.object(ia, "preguntar_ollama", return_value="```json\n%s\n```" % DESTILADO) as ol:
            r = chats.recoger(self.ctx)
        self.assertNotIn("salida enorme", ol.call_args[0][1][0]["content"])
        self.assertEqual(r["quedan"], 0)
        x = r["recogidas"][0]
        self.assertEqual(x["nota"], "Proy-vault/chats/2026-12-10-arreglar-el-login.md")
        nota = (self.ctx.raiz / x["nota"]).read_text(encoding="utf-8")
        self.assertIn("fuente: claude-code\nsesion: s1", nota)
        self.assertIn("## Tareas\n- Probar en Safari", nota)
        self.assertNotIn("Arregla el login, falla con cookies", nota)          # nunca el chat en bruto
        self.assertIn("Probar en Safari", (self.ctx.raiz / x["revisar"]).read_text(encoding="utf-8"))
        self.assertEqual(x["revisar"], "Proy-vault/revisar/2026-12-10-chat-arreglar-el-login.md")
        self.assertIn("subprocess sin stdin", (self.ctx.raiz / x["conocimiento"]).read_text(encoding="utf-8"))
        self.assertEqual(chats.sesiones(self.ctx), [])
        self.assertEqual(chats.ver(self.ctx)["ultimas"][0]["titulo"], "Arreglar el login")

    def test_sin_ollama_nota_minima_y_nada_a_decidir(self):
        self.sesion("s1", "/otro")
        with mock.patch.object(ia, "preguntar_ollama", side_effect=ia.MotorApagado("apagado")):
            x = chats.recoger(self.ctx)["recogidas"][0]
        self.assertFalse(x["destilado"])
        self.assertTrue(x["nota"].startswith("Kb-vault/chats/2026-12-10-arregla-el-login"))
        self.assertNotIn("revisar", x)
        self.assertIn("Sin destilar", (self.ctx.raiz / x["nota"]).read_text(encoding="utf-8"))

    def test_una_sesion_que_crece_reescribe_su_nota(self):
        f = self.sesion("s1", str(self.proy))
        with mock.patch.object(ia, "preguntar_ollama", return_value=DESTILADO):
            primera = chats.recoger(self.ctx)["recogidas"][0]["nota"]
            with f.open("a", encoding="utf-8") as h:
                h.write(linea("user", "Y ahora el logout", str(self.proy)) + "\n")
            t = time.time() - 3600
            os.utime(str(f), (t, t))
            segunda = chats.recoger(self.ctx)["recogidas"][0]["nota"]
        self.assertEqual(primera, segunda)
        self.assertEqual(len(list((self.proy / "chats").iterdir())), 1)

    def test_sesion_sin_mensajes_se_marca_y_no_escribe(self):
        self.sesion("vacia", "/x", lineas=[json.dumps({"type": "summary", "summary": "x"})])
        self.assertEqual(chats.recoger(self.ctx)["recogidas"], [])
        self.assertEqual(chats.sesiones(self.ctx), [])

    def test_maximo_y_apagado(self):
        for n in range(3):
            self.sesion("s%d" % n, "/x", hace=3600 + n)
        with mock.patch.object(ia, "preguntar_ollama", side_effect=ia.MotorApagado("apagado")):
            r = chats.recoger(self.ctx, 2)
        self.assertEqual((len(r["recogidas"]), r["quedan"]), (2, 1))
        with self.assertRaises(ValueError):
            chats.recoger(self.ctx, 0)
        self.ctx.conf["chats"]["activo"] = False
        with self.assertRaisesRegex(ValueError, "apagado"):
            chats.recoger(self.ctx)


class TestServidor(Base):
    def test_rutas(self):
        self.sesion("s1", str(self.proy))
        s = ServidorPrueba(self, self.ctx)
        self.assertEqual(s.get("/api/chats").json()["pendientes"], 1)
        self.assertEqual(s.post("/api/chats/recoger", {"maximo": "5"}).codigo, 400)
        with mock.patch.object(ia, "preguntar_ollama", return_value=DESTILADO):
            j = s.post("/api/chats/recoger", {}).json()
        self.assertEqual((j["chats"]["pendientes"], len(j["chats"]["recogidas"])), (0, 1))
        self.assertIn("panel", j)


if __name__ == "__main__":
    unittest.main()
