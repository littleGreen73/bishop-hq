"""Guardas del repositorio: sin los nombres de antes, secretos fuera de git, lanzadores y documentos al día."""
import contextlib
import io
import json
import os
import plistlib
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from bishop import cli, config, mcp, servidor

from .ayuda import NOMBRES_ANTIGUOS

RAIZ = Path(__file__).resolve().parent.parent

# Lo único que puede nombrar lo de antes es la guía que explica la mudanza.
PERMITIDOS = ("docs/MIGRACION.md",)
# No viajan con el código: datos de uso, configuración privada y secretos (estos ni se abren).
CARPETAS_AJENAS = (".git", "__pycache__", "node_modules", ".venv", "venv")
RUTAS_AJENAS = ("datos", "demo/.datos")
FICHEROS_AJENOS = ("bishop.local.json", "decisiones.jsonl", "estado.js", ".gmail_clave", ".telegram_token", ".env")
MAX_BYTES = 2 * 1024 * 1024
MARCADOR_RUTA = "RUTA_A_BISHOP"
RE_ENLACE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
RE_FILA_CONFIG = re.compile(r"^\| `([a-z_]+(?:\.[a-z_]+)?)` \| `([^`]*)` \|", re.M)
RE_FILA_HERRAMIENTA = re.compile(r"^\| `([a-z_]+)` \|", re.M)
RUTAS_SIN_TABLA = ("/estado.js", "/favicon.ico", "/api/apagar", "/mcp")


def ficheros_del_repositorio():
    """Rutas relativas (con «/») de los ficheros que viajan con el código."""
    salida = []
    for carpeta, subcarpetas, nombres in os.walk(str(RAIZ)):
        base = Path(carpeta)
        subcarpetas[:] = [d for d in subcarpetas
                          if d not in CARPETAS_AJENAS and (base / d).relative_to(RAIZ).as_posix() not in RUTAS_AJENAS]
        for nombre in nombres:
            if nombre not in FICHEROS_AJENOS:
                salida.append((base / nombre).relative_to(RAIZ).as_posix())
    return sorted(salida)


def git(*argumentos):
    """Resultado de `git` en la raíz del repositorio; None si no hay git o esto no es un repositorio."""
    if shutil.which("git") is None or not (RAIZ / ".git").exists():
        return None
    return subprocess.run(["git"] + list(argumentos), cwd=str(RAIZ), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, timeout=60)


def lineas(nombre):
    return [l.strip() for l in (RAIZ / nombre).read_text(encoding="utf-8").splitlines()]


def claves_de_configuracion():
    """{«clave» o «grupo.clave»: valor por defecto} de la configuración del programa."""
    plano = {}
    for clave, valor in config.CONF_DEF.items():
        if isinstance(valor, dict):
            for subclave, v in valor.items():
                plano["%s.%s" % (clave, subclave)] = v
        else:
            plano[clave] = valor
    return plano


def apartado(texto, numero):
    """El apartado «## numero. …» de un documento, hasta el siguiente apartado de nivel 2."""
    m = re.search(r"^## %d\. .*?(?=^## |\Z)" % numero, texto, re.S | re.M)
    if m is None:
        raise AssertionError("falta el apartado %d" % numero)
    return m.group(0)


class TestNombresDeAntes(unittest.TestCase):
    """Tras la mudanza a BISHOP no queda nada con el nombre anterior, salvo la guía de migración."""

    @classmethod
    def setUpClass(cls):
        cls.rutas = ficheros_del_repositorio()

    def test_se_revisa_todo_el_repositorio(self):
        for esperada in ("README.md", "docs/MIGRACION.md", "docs/ESQUEMA.md", "index.html", "bishop/cli.py",
                         "tests/ayuda.py", "demo/manifiesto.json"):
            self.assertIn(esperada, self.rutas)
        for ajena in ("bishop.local.json", "decisiones.jsonl", ".gmail_clave", ".telegram_token"):
            self.assertNotIn(ajena, self.rutas)
        self.assertFalse([r for r in self.rutas if r.startswith(("datos/", ".git/", "demo/.datos/"))])

    def test_ningun_fichero_se_llama_como_antes(self):
        for ruta in self.rutas:
            plano = ruta.lower().replace("-", "_").replace(" ", "_")
            with self.subTest(ruta):
                for antiguo in NOMBRES_ANTIGUOS:
                    self.assertNotIn(antiguo.lower().replace("-", "_").replace(" ", "_"), plano)

    def test_ningun_texto_usa_los_nombres_de_antes(self):
        for ruta in self.rutas:
            fichero = RAIZ / ruta
            if ruta in PERMITIDOS or fichero.stat().st_size > MAX_BYTES:
                continue
            texto = fichero.read_bytes().decode("utf-8", "replace")
            with self.subTest(ruta):
                for antiguo in NOMBRES_ANTIGUOS:
                    self.assertNotIn(antiguo, texto)

    def test_la_guia_de_migracion_si_cuenta_lo_de_antes(self):
        texto = (RAIZ / PERMITIDOS[0]).read_text(encoding="utf-8")
        for antiguo in NOMBRES_ANTIGUOS:
            self.assertIn(antiguo, texto)


