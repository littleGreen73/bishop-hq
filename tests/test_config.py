import json
import re
import unittest
from datetime import date
from pathlib import Path

from mother_hq import config
from mother_hq.config import Contexto

from .ayuda import carpeta_temporal, contexto_vacio, escribir

RAIZ_REPO = Path(__file__).resolve().parent.parent


class TestFusionar(unittest.TestCase):
    def test_mezcla_un_nivel_y_no_muta_la_base(self):
        base = {"a": {"x": 1, "y": 2}, "b": 1}
        out = config.fusionar(base, {"a": {"y": 3}, "b": 2, "c": [1]})
        self.assertEqual(out, {"a": {"x": 1, "y": 3}, "b": 2, "c": [1]})
        self.assertEqual(base, {"a": {"x": 1, "y": 2}, "b": 1})


class TestCargar(unittest.TestCase):
    def test_capas_defecto_publica_local(self):
        d = carpeta_temporal(self)
        escribir(d, "mother_hq.json", json.dumps({"ollama": {"modelo": "m1"}, "bovedas": ["A"]}))
        escribir(d, "mother_hq.local.json", json.dumps({"ollama": {"modelo": "m2"}, "gmail": {"usuario": "alguien"}}))
        c = config.cargar(d)
        self.assertEqual(c["ollama"]["modelo"], "m2")
        self.assertEqual(c["ollama"]["url"], "http://localhost:11434")
        self.assertEqual(c["bovedas"], ["A"])
        self.assertEqual(c["gmail"]["usuario"], "alguien")
        self.assertFalse(c["gmail"]["activo"])

    def test_sin_ficheros_da_los_valores_por_defecto(self):
        self.assertEqual(config.cargar(carpeta_temporal(self)), config.CONF_DEF)

    def test_json_roto_o_que_no_es_un_objeto(self):
        d = carpeta_temporal(self)
        escribir(d, "mother_hq.json", "{roto")
        with self.assertRaises(ValueError) as e:
            config.cargar(d)
        self.assertIn("mother_hq.json", str(e.exception))
        escribir(d, "mother_hq.json", "[1, 2]")
        with self.assertRaises(ValueError):
            config.cargar(d)

    def test_acepta_bom(self):
        d = carpeta_temporal(self)
        (d / "mother_hq.json").write_bytes(b"\xef\xbb\xbf" + json.dumps({"bovedas": ["A"]}).encode("utf-8"))
        self.assertEqual(config.cargar(d)["bovedas"], ["A"])


class TestRutas(unittest.TestCase):
    def test_prioridad_de_la_raiz(self):
        base = carpeta_temporal(self)
        aqui = base / "proyecto"
        aqui.mkdir()
        conf = {"raiz": "desde_conf"}
        entorno = {config.ENV_RAIZ: "desde_entorno"}
        self.assertEqual(config.resolver_raiz(conf, "desde_arg", entorno, aqui), (aqui / "desde_arg").resolve())
        self.assertEqual(config.resolver_raiz(conf, None, entorno, aqui), (aqui / "desde_entorno").resolve())
        self.assertEqual(config.resolver_raiz(conf, None, {}, aqui), (aqui / "desde_conf").resolve())
        self.assertEqual(config.resolver_raiz({"raiz": ""}, None, {}, aqui), base.resolve())

    def test_raiz_absoluta(self):
        base = carpeta_temporal(self)
        self.assertEqual(config.resolver_raiz({}, str(base / "otra"), {}, base / "p"), (base / "otra").resolve())

    def test_datos(self):
        base = carpeta_temporal(self)
        aqui = base / "proyecto"
        self.assertEqual(config.resolver_datos(None, {}, aqui), (aqui / "datos").resolve())
        self.assertEqual(config.resolver_datos(None, {config.ENV_DATOS: "d_env"}, aqui), (aqui / "d_env").resolve())
        self.assertEqual(config.resolver_datos("d_arg", {config.ENV_DATOS: "d_env"}, aqui), (aqui / "d_arg").resolve())


