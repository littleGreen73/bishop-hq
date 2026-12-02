"""Guarda de compatibilidad: el paquete tiene que arrancar con el Python 3.9 del Mac Mini y sin instalar nada.

Es un análisis estático para que se cumpla también cuando se desarrolla con un Python más nuevo. Cada detector
tiene sus autopruebas, para que no pueda pasar «en vacío». La comprobación de verdad es ejecutar la suite con 3.9:
    uv run --no-project --python 3.9 python -m unittest discover -s tests -t .
"""
import ast
import io
import sys
import tokenize
import unittest
from pathlib import Path

PAQUETE = Path(__file__).resolve().parent.parent / "mother_hq"
FICHEROS = sorted(PAQUETE.glob("*.py"))

MODULOS_NUEVOS = {"tomllib", "asyncio.taskgroups", "asyncio.timeouts", "wsgiref.types"}
NOMBRES_NUEVOS = {
    ("datetime", "UTC"), ("itertools", "pairwise"), ("itertools", "batched"), ("enum", "StrEnum"),
    ("typing", "TypeAlias"), ("typing", "ParamSpec"), ("typing", "Self"), ("typing", "TypeGuard"),
    ("typing", "override"), ("contextlib", "chdir"), ("types", "NoneType"), ("types", "UnionType"),
}
ATRIBUTOS_NUEVOS = {"UTC", "pairwise", "batched", "bit_count", "StrEnum", "TypeAlias", "ParamSpec", "NoneType", "UnionType"}
BUILTINS_NUEVOS = {"aiter", "anext", "ExceptionGroup", "BaseExceptionGroup", "EncodingWarning"}
PARAMETROS_NUEVOS = {"kw_only", "slots", "process_group", "onexc", "root_dir", "ignore_cleanup_errors"}


def _arbol(src):
    return ast.parse(src, feature_version=(3, 9))


def sintaxis_no_portable(src):
    try:
        _arbol(src)
    except SyntaxError as e:
        return ["línea %s: %s" % (e.lineno, e.msg)]
    return []


def _anotaciones(arbol):
    for n in ast.walk(arbol):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = n.args
            for arg in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg]:
                if arg is not None and arg.annotation is not None:
                    yield arg.annotation
            if n.returns is not None:
                yield n.returns
        elif isinstance(n, ast.AnnAssign):
            yield n.annotation


def _es_barra(n):
    return isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr)


def uniones_con_barra(src):
    """`int | None` en anotaciones o dentro de isinstance(): en 3.9 revienta al ejecutarse."""
    arbol = _arbol(src)
    diferidas = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and any(a.name == "annotations" for a in n.names)
                    for n in arbol.body)
    malos = []
    if not diferidas:
        for anotacion in _anotaciones(arbol):
            malos.extend("línea %d: unión con | en una anotación" % x.lineno for x in ast.walk(anotacion) if _es_barra(x))
    for n in ast.walk(arbol):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("isinstance", "issubclass")
                and len(n.args) == 2 and _es_barra(n.args[1])):
            malos.append("línea %d: %s con una unión con |" % (n.lineno, n.func.id))
    return malos


def apis_posteriores(src):
    malos = []
    for n in ast.walk(_arbol(src)):
        if isinstance(n, ast.Import):
            malos.extend("línea %d: import %s" % (n.lineno, a.name) for a in n.names if a.name in MODULOS_NUEVOS)
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            if n.module in MODULOS_NUEVOS:
                malos.append("línea %d: from %s" % (n.lineno, n.module))
            malos.extend("línea %d: %s.%s" % (n.lineno, n.module, a.name) for a in n.names if (n.module, a.name) in NOMBRES_NUEVOS)
        elif isinstance(n, ast.Attribute) and n.attr in ATRIBUTOS_NUEVOS:
            malos.append("línea %d: .%s" % (n.lineno, n.attr))
        elif isinstance(n, ast.Name) and n.id in BUILTINS_NUEVOS:
            malos.append("línea %d: %s" % (n.lineno, n.id))
        elif isinstance(n, ast.Call):
            for k in n.keywords:
                if k.arg in PARAMETROS_NUEVOS or (k.arg == "strict" and isinstance(n.func, ast.Name) and n.func.id == "zip"):
                    malos.append("línea %d: parámetro %s=" % (n.lineno, k.arg))
    return malos


