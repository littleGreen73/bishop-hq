"""Widget «Agentes»: sesiones de Claude Code y Codex (solo lectura), sus títulos, si están en marcha y los hooks."""
import json
import os
import time
import unittest
from unittest import mock

from bishop import agentes

from .ayuda import ServidorPrueba, carpeta_temporal, contexto_vacio


def jsonl(p, filas):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(json.dumps(f) for f in filas) + "\nesto no es json\n", encoding="utf-8")


class TestAgentes(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        base = carpeta_temporal(self)
        self.claude, self.codex, self.casa = base / "claude", base / "codex", base / "casa"
        self.ctx.conf["chats"] = {"claude": str(self.claude)}
        self.ctx.conf["agentes"] = {"codex": str(self.codex)}
        proy = str(self.ctx.raiz / "Proy-vault")
        jsonl(self.claude / "-x-proy" / "s1.jsonl", [
            {"type": "user", "cwd": proy, "timestamp": "2026-12-11T09:00:00Z", "message": {"role": "user", "content": "<command-name>/clear</command-name>"}},
            {"type": "user", "cwd": proy, "timestamp": "2026-12-11T09:01:00Z", "message": {"role": "user", "content": "Arregla el test de vencimientos"}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Hecho."}, {"type": "tool_use"}]}},
            {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]}},
            {"type": "assistant", "isSidechain": True, "message": {"content": "subagente"}}])
        jsonl(self.codex / "2026" / "12" / "11" / "rollout-1.jsonl", [
            {"type": "session_meta", "payload": {"id": "cx-1", "cwd": "/home/x/otro", "timestamp": "2026-12-11T08:00:00Z"}},
            {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<environment_context>…"}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Revisa la spec del MCP"}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Vale"}]}},
            {"type": "response_item", "payload": {"type": "function_call", "name": "shell"}}])
        viejo = time.time() - 30 * 86400
        jsonl(self.claude / "-x-viejo" / "s0.jsonl", [{"type": "user", "message": {"content": "antiguo"}}])
        os.utime(str(self.claude / "-x-viejo" / "s0.jsonl"), (viejo, viejo))
        hace10 = time.time() - 600
        os.utime(str(self.codex / "2026" / "12" / "11" / "rollout-1.jsonl"), (hace10, hace10))
        (self.casa / ".claude").mkdir(parents=True)
        (self.casa / ".claude" / "settings.json").write_text(json.dumps({"hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": "secreto.sh"}]}], "PreToolUse": [{"matcher": "Bash", "hooks": []}]}}), encoding="utf-8")

    def ver(self):
        with mock.patch.object(agentes.Path, "home", return_value=self.casa):
            return agentes.ver(self.ctx)

    def test_sesiones_titulos_y_hooks(self):
        v = self.ver()
        self.assertEqual([s["agente"] for s in v["sesiones"]], ["claude", "codex"])      # la más reciente primero; la vieja no sale
        c, x = v["sesiones"]
        self.assertEqual((c["titulo"], c["tuyos"], c["suyos"], c["boveda"], c["carpeta"], c["activa"]),
                         ("Arregla el test de vencimientos", 1, 1, "Proy-vault", "Proy-vault", True))
        self.assertEqual((x["sesion"], x["titulo"], x["tuyos"], x["suyos"], x["boveda"], x["carpeta"], x["activa"]),
                         ("cx-1", "Revisa la spec del MCP", 1, 1, "", "otro", False))
        self.assertEqual(v["en_marcha"], 1)
        self.assertEqual(v["hooks"], {"Stop": 1})
        self.assertNotIn("secreto", json.dumps(v))
        self.assertTrue(v["fuentes"]["codex_existe"])

    def test_cache_y_apagado(self):
        self.ver()
        with mock.patch.object(agentes, "leer_claude", side_effect=AssertionError("no debería releer")):
            self.assertEqual(len(self.ver()["sesiones"]), 2)
        self.ctx.conf["agentes"]["dias"] = 60
        self.assertEqual(len(self.ver()["sesiones"]), 3)
        self.ctx.conf["agentes"]["activo"] = False
        self.assertEqual(self.ver(), {"activo": False, "sesiones": [], "en_marcha": 0, "hooks": {}, "fuentes": {}})

    def test_sin_carpetas_y_ruta(self):
        self.ctx.conf["chats"] = {"claude": str(self.casa / "nada")}
        self.ctx.conf["agentes"] = {"codex": str(self.casa / "nada")}
        self.assertEqual(self.ver()["sesiones"], [])
        r = ServidorPrueba(self, self.ctx).get("/api/agentes")
        self.assertEqual((r.codigo, r.json()["sesiones"]), (200, []))


if __name__ == "__main__":
    unittest.main()