class TestContexto(unittest.TestCase):
    def test_ruta_segura_acepta_lo_que_esta_dentro(self):
        ctx = contexto_vacio(self)
        self.assertEqual(ctx.ruta_segura("Proy-vault/a.md"), (ctx.raiz / "Proy-vault" / "a.md").resolve())

    def test_ruta_segura_rechaza_lo_que_sale_de_la_raiz(self):
        ctx = contexto_vacio(self)
        fuera = str(ctx.raiz.parent / "otro.md")
        for malo in ("../fuera.md", "Proy-vault/../../fuera.md", "", None, 5, "a\0b", fuera):
            with self.subTest(ruta=malo):
                with self.assertRaises(ValueError):
                    ctx.ruta_segura(malo)

    def test_relativa(self):
        ctx = contexto_vacio(self)
        self.assertEqual(ctx.relativa(ctx.raiz / "A" / "b.md"), "A/b.md")

    def test_reloj(self):
        self.assertEqual(Contexto(".", ".", hoy=date(2026, 1, 2)).hoy(), date(2026, 1, 2))
        self.assertEqual(Contexto(".", ".", hoy=lambda: date(2026, 3, 4)).hoy(), date(2026, 3, 4))
        self.assertEqual(Contexto(".", ".").hoy(), date.today())

    def test_recargar_conserva_la_configuracion_si_el_json_se_rompe(self):
        d = carpeta_temporal(self)
        escribir(d, "mother_hq.json", json.dumps({"bovedas": ["A"]}))
        ctx = Contexto(d, d / "datos", conf=config.cargar(d), carpeta_conf=d)
        self.assertEqual(ctx.conf["bovedas"], ["A"])
        escribir(d, "mother_hq.json", json.dumps({"bovedas": ["B"]}))
        ctx.recargar()
        self.assertEqual(ctx.conf["bovedas"], ["B"])
        self.assertIsNone(ctx.error_conf)
        escribir(d, "mother_hq.json", "{roto")
        ctx.recargar()
        self.assertEqual(ctx.conf["bovedas"], ["B"])
        self.assertIn("mother_hq.json", ctx.error_conf)
        escribir(d, "mother_hq.json", json.dumps({"bovedas": ["C"]}))
        ctx.recargar()
        self.assertEqual(ctx.conf["bovedas"], ["C"])
        self.assertIsNone(ctx.error_conf)

    def test_recargar_sin_carpeta_no_hace_nada(self):
        ctx = contexto_vacio(self)
        antes = ctx.conf
        self.assertIs(ctx.recargar(), antes)

    def test_el_modo_demo_esta_apagado_salvo_que_se_pida(self):
        self.assertIs(Contexto(".", ".").demo, False)
        self.assertIs(contexto_vacio(self).demo, False)
        self.assertIs(Contexto(".", ".", demo=True).demo, True)
        self.assertIs(Contexto(".", ".", demo=1).demo, True)

    def test_contexto_desde_entorno(self):
        base = carpeta_temporal(self)
        aqui = base / "proyecto"
        aqui.mkdir()
        escribir(aqui, "mother_hq.json", json.dumps({"raiz": "bov", "bovedas": ["A"]}))
        ctx = config.contexto_desde_entorno(aqui=aqui, entorno={})
        self.assertEqual(ctx.raiz, (aqui / "bov").resolve())
        self.assertEqual(ctx.datos, (aqui / "datos").resolve())
        self.assertEqual(ctx.conf["bovedas"], ["A"])
        self.assertEqual(ctx.carpeta_conf, aqui)


class TestMigrarRegistro(unittest.TestCase):
    def test_copia_una_vez_sin_pisar_ni_borrar_el_original(self):
        aqui = carpeta_temporal(self) / "proyecto"
        aqui.mkdir()
        escribir(aqui, "decisiones.jsonl", '{"accion": "x"}\n')
        ctx = Contexto(aqui.parent, aqui / "datos", aqui=aqui)
        self.assertTrue(config.migrar_registro(ctx))
        self.assertEqual(ctx.ruta_registro.read_bytes(), (aqui / "decisiones.jsonl").read_bytes())
        ctx.ruta_registro.write_bytes(b"nuevo\n")
        self.assertFalse(config.migrar_registro(ctx))
        self.assertEqual(ctx.ruta_registro.read_bytes(), b"nuevo\n")
        self.assertTrue((aqui / "decisiones.jsonl").exists())

    def test_sin_registro_antiguo_no_hace_nada(self):
        aqui = carpeta_temporal(self) / "proyecto"
        aqui.mkdir()
        ctx = Contexto(aqui.parent, aqui / "datos", aqui=aqui)
        self.assertFalse(config.migrar_registro(ctx))
        self.assertFalse(Path(ctx.ruta_registro).exists())


class TestConfiguracionVersionada(unittest.TestCase):
    """Los JSON que viajan con el código solo pueden usar claves que la aplicación conoce."""

    def comprobar(self, nombre):
        datos = json.loads((RAIZ_REPO / nombre).read_text(encoding="utf-8"))
        self.assertIsInstance(datos, dict, nombre)
        self.assertLessEqual(set(datos), set(config.CONF_DEF), nombre)
        for clave, valor in datos.items():
            if isinstance(config.CONF_DEF[clave], dict):
                self.assertIsInstance(valor, dict, "%s: %s" % (nombre, clave))
                self.assertLessEqual(set(valor), set(config.CONF_DEF[clave]), "%s: %s" % (nombre, clave))
        return datos

    def test_la_configuracion_comun(self):
        self.assertIn("Mother-hq-vault", self.comprobar(config.FICHERO)["bovedas"])

    def test_el_ejemplo_de_configuracion_local(self):
        datos = self.comprobar("mother_hq.local.ejemplo.json")
        self.assertTrue(datos["telegram"]["activo"])
        self.assertEqual(config.fusionar(config.CONF_DEF, datos)["claude"]["comando"], "claude")

    def test_el_ejemplo_no_se_confunde_con_la_configuracion_local_real(self):
        self.assertNotEqual("mother_hq.local.ejemplo.json", config.FICHERO_LOCAL)
        ignorado = (RAIZ_REPO / ".gitignore").read_text(encoding="utf-8").split()
        self.assertIn(config.FICHERO_LOCAL, ignorado)
        self.assertNotIn("mother_hq.local.ejemplo.json", ignorado)

    def test_el_ejemplo_no_lleva_secretos_ni_correos_reales(self):
        texto = (RAIZ_REPO / "mother_hq.local.ejemplo.json").read_text(encoding="utf-8")
        for correo in re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", texto):
            self.assertTrue(correo.endswith("@example.com"), correo)
        self.assertNotRegex(texto, r"(?i)clave|password|token")


if __name__ == "__main__":
    unittest.main()
