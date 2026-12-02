"""Pruebas de los datos de ejemplo (demo/) y de su materialización."""
import json
import os
import re
import shutil
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from mother_hq import demo

from .ayuda import NOMBRES_ANTIGUOS

RAIZ = Path(__file__).resolve().parent.parent
ORIGEN = RAIZ / "demo"
HOY = date(2026, 11, 4)

RE_CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
RE_RUTA_PERSONAL = re.compile(r"[A-Za-z]:\\Users\\|/Users/|/home/")


def ficheros(raiz):
    return [p for p in sorted(Path(raiz).rglob("*")) if p.is_file()]


def arbol(raiz):
    """ruta relativa -> (contenido, fecha de modificación) de los ficheros, salvo la marca (lleva la hora real)."""
    return {p.relative_to(raiz).as_posix(): (p.read_bytes(), round(p.stat().st_mtime))
            for p in ficheros(raiz) if p.name != demo.MARCA}


def sin_duplicados(pares):
    claves = [k for k, _ in pares]
    if len(claves) != len(set(claves)):
        raise ValueError("claves repetidas: {}".format(sorted(k for k in set(claves) if claves.count(k) > 1)))
    return dict(pares)


def fuentes_de(texto):
    """Lista de rutas de la cabecera «fuentes:» de una nota (en línea o como lista con guiones)."""
    m = re.search(r"^fuentes:[ \t]*(.*)$", texto, re.M)
    if not m:
        return []
    resto = m.group(1).strip()
    if resto.startswith("["):
        return [x.strip() for x in resto.strip("[]").split(",") if x.strip()]
    cola = texto[m.end():].split("\n")[1:]
    out = []
    for linea in cola:
        g = re.match(r"\s+-\s+(.+)$", linea)
        if not g:
            break
        out.append(g.group(1).strip())
    return out


class SustitucionTest(unittest.TestCase):
    def test_marcadores(self):
        casos = {
            "{{HOY}}": "2026-11-04",
            "{{HOY-3}}": "2026-11-01",
            "{{HOY+10}}": "2026-11-14",
            "{{DMY:HOY+30}}": "04/12/2026",
            "{{DMY:HOY-1}}": "03/11/2026",
            "{{ICS:HOY+2}}T100000": "20261106T100000",
        }
        for texto, esperado in casos.items():
            with self.subTest(texto):
                self.assertEqual(demo.sustituir(texto, HOY), esperado)

    def test_cambio_de_mes_y_de_anio(self):
        self.assertEqual(demo.sustituir("{{HOY+5}}", date(2026, 12, 30)), "2027-01-04")
        self.assertEqual(demo.sustituir("{{HOY-5}}", date(2027, 1, 2)), "2026-12-28")
        self.assertEqual(demo.sustituir("{{DMY:HOY+1}}", date(2028, 2, 28)), "29/02/2028")

    def test_varios_en_una_linea(self):
        self.assertEqual(demo.sustituir("{{HOY-1}} → {{HOY+1}}", HOY), "2026-11-03 → 2026-11-05")

    def test_lo_que_no_es_un_marcador_no_cambia(self):
        texto = "{HOY} {{OTRA}} {{HOY*2}} HOY+1 {{ics:HOY}}"
        self.assertEqual(demo.sustituir(texto, HOY), texto)


class ManifiestoTest(unittest.TestCase):
    def setUp(self):
        self.manifiesto = json.loads((ORIGEN / "manifiesto.json").read_text(encoding="utf-8"),
                                     object_pairs_hook=sin_duplicados)

    def test_version(self):
        self.assertEqual(self.manifiesto["version"], 1)

    def test_todas_las_claves_existen_y_los_dias_son_validos(self):
        self.assertGreater(len(self.manifiesto["dias_atras"]), 30)
        for ruta, dias in self.manifiesto["dias_atras"].items():
            with self.subTest(ruta):
                self.assertTrue((ORIGEN / ruta).is_file())
                self.assertIsInstance(dias, int)
                self.assertGreaterEqual(dias, 0)

    def test_el_reparto_estable_de_lo_no_listado_cae_dentro_de_las_semanas_previstas(self):
        for p in ficheros(ORIGEN / "bovedas"):
            ruta = p.relative_to(ORIGEN).as_posix()
            self.assertTrue(0 <= demo._dias_atras(ruta, self.manifiesto) < 120, ruta)


class MaterializarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="mother-hq-test-"))
        cls.dest = demo.materializar(cls.tmp / "demo", hoy=HOY)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(str(cls.tmp), ignore_errors=True)

    def test_estructura(self):
        for ruta in ("bovedas/Hodie-vault/00_STATUS_CLIENTE.md", "bovedas/Criba-vault/00_STATUS_CLIENTE.md",
                     "bovedas/Software-Factory-vault/00_STATUS_CLIENTE.md", "bovedas/Knowledge-vault/index.md",
                     "fuentes/gmail.json", "fuentes/calendario.ics", "datos/decisiones.jsonl", demo.MARCA):
            with self.subTest(ruta):
                self.assertTrue((self.dest / ruta).is_file())
        self.assertFalse((self.dest / "manifiesto.json").exists())

    def test_mismos_ficheros_que_el_origen(self):
        esperados = {p.relative_to(ORIGEN).as_posix() for p in ficheros(ORIGEN)} - {"manifiesto.json"}
        obtenidos = {p.relative_to(self.dest).as_posix() for p in ficheros(self.dest)} - {demo.MARCA}
        self.assertEqual(obtenidos, esperados)

    def test_no_quedan_marcadores_sin_sustituir(self):
        for p in ficheros(self.dest):
            if p.name != demo.MARCA:
                with self.subTest(p.name):
                    self.assertNotIn("{{", p.read_text(encoding="utf-8"))

    def test_codificacion_utf8_sin_bom_y_saltos_lf(self):
        for p in ficheros(self.dest):
            datos = p.read_bytes()
            with self.subTest(p.name):
                datos.decode("utf-8")
                self.assertFalse(datos.startswith(b"\xef\xbb\xbf"))
                self.assertNotIn(b"\r", datos)

    def test_fechas_sustituidas(self):
        status = (self.dest / "bovedas/Hodie-vault/00_STATUS_CLIENTE.md").read_text(encoding="utf-8")
        self.assertIn("03/11/2026", status)
        ics = (self.dest / "fuentes/calendario.ics").read_text(encoding="utf-8")
        self.assertIn("DTSTART:20261104T100000", ics)
        primero = json.loads((self.dest / "fuentes/gmail.json").read_text(encoding="utf-8"))["correos"][0]
        self.assertEqual(primero["fecha"], "2026-11-04")

    def test_los_json_son_validos(self):
        json.loads((self.dest / "fuentes/gmail.json").read_text(encoding="utf-8"))
        lineas = (self.dest / "datos/decisiones.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(len(lineas), 5)
        for linea in lineas:
            datetime.strptime(json.loads(linea)["cuando"], "%Y-%m-%dT%H:%M:%S")

    def test_fechas_de_modificacion(self):
        manifiesto = demo.leer_manifiesto(ORIGEN)
        for ruta, dias in manifiesto["dias_atras"].items():
            with self.subTest(ruta):
                obtenida = datetime.fromtimestamp(round((self.dest / ruta).stat().st_mtime))
                self.assertEqual(obtenida, datetime(2026, 11, 4, 12, 0) - timedelta(days=dias))

    def test_fechas_de_modificacion_de_lo_no_listado_estan_en_las_ultimas_semanas(self):
        for p in ficheros(self.dest / "bovedas"):
            antiguedad = datetime(2026, 11, 4, 12, 0) - datetime.fromtimestamp(round(p.stat().st_mtime))
            with self.subTest(p.name):
                self.assertTrue(timedelta(0) <= antiguedad < timedelta(days=120))

    def test_es_determinista(self):
        otra = demo.materializar(self.tmp / "otra", hoy=HOY)
        self.assertEqual(arbol(otra), arbol(self.dest))

    def test_cambia_con_el_dia(self):
        manana = demo.materializar(self.tmp / "manana", hoy=HOY + timedelta(days=1))
        a, b = arbol(self.dest), arbol(manana)
        ruta = "bovedas/Hodie-vault/00_STATUS_CLIENTE.md"
        self.assertNotEqual(a[ruta][0], b[ruta][0])
        self.assertEqual(b[ruta][1] - a[ruta][1], 86400)

    def test_el_origen_no_se_modifica(self):
        self.assertIn("{{HOY", (ORIGEN / "fuentes/gmail.json").read_text(encoding="utf-8"))
        self.assertTrue((ORIGEN / "manifiesto.json").is_file())
        self.assertFalse((ORIGEN / demo.MARCA).exists())

    def test_las_fuentes_de_cada_nota_del_wiki_existen(self):
        vault = self.dest / "bovedas/Knowledge-vault"
        notas = ficheros(vault / "wiki")
        self.assertGreaterEqual(len(notas), 9)
        for nota in notas:
            fuentes = fuentes_de(nota.read_text(encoding="utf-8"))
            with self.subTest(nota.name):
                self.assertTrue(fuentes)
                for f in fuentes:
                    self.assertTrue((vault / f).is_file(), f)

    def test_las_referencias_del_registro_existen(self):
        for linea in (self.dest / "datos/decisiones.jsonl").read_text(encoding="utf-8").splitlines():
            reg = json.loads(linea)
            ref = reg.get("id") or reg.get("archivo")
            if ref:
                with self.subTest(ref):
                    self.assertTrue((self.dest / "bovedas" / ref).is_file())


class ContextoTest(unittest.TestCase):
    def test_el_contexto_de_la_demo_esta_aislado_de_los_servicios_reales(self):
        tmp = Path(tempfile.mkdtemp(prefix="mother-hq-test-"))
        self.addCleanup(shutil.rmtree, str(tmp), ignore_errors=True)
        (tmp / "aqui").mkdir()
        ctx = demo.contexto(tmp / "demo", hoy=HOY, aqui=tmp / "aqui")
        self.assertIs(ctx.demo, True)
        for servicio in ("ollama", "claude", "telegram"):
            with self.subTest(servicio=servicio):
                self.assertIs(ctx.conf[servicio]["activo"], False)
        self.assertEqual(ctx.datos, (tmp / "demo" / "datos").resolve())
        self.assertEqual(ctx.raiz, (tmp / "demo" / "bovedas").resolve())
        self.assertEqual(ctx.hoy(), HOY)


class SeguridadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mother-hq-test-"))

    def tearDown(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def test_no_vacia_una_carpeta_ajena(self):
        ajena = self.tmp / "ajena"
        ajena.mkdir()
        (ajena / "no-tocar.txt").write_text("importante", encoding="utf-8")
        with self.assertRaises(ValueError):
            demo.materializar(ajena, hoy=HOY)
        self.assertEqual((ajena / "no-tocar.txt").read_text(encoding="utf-8"), "importante")

    def test_vacia_una_demostracion_anterior(self):
        d = self.tmp / "d"
        demo.materializar(d, hoy=HOY)
        sobrante = d / "bovedas" / "sobrante.md"
        sobrante.write_text("x", encoding="utf-8")
        demo.materializar(d, hoy=HOY)
        self.assertFalse(sobrante.exists())
        self.assertTrue((d / demo.MARCA).is_file())

    def test_acepta_una_carpeta_vacia_o_inexistente(self):
        vacia = self.tmp / "vacia"
        vacia.mkdir()
        demo.materializar(vacia, hoy=HOY)
        demo.materializar(self.tmp / "nueva" / "anidada", hoy=HOY)
        self.assertTrue((vacia / demo.MARCA).is_file())
        self.assertTrue((self.tmp / "nueva" / "anidada" / demo.MARCA).is_file())

    def test_rechaza_destinos_que_tocan_demo(self):
        for destino in (ORIGEN, ORIGEN / "dentro", RAIZ):
            with self.subTest(str(destino)):
                with self.assertRaises(ValueError):
                    demo.materializar(destino, hoy=HOY)
        self.assertFalse((ORIGEN / "dentro").exists())
        self.assertFalse((ORIGEN / demo.MARCA).exists())

    def test_origen_inexistente(self):
        with self.assertRaises(ValueError):
            demo.materializar(self.tmp / "x", hoy=HOY, origen=self.tmp / "no-existe")

    def test_una_ejecucion_interrumpida_se_puede_repetir(self):
        d = self.tmp / "d"
        d.mkdir()
        (d / demo.MARCA).write_text("marca", encoding="utf-8")
        (d / "a medias.md").write_text("x", encoding="utf-8")
        demo.materializar(d, hoy=HOY)
        self.assertFalse((d / "a medias.md").exists())


class LimpiezaTest(unittest.TestCase):
    """Los datos de ejemplo no deben llevar nombres antiguos, correos reales ni rutas personales."""

    def test_sin_nombres_antiguos_ni_datos_personales(self):
        for p in ficheros(ORIGEN):
            texto = p.read_bytes().decode("utf-8")
            ruta = p.relative_to(ORIGEN).as_posix()
            with self.subTest(ruta):
                self.assertFalse(texto.startswith("\ufeff"))
                for antiguo in NOMBRES_ANTIGUOS:
                    self.assertNotIn(antiguo, texto)
                self.assertIsNone(RE_RUTA_PERSONAL.search(texto))
                for correo in RE_CORREO.findall(texto):
                    self.assertTrue(correo.endswith("@mother-hq.invalid"), correo)

    def test_el_manifiesto_no_se_copia_ni_se_cuela_en_las_bovedas(self):
        self.assertEqual(sorted(p.name for p in ORIGEN.glob("manifiesto*")), ["manifiesto.json"])


if __name__ == "__main__":
    unittest.main()
