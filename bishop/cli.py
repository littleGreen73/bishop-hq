"""Línea de órdenes de BISHOP: `python -m bishop` y sus opciones."""
import argparse
import json
import shutil
import sys
import tempfile

from . import __version__, config, demo, telegram
from .estado import diagnostico, estado, resumen
from .ia import preguntar_claude
from .servidor import servir


def analizar(argv=None):
    p = argparse.ArgumentParser(prog="bishop", description="BISHOP: centro de mando personal, en local.")
    modo = p.add_argument_group("qué hacer (sin nada: arranca el panel)")
    modo.add_argument("--estatico", action="store_true", help="escribe estado.js para abrir el panel sin servidor")
    modo.add_argument("--resumen", action="store_true", help="imprime el resumen corto del día")
    modo.add_argument("--diagnostico", action="store_true", help="comprueba rutas, bóvedas, motores y fuentes")
    modo.add_argument("--probar", action="store_true", help="con --diagnostico, hace una pregunta real a Claude")
    modo.add_argument("--chats", action="store_true", help="recoge las sesiones de Claude Code terminadas y las destila en las bóvedas")
    modo.add_argument("--migrar", metavar="MAPA", help="informe de lo que pasaría de legacy a las bóvedas según el mapa JSON")
    modo.add_argument("--aplicar", action="store_true", help="con --migrar, copia de verdad (gana el más reciente, con respaldo)")
    modo.add_argument("--json", action="store_true", help="imprime el estado completo en JSON")
    modo.add_argument("--demo", action="store_true", help="usa datos de ejemplo en una carpeta temporal (sin --raiz ni --datos)")
    srv = p.add_argument_group("servidor")
    srv.add_argument("--puerto", type=int, help="puerto del servidor (por defecto 8770)")
    srv.add_argument("--no-abrir", action="store_true", help="no abre el navegador")
    srv.add_argument("--reiniciar", action="store_true", help="cierra el servidor anterior y arranca de nuevo")
    srv.add_argument("--siempre", action="store_true", help="no se apaga por inactividad")
    rutas = p.add_argument_group("rutas")
    rutas.add_argument("--raiz", help="carpeta que contiene las bóvedas")
    rutas.add_argument("--datos", help="carpeta de datos propios (registro de decisiones)")
    p.add_argument("--version", action="version", version="BISHOP " + __version__)
    return p.parse_args(argv)


def _diagnostico(ctx, probar):
    d = diagnostico(ctx)
    print("Versión:", d["version"], "· Python", d["python"])
    print("Raíz de las bóvedas:", d["raiz"])
    print("Datos propios:", d["datos"])
    print("Bóvedas:", ", ".join(d["bovedas"]) or "ninguna", "· sin encontrar:", ", ".join(d["bovedas_sin_encontrar"]) or "ninguna")
    print("Lector de _dashboard/dashboard.py:", "sí" if d["dashboard_py"] else "no")
    print("Claude:", " ".join(d["claude"]) if d["claude"] else "NO ENCONTRADO", "· activo" if d["claude_activo"] else "· desactivado")
    if probar and d["claude_activo"] and d["claude"]:
        try:
            print("  respuesta:", preguntar_claude(ctx, "Responde solo: OK")[:80])
        except Exception as e:
            print("  error:", e)
    for clave, nombre in (("codex", "ChatGPT (codex)"), ("antigravity", "Antigravity (agy)")):
        print("%s:" % nombre, " ".join(d[clave]) if d[clave] else "NO ENCONTRADO", "· activo" if d[clave + "_activo"] else "· desactivado")
    print("Ollama:", "apagado" if d["ollama"] is None else ", ".join(d["ollama"]) or "sin modelos instalados")
    print("Gmail:", d["gmail"] if d["gmail"] != "ok" else "conectado")
    print("Calendario:", d["calendario"] if d["calendario"] != "ok" else "conectado")
    print("Telegram:", telegram.describir(ctx))
    if d["error_conf"]:
        print("Configuración:", d["error_conf"])
    return 0


def _chats(ctx):
    """Pasada del recolector (para una tarea programada: launchd en macOS, Programador de tareas en Windows)."""
    from . import chats
    try:
        proyectos = [{"repo": p.get("repo"), "b": p.get("b")} for p in estado(ctx)["proyectos"]]
        r = chats.recoger(ctx, 20, proyectos)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    for x in r["recogidas"]:
        print("%s · %s → %s%s" % (x["fecha"], x["titulo"], x["nota"], "" if x["destilado"] else " (sin destilar)"))
    print("Recogidas: %d. Quedan: %d." % (len(r["recogidas"]), r["quedan"]))
    return 0


def _migrar(ctx, mapa, aplicar):
    from . import migracion
    try:
        r = migracion.migrar(ctx, mapa, aplicar)
    except ValueError as e:
        print("No puedo migrar:", e, file=sys.stderr)
        return 2
    c = r["cuenta"]
    print("Nuevos: %d · iguales: %d · colisiones: %d · errores: %d" % (c["nuevo"], c["igual"], c["choca"], c["error"]))
    print(("Copiados: %d." % r["copiados"]) if aplicar else "No se ha copiado nada. Revisa el informe y repite con --aplicar.")
    print("Informe:", r["informe"])
    return 1 if c["error"] else 0


def ejecutar(ctx, a):
    if a.estatico:
        e = estado(ctx)
        (ctx.aqui / "estado.js").write_text("window.BISHOP_ESTADO = " + json.dumps(e, ensure_ascii=False) + ";\n", encoding="utf-8")
        print("estado.js escrito: %d tareas, %d proyectos, %d por decidir" % (len(e["tareas"]), len(e["proyectos"]), len(e["decidir"])))
        return 0
    if a.resumen:
        print(resumen(estado(ctx)))
        return 0
    if a.diagnostico:
        return _diagnostico(ctx, a.probar)
    if a.chats:
        return _chats(ctx)
    if a.migrar:
        return _migrar(ctx, a.migrar, a.aplicar)
    if a.json:
        print(json.dumps(estado(ctx), ensure_ascii=False, indent=1))
        return 0
    return servir(ctx, abrir=not a.no_abrir, reiniciar=a.reiniciar, siempre=a.siempre, puerto=a.puerto,
                  servicio=lambda: telegram.arrancar(ctx))


def main(argv=None):
    a = analizar(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if a.demo:
        if a.raiz or a.datos:
            print("No puedo arrancar: --demo trae sus propios datos y no se combina con --raiz ni --datos.", file=sys.stderr)
            return 2
        tmp = tempfile.mkdtemp(prefix="bishop-demo-")
        try:
            return ejecutar(demo.contexto(tmp), a)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    try:
        ctx = config.contexto_desde_entorno(raiz=a.raiz, datos=a.datos)
    except ValueError as e:
        print("No puedo arrancar:", e, file=sys.stderr)
        return 2
    config.migrar_registro(ctx)
    return ejecutar(ctx, a)