def importaciones_no_estandar(src, estandar):
    malos = []
    for n in ast.walk(_arbol(src)):
        if isinstance(n, ast.Import):
            nombres = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            nombres = [n.module]
        else:
            continue
        malos.extend("línea %d: %s" % (n.lineno, x) for x in nombres if x.split(".")[0] not in estandar and x.split(".")[0] != "mother_hq")
    return malos


def _comillas(texto):
    texto = texto.lstrip("rRbBuUfF")
    return texto[:3] if texto[:3] in ('"""', "'''") else texto[:1]


def _chocan(exterior, interior):
    """Dentro de una f-string, las mismas comillas solo valen en 3.12+; un ' suelto dentro de ''' sí es válido en 3.9."""
    return interior[0] == exterior[0] and not (len(exterior) == 3 and len(interior) == 1)


def fstrings_no_portables(src):
    """PEP 701 (3.12+): comillas repetidas, barras invertidas, comentarios o saltos de línea dentro de las llaves de una f-string."""
    inicio, fin = tokenize.FSTRING_START, tokenize.FSTRING_END
    pila, malos = [], []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == inicio:
            q = _comillas(tok.string)
            if pila and pila[-1]["llaves"] > 0 and any(_chocan(p["q"], q) for p in pila):
                malos.append("línea %d: f-string dentro de otra con las mismas comillas" % tok.start[0])
            pila.append({"q": q, "llaves": 0})
            continue
        if tok.type == fin:
            pila.pop()
            continue
        if not pila:
            continue
        actual = pila[-1]
        if tok.type == tokenize.OP and tok.string == "{":
            actual["llaves"] += 1
        elif tok.type == tokenize.OP and tok.string == "}":
            actual["llaves"] -= 1
        elif actual["llaves"] > 0:
            if tok.type == tokenize.STRING:
                if any(_chocan(p["q"], _comillas(tok.string)) for p in pila):
                    malos.append("línea %d: comillas repetidas dentro de una f-string" % tok.start[0])
                if "\\" in tok.string:
                    malos.append("línea %d: barra invertida dentro de una f-string" % tok.start[0])
            elif tok.type == tokenize.COMMENT:
                malos.append("línea %d: comentario dentro de una f-string" % tok.start[0])
            elif tok.type == tokenize.NL and len(actual["q"]) == 1:
                malos.append("línea %d: salto de línea dentro de las llaves de una f-string" % tok.start[0])
    return malos


def leer(ruta):
    return ruta.read_text(encoding="utf-8")


class TestElPaqueteEsPortable(unittest.TestCase):
    def test_se_ven_todos_los_modulos(self):
        nombres = {f.stem for f in FICHEROS}
        self.assertGreaterEqual(len(FICHEROS), 17)
        self.assertLessEqual({"__init__", "__main__", "cli", "servidor", "estado", "config"}, nombres)

    def comprobar(self, detector, *args):
        problemas = ["%s %s" % (f.name, p) for f in FICHEROS for p in detector(leer(f), *args)]
        self.assertEqual(problemas, [])

    def test_sintaxis_de_python_3_9(self):
        self.comprobar(sintaxis_no_portable)

    def test_sin_uniones_con_barra(self):
        self.comprobar(uniones_con_barra)

    def test_sin_apis_posteriores_a_python_3_9(self):
        self.comprobar(apis_posteriores)

    @unittest.skipUnless(hasattr(sys, "stdlib_module_names"), "hace falta Python 3.10+ para conocer la biblioteca estándar")
    def test_solo_biblioteca_estandar(self):
        self.comprobar(importaciones_no_estandar, sys.stdlib_module_names)

    @unittest.skipIf(sys.version_info < (3, 12), "antes de 3.12 el propio intérprete rechaza esas f-strings")
    def test_fstrings_que_tambien_entiende_python_3_9(self):
        self.comprobar(fstrings_no_portables)


