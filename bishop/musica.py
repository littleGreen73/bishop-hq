"""Control de la app Música (solo macOS)."""
import subprocess
import sys


class NoDisponible(Exception):
    pass


ORDENES = ("play", "pause", "next", "prev")
SCRIPT = """on run argv
    set orden to item 1 of argv
    set lista to item 2 of argv
    tell application "Music"
        if orden is "play" then
            if lista is "" or player state is paused then
                play
            else
                play playlist lista
            end if
        else if orden is "pause" then
            pause
        else if orden is "next" then
            next track
        else if orden is "prev" then
            previous track
        end if
        try
            return (name of current track) & " · " & (artist of current track)
        on error
            return ""
        end try
    end tell
end run"""


def controlar(orden, lista="", demo=False):
    if orden not in ORDENES:
        raise ValueError("orden de música no válida: usa play, pause, next o prev")
    if demo:
        raise NoDisponible("La música no se controla desde el modo demo.")
    if sys.platform != "darwin":
        raise NoDisponible("La música solo funciona en el Mac, con la app Música.")
    # La orden está validada y la lista viaja como argumento, nunca dentro del script.
    r = subprocess.run(["osascript", "-e", SCRIPT, orden, str(lista or "")], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=15)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or "osascript falló").strip()[:300])
    return r.stdout.strip()