class TestGit(unittest.TestCase):
    """Lo privado no entra en git y los lanzadores conservan sus saltos de línea."""

    def test_gitignore_cubre_los_secretos_y_los_datos_de_uso(self):
        ignorado = lineas(".gitignore")
        for esperada in (".gmail_clave", ".telegram_token", ".env", "bishop.local.json", "/datos/", "/demo/.datos/",
                         "/estado.js", "/decisiones.jsonl"):
            self.assertIn(esperada, ignorado)

    def test_gitattributes_fija_los_saltos_de_linea_de_los_lanzadores(self):
        fijados = lineas(".gitattributes")
        for esperada in ("*.command text eol=lf", "*.plist text eol=lf", "*.bat text eol=crlf", "*.py text eol=lf"):
            self.assertIn(esperada, fijados)

    def test_git_no_sigue_ningun_secreto_ni_dato_de_uso(self):
        r = git("ls-files", "--", ".gmail_clave", ".telegram_token", ".env", "bishop.local.json", "datos",
                "decisiones.jsonl", "estado.js")
        if r is None:
            self.skipTest("sin git o sin repositorio")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.split(), [])

    def test_el_command_se_guarda_con_permiso_de_ejecucion(self):
        r = git("ls-files", "-s", "--", "abrir-bishop.command")
        if r is None:
            self.skipTest("sin git o sin repositorio")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("100755 "), r.stdout)


class TestLanzadores(unittest.TestCase):
    """Los lanzadores arrancan el paquete `bishop` con opciones que la línea de órdenes entiende."""

    def entiende(self, palabras):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            try:
                return cli.analizar(palabras)
            except SystemExit:
                self.fail("la línea de órdenes no entiende %r: %s" % (palabras, err.getvalue().strip()))

    def argumentos_tras_el_modulo(self, texto):
        m = re.search(r"-m bishop(.*)", texto)
        self.assertIsNotNone(m, "el lanzador no arranca «-m bishop»")
        return m.group(1).split()

    def test_el_bat_reinicia_el_paquete_con_saltos_de_windows(self):
        datos = (RAIZ / "Abrir BISHOP.bat").read_bytes()
        texto = datos.decode("ascii")
        self.assertIsNone(re.search(r"(?<!\r)\n", texto), "todos los saltos deben ser CRLF")
        self.assertIn("8770", texto)
        self.assertNotIn("--servir", texto)
        a = self.entiende(self.argumentos_tras_el_modulo(texto))
        self.assertTrue(a.reiniciar)

    def test_el_command_del_mac_lleva_shebang_y_saltos_de_unix(self):
        datos = (RAIZ / "abrir-bishop.command").read_bytes()
        self.assertTrue(datos.startswith(b"#!/bin/bash\n"))
        self.assertNotIn(b"\r", datos)
        texto = datos.decode("utf-8")
        self.assertIn('cd "$(dirname "$0")"', texto)
        self.assertIn("8770", texto)
        self.assertNotIn("--servir", texto)
        a = self.entiende(self.argumentos_tras_el_modulo(texto))
        self.assertTrue(a.reiniciar)

    def test_el_plist_arranca_el_servidor_en_segundo_plano(self):
        with open(str(RAIZ / "bishop.plist"), "rb") as f:
            datos = plistlib.load(f)
        self.assertEqual(datos["Label"], "com.bishop.servidor")
        argumentos = datos["ProgramArguments"]
        self.assertEqual(argumentos[:4], ["/usr/bin/python3", "-u", "-m", "bishop"])
        a = self.entiende(argumentos[4:])
        self.assertTrue(a.siempre)
        self.assertTrue(a.no_abrir)
        self.assertFalse(a.reiniciar)
        self.assertEqual(datos["WorkingDirectory"], MARCADOR_RUTA)
        self.assertIs(datos["RunAtLoad"], True)
        self.assertIs(datos["KeepAlive"], True)
        self.assertEqual(datos["StandardOutPath"], datos["StandardErrorPath"])