class TestLosDetectores(unittest.TestCase):
    def test_sintaxis(self):
        self.assertEqual(sintaxis_no_portable("x = 1\n"), [])
        self.assertEqual(len(sintaxis_no_portable("match x:\n    case 1:\n        pass\n")), 1)
        self.assertEqual(len(sintaxis_no_portable("try:\n    pass\nexcept* OSError:\n    pass\n")), 1)
        self.assertEqual(len(sintaxis_no_portable("def f[T](x: T):\n    return x\n")), 1)

    def test_uniones(self):
        self.assertEqual(uniones_con_barra("def f(x: int | None = None) -> str | None:\n    pass\n"),
                         ["línea 1: unión con | en una anotación"] * 2)
        self.assertEqual(len(uniones_con_barra("class A:\n    x: int | str = 1\n")), 1)
        self.assertEqual(len(uniones_con_barra("def f(*a: int | str, **k: dict | None):\n    pass\n")), 2)
        self.assertEqual(len(uniones_con_barra("ok = isinstance(x, int | str)\n")), 1)
        self.assertEqual(uniones_con_barra("def f(x: 'int | None' = None):\n    pass\n"), [])
        self.assertEqual(uniones_con_barra("flags = a | b\nconjunto = {1} | {2}\n"), [])
        self.assertEqual(uniones_con_barra("from __future__ import annotations\n\ndef f(x: int | None):\n    pass\n"), [])

    def test_apis_posteriores(self):
        self.assertEqual(apis_posteriores("import os\nimport json\nfrom datetime import date, timezone\n"), [])
        for src in ("import tomllib\n", "from datetime import UTC\n", "import datetime\nx = datetime.UTC\n",
                    "from itertools import pairwise\n", "zip(a, b, strict=True)\n", "x = (5).bit_count()\n",
                    "from dataclasses import dataclass\n\n@dataclass(slots=True)\nclass A:\n    pass\n",
                    "raise ExceptionGroup('x', [])\n", "import shutil\nshutil.rmtree(p, onexc=f)\n"):
            self.assertEqual(len(apis_posteriores(src)), 1, src)
        self.assertEqual(apis_posteriores("zip(a, b)\nsorted(x, key=len)\n"), [])

    def test_importaciones(self):
        estandar = {"os", "json", "re"}
        self.assertEqual(importaciones_no_estandar("import os, json\nfrom re import sub\nfrom . import md\nfrom mother_hq import md\n", estandar), [])
        self.assertEqual(importaciones_no_estandar("import requests\nfrom yaml import safe_load\nimport os.path\n", estandar),
                         ["línea 1: requests", "línea 2: yaml"])
        self.assertEqual(importaciones_no_estandar("def f():\n    import numpy\n", estandar), ["línea 2: numpy"])

    @unittest.skipIf(sys.version_info < (3, 12), "hacen falta los tokens de f-string de 3.12+")
    def test_fstrings(self):
        buenas = [
            'x = f"{d[\'a\']}"\n', "x = f'{d[\"a\"]}'\n", 'x = f"""{d["a"]}"""\n', "x = f\"{f'{y}'}\"\n",
            'x = f"{a:>{w}}"\n', 'x = f"{{literal}} {a}"\n', "x = f\"{ {'a': 1}['a'] }\"\n", 'x = f"""{a\n}"""\n', 'x = "sin f"\n',
        ]
        for src in buenas:
            self.assertEqual(fstrings_no_portables(src), [], src)
        malas = [
            'x = f"{d["a"]}"\n', "x = f'{d['a']}'\n", 'x = f"{f"{y}"}"\n', 'x = f"""{f"""{y}"""}"""\n',
            r'''x = f"{'\n'.join(a)}"''' + "\n", 'x = f"{a  # nota\n}"\n', 'x = f"{a\n}"\n',
        ]
        for src in malas:
            self.assertTrue(fstrings_no_portables(src), src)
        self.assertEqual(fstrings_no_portables('x = f"{d["a"]}"\n'), ["línea 1: comillas repetidas dentro de una f-string"])
        self.assertEqual(fstrings_no_portables('x = f"{f"{y}"}"\n'), ["línea 1: f-string dentro de otra con las mismas comillas"])


if __name__ == "__main__":
    unittest.main()