class TestDocumentacion(unittest.TestCase):
    """Los documentos existen, no tienen enlaces rotos y el README cita todas las opciones del programa."""

    DOCUMENTOS = ("README.md", "GUIA-PILOTO.md", "TRASPASO.md", "docs/ESQUEMA.md", "docs/MIGRACION.md")

    def test_los_documentos_existen(self):
        for nombre in self.DOCUMENTOS:
            with self.subTest(nombre):
                self.assertTrue((RAIZ / nombre).is_file())

    def test_los_enlaces_locales_apuntan_a_algo_que_existe(self):
        enlaces = 0
        for nombre in self.DOCUMENTOS:
            documento = RAIZ / nombre
            for destino in RE_ENLACE.findall(documento.read_text(encoding="utf-8")):
                if destino.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                enlaces += 1
                with self.subTest("%s -> %s" % (nombre, destino)):
                    self.assertTrue((documento.parent / destino.split("#")[0]).exists())
        self.assertGreater(enlaces, 3)

    def test_el_readme_documenta_todas_las_opciones_de_la_linea_de_ordenes(self):
        salida = io.StringIO()
        with mock.patch.dict(os.environ, {"COLUMNS": "300"}):
            with contextlib.redirect_stdout(salida):
                with self.assertRaises(SystemExit):
                    cli.analizar(["--help"])
        opciones = set(re.findall(r"--[a-z][a-z-]*", salida.getvalue())) - {"--help"}
        self.assertGreaterEqual(len(opciones), 12)
        readme = (RAIZ / "README.md").read_text(encoding="utf-8")
        for opcion in sorted(opciones):
            with self.subTest(opcion):
                self.assertIn(opcion, readme)

    def test_la_guia_explica_como_instalar_el_plist(self):
        guia = (RAIZ / "GUIA-PILOTO.md").read_text(encoding="utf-8")
        self.assertIn(MARCADOR_RUTA, guia)
        self.assertIn("bishop.plist", guia)
        self.assertIn("chmod +x abrir-bishop.command", guia)


class TestEsquema(unittest.TestCase):
    """docs/ESQUEMA.md recoge todo lo que ofrece el programa, y lo recoge tal como es."""

    @classmethod
    def setUpClass(cls):
        cls.texto = (RAIZ / "docs/ESQUEMA.md").read_text(encoding="utf-8")

    def test_cada_clave_de_configuracion_sale_con_su_valor_por_defecto(self):
        filas = dict(RE_FILA_CONFIG.findall(apartado(self.texto, 1)))
        claves = claves_de_configuracion()
        self.assertGreaterEqual(len(claves), 20)
        for clave, defecto in sorted(claves.items()):
            with self.subTest(clave):
                self.assertIn(clave, filas)
                self.assertEqual(filas[clave], json.dumps(defecto, ensure_ascii=False))

    def test_la_tabla_de_configuracion_no_inventa_claves(self):
        filas = set(dict(RE_FILA_CONFIG.findall(apartado(self.texto, 1))))
        self.assertEqual(sorted(filas - set(claves_de_configuracion())), [])

    def test_cada_ruta_http_esta_documentada(self):
        rutas = set(servidor.PAGINAS) | set(servidor.GETS) | set(servidor.POSTS) | set(RUTAS_SIN_TABLA)
        self.assertGreaterEqual(len(rutas), 25)
        for ruta in sorted(rutas):
            with self.subTest(ruta):
                self.assertIn("`%s`" % ruta, apartado(self.texto, 3))

    def test_cada_herramienta_mcp_esta_documentada_y_no_sobra_ninguna(self):
        documentadas = set(RE_FILA_HERRAMIENTA.findall(apartado(self.texto, 5)))
        self.assertEqual(sorted(documentadas), sorted(mcp.HERRAMIENTAS))

    def test_los_comandos_de_telegram_estan_documentados(self):
        telegram = apartado(self.texto, 6)
        for comando in ("/status", "/ahora", "/foco"):
            with self.subTest(comando):
                self.assertIn(comando, telegram)


if __name__ == "__main__":
    unittest.main()
