"""Bot de Telegram opcional (SPEC-004): contesta /status, /ahora y /foco preguntando a Telegram («long polling»).

No abre ningún puerto. Solo atiende a los chats de telegram.chat_ids. El token no se escribe nunca en la consola ni en los
errores, tampoco el contenido de los mensajes, y si algo falla el panel sigue funcionando sin el bot.
"""
import http.client
import json
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

from . import capsula, datos, diario, enrutador, panel, personas, recursos, trimestral, vencimientos
from .config import ENV_TELEGRAM

API = "https://api.telegram.org"
FICHERO_TOKEN = ".telegram_token"
MAX_MENSAJE = 4096              # unidades UTF-16 que admite un mensaje de Telegram
ESPERA_SONDEO = 30              # segundos que Telegram retiene una consulta sin novedades
MARGEN_RED = 10                 # segundos que aguanta la conexión por encima de esa espera
PAUSA = 1.0                     # mínimo entre dos consultas que vuelven vacías de inmediato
ESPERAS = (2, 5, 10, 30, 60)    # esperas crecientes cuando falla la conexión
MAX_ESPERA = 120                # tope al «retry_after» que pide Telegram
MAX_RESPUESTA = 4 * 1024 * 1024
AVISO_EXTRANOS = 300            # segundos entre dos avisos de consola del mismo chat desconocido
MAX_EXTRANOS = 200
FOCO_DEFECTO = 25
PARAR_FOCO = ("parar", "para", "stop", "detener", "terminar")
RE_TOKEN = re.compile(r"^[0-9]+:[A-Za-z0-9_-]+$")
RE_ID = re.compile(r"^-?[0-9]{1,18}$")
RE_INTENTO = re.compile(r"^[+-]?[0-9]")
RE_MINUTOS = re.compile(r"^\+?[0-9]{1,6}$")
RE_ESTADO = re.compile(r"^\s*bishop[\s,:;.!¡¿?]*dime\s+(?:el\s+)?status\W*$", re.I)

AYUDA = ("Soy BISHOP. Puedes pedirme:\n"
         "/status · cómo va tu día\n"
         "/ahora · qué hacer ahora\n"
         "/foco [minutos] [texto] · empezar una sesión de foco (25 min por defecto)\n"
         "/foco parar · parar la sesión en marcha\n"
         "/uso · cómo van Claude, ChatGPT, Antigravity y Ollama\n"
         "/cierre · cierre del día: cinco preguntas y tu ánimo\n"
         "/personas · cumpleaños y con quién hace tiempo que no hablas\n"
         "/contacto Nombre [nota] · apuntar que hoy has hablado con alguien\n"
         "/vence [nombre dd/mm] · lo que vence pronto, o apuntar un vencimiento (p. ej. /vence ITV 15/03)\n"
         "Si me mandas un enlace, lo guardo para verlo luego.\n"
         "También entiendo «BISHOP, dime status».")
DURACION_MAL = ("La duración tiene que ser un número entero de minutos, de 1 a %d. Por ejemplo: /foco 25 revisar propuesta."
                % datos.FOCO_MAX)


class ErrorTelegram(Exception):
    """Un fallo al hablar con Telegram. codigo es el HTTP (None si ni siquiera hubo respuesta); fatal = no merece reintentar."""

    def __init__(self, texto, codigo=None, espera=0, fatal=False):
        Exception.__init__(self, texto)
        self.codigo, self.espera, self.fatal = codigo, espera, fatal


def _entero(v):
    return isinstance(v, int) and not isinstance(v, bool)


def leer_token(ctx, entorno=None):
    """El token del bot: la variable de entorno y, si no, el archivo .telegram_token junto al programa (como la clave de Gmail)."""
    entorno = os.environ if entorno is None else entorno
    token = (entorno.get(ENV_TELEGRAM) or "").strip()
    if not token:
        try:
            lineas = (ctx.aqui / FICHERO_TOKEN).read_text(encoding="utf-8-sig").splitlines()
        except (OSError, ValueError):
            lineas = []
        token = next((l.strip() for l in lineas if l.strip()), "")
    return token


def _limpiar(texto, token):
    """Quita el token (entero y también su parte secreta) de lo que vaya a la consola."""
    texto = str(texto)
    for t in (token, token.partition(":")[2]):
        if t:
            texto = texto.replace(t, "***")
    return texto


def _unidades(texto):
    return len(texto) + sum(1 for c in texto if ord(c) > 0xFFFF)


def recortar(texto, tope=MAX_MENSAJE):
    """Ajusta el texto al límite de Telegram (cuenta unidades UTF-16): si no cabe, lo corta y lo acaba con «…»."""
    texto = str(texto)
    if _unidades(texto) <= tope:
        return texto
    cuenta = fin = 0
    for c in texto:
        u = 2 if ord(c) > 0xFFFF else 1
        if cuenta + u > tope - 1:
            break
        cuenta, fin = cuenta + u, fin + 1
    return texto[:fin].rstrip() + "…"


def _orden(texto):
    """(comando, argumentos) de un mensaje de los que entiende el bot, o None para todo lo demás."""
    t = texto.strip()
    if RE_ESTADO.match(t):
        return "status", ""
    if not t.startswith("/"):
        return None
    partes = t[1:].split(None, 1)
    nombre = partes[0].split("@", 1)[0].lower() if partes else ""
    if nombre not in ("status", "ahora", "foco", "uso", "cierre", "vence", "personas", "contacto"):
        return None
    return nombre, partes[1].strip() if len(partes) > 1 else ""


def _queda(segundos):
    if segundos < 60:
        return "queda menos de un minuto"
    return "quedan %d min" % ((segundos + 59) // 60)


def _fecha_corta(d):
    return "%s %d %s" % (panel.LUN_DOM[d.weekday()], d.day, panel.MESES[d.month - 1])


def _proximo_evento(eventos, ahora):
    """(día, hora) del próximo evento de verdad, o None. Las tareas con fecha no son eventos y, hoy, el de todo el día ya empezó."""
    hoy, ahora_hm = ahora.date(), ahora.strftime("%H:%M")
    mejor = None
    for clave, lista in (eventos if isinstance(eventos, dict) else {}).items():
        try:
            dia = date.fromisoformat(clave)
        except (TypeError, ValueError):
            continue
        if dia < hoy or not isinstance(lista, list):
            continue
        for e in lista:
            hora = e[1] if isinstance(e, (list, tuple)) and len(e) > 1 else None
            if hora == "todo el día" and dia > hoy:
                candidato = (dia, "")
            elif isinstance(hora, str) and datos.RE_HORA.match(hora) and (dia > hoy or hora >= ahora_hm):
                candidato = (dia, hora)
            else:
                continue
            if mejor is None or candidato < mejor:
                mejor = candidato
    return mejor


def _cuando(evento, hoy):
    dia, hora = evento
    if dia == hoy:
        cuando = "hoy"
    elif dia == hoy + timedelta(days=1):
        cuando = "mañana"
    else:
        cuando = "el " + _fecha_corta(dia)
    return "%s a las %s" % (cuando, hora) if hora else "%s, todo el día" % cuando


class Bot:
    """Un hilo que pregunta a Telegram por mensajes nuevos y contesta a los chats autorizados."""

    def __init__(self, ctx, token, api=API, pausa=PAUSA, esperas=ESPERAS, salida=print, mono=time.monotonic):
        self._ctx, self._token, self._api = ctx, token, api.rstrip("/")
        self._pausa, self._esperas, self._salida, self._mono = pausa, tuple(esperas), salida, mono
        self._fin = threading.Event()
        self._hilo = None
        self._offset = None             # el primer mensaje que aún no se ha visto
        self._saltado = False           # ya se descartó lo escrito mientras la aplicación estaba apagada
        self._extranos = {}             # chat desconocido -> cuándo se avisó por última vez
        self._fallo = None              # el último motivo de fallo que se dijo por consola
        self._enviadas = set()          # sesiones de foco ya anunciadas por este bot
        self._cierres = {}              # chat -> {resp, desde}: cierre del día en curso

    # ------------------------------------------------------------ vida del hilo

    def iniciar(self):
        self._hilo = threading.Thread(target=self._correr, name="telegram", daemon=True)
        self._hilo.start()
        return self

    def parar(self, espera=1.0):
        """Pide al bot que acabe y espera un poco; si está en medio de una consulta larga, acaba solo cuando vuelva."""
        self._fin.set()
        h = self._hilo
        if h is not None and h is not threading.current_thread():
            h.join(espera)
        return h is None or not h.is_alive()

    def _decir(self, texto):
        if self._fin.is_set():
            return
        try:
            self._salida(_limpiar(texto, self._token))
        except Exception:
            pass

    def _fallar(self, err):
        motivo = str(err)
        if motivo != self._fallo:        # solo el primer fallo de una racha: sin conexión no se llena la consola
            self._fallo = motivo
            self._decir("Telegram: %s. Lo reintento solo." % motivo)

    def _recuperado(self):
        if self._fallo is not None:
            self._fallo = None
            self._decir("Telegram: conexión recuperada.")

    def _correr(self):
        fallos = 0
        while not self._fin.is_set():
            try:
                if not self._saltado:
                    self._saltar_pendientes()
                self._avisar_sesiones()
                self._avisar_capsula()
                self._avisar_trimestral()
                self._avisar_vencimientos()
                self._avisar_personas()
                self._avisar_lunes()
                self._preguntar_cierre()
                self._avisar_agotados()
                self._sondear()
                fallos = 0
            except Exception as e:
                err = e if isinstance(e, ErrorTelegram) else ErrorTelegram("error interno (%s)" % type(e).__name__)
                if err.fatal:
                    self._decir("Telegram: %s. El bot se queda parado; revisa el token y reinicia." % err)
                    return
                self._fallar(err)
                espera = max(err.espera, self._esperas[min(fallos, len(self._esperas) - 1)])
                fallos += 1
                self._fin.wait(espera)

    # ------------------------------------------------------------ API de Telegram

    def _llamar(self, metodo, cuerpo, espera):
        url = "%s/bot%s/%s" % (self._api, self._token, metodo)
        peticion = urllib.request.Request(url, data=json.dumps(cuerpo).encode("utf-8"), method="POST",
                                          headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(peticion, timeout=espera) as r:
                codigo, crudo = r.status, r.read(MAX_RESPUESTA + 1)
        except urllib.error.HTTPError as e:
            codigo = e.code
            try:
                crudo = e.read(MAX_RESPUESTA + 1)
            except (OSError, http.client.HTTPException):
                crudo = b""
            finally:
                e.close()
        except (OSError, http.client.HTTPException, ValueError) as e:
            if isinstance(getattr(e, "reason", e), ssl.SSLError):
                raise ErrorTelegram("no puedo verificar el certificado de Telegram (en Mac, ¿falta ejecutar «Install "
                                    "Certificates.command» de la carpeta de Python?)") from None
            raise ErrorTelegram("sin conexión") from None
        if len(crudo) > MAX_RESPUESTA:
            raise ErrorTelegram("respuesta demasiado grande", codigo)
        try:
            r = json.loads(crudo.decode("utf-8"))
        except ValueError:
            r = None
        r = r if isinstance(r, dict) else {}
        if codigo == 200 and r.get("ok") is True:
            return r.get("result")
        raise self._error(codigo, r)

    def _error(self, codigo, r):
        detalle = r.get("description") if isinstance(r.get("description"), str) else ""
        parametros = r.get("parameters") if isinstance(r.get("parameters"), dict) else {}
        espera = parametros.get("retry_after")
        espera = min(MAX_ESPERA, max(0, espera)) if isinstance(espera, (int, float)) and not isinstance(espera, bool) else 0
        texto = "responde con el error %s" % codigo
        if detalle:
            texto += " (%s)" % detalle[:120]
        if codigo == 409:
            texto += "; puede que haya otra copia de BISHOP usando este mismo bot"
        return ErrorTelegram(_limpiar(texto, self._token), codigo, espera, fatal=codigo in (401, 404))

    @staticmethod
    def _lista(resultado):
        if not isinstance(resultado, list):
            raise ErrorTelegram("respuesta inesperada")
        return resultado

    def _enviar(self, chat, texto):
        self._llamar("sendMessage", {"chat_id": chat, "text": recortar(texto)}, MARGEN_RED)

    def _saltar_pendientes(self):
        """Lo escrito con la aplicación apagada no se ejecuta al arrancar (FR-021): se descarta y se sigue desde lo nuevo."""
        r = self._lista(self._llamar("getUpdates", {"offset": -1, "limit": 1, "timeout": 0, "allowed_updates": ["message"]}, MARGEN_RED))
        self._recuperado()
        ids =  [u["update_id"] for u in r if isinstance(u, dict) and _entero(u.get("update_id"))]
        if ids:
            self._offset = max(ids) + 1
        self._saltado = True

    def _activa(self):
        return datos.cargar(self._ctx)["foco"]["activo"]

    def _espera_sondeo(self):
        """Con una sesión de foco de Telegram en marcha, la consulta no espera más allá de su final: así se avisa a tiempo."""
        try:
            a = self._activa()
        except Exception:
            a = None
        if a and a.get("origen") == "telegram":
            return max(1, min(ESPERA_SONDEO, datos.restante(a, self._ctx.ahora()) + 1))
        return ESPERA_SONDEO

    def _sondear(self):
        espera = self._espera_sondeo()
        cuerpo = {"timeout": espera, "allowed_updates": ["message"]}
        if self._offset is not None:
            cuerpo["offset"] = self._offset
        t0 = self._mono()
        novedades = self._lista(self._llamar("getUpdates", cuerpo, espera + MARGEN_RED))
        self._recuperado()
        for u in novedades:
            if isinstance(u, dict) and _entero(u.get("update_id")):
                self._offset = max(self._offset or 0, u["update_id"] + 1)   # antes de atenderlo: una orden no se repite
            self.procesar(u)
            if self._fin.is_set():
                return
        if not novedades:
            falta = self._pausa - (self._mono() - t0)
            if falta > 0:
                self._fin.wait(falta)

    # ------------------------------------------------------------ mensajes

    def autorizados(self):
        """Los chats con los que se habla, según telegram.chat_ids (se lee en cada mensaje: la configuración puede cambiar)."""
        return chats_autorizados(self._ctx)

    def _extrano(self, chat):
        """Un chat que no está autorizado no recibe respuesta; solo se dice por consola su número (nunca lo que escribió)."""
        ahora = self._mono()
        antes = self._extranos.get(chat)
        if antes is not None and ahora - antes < AVISO_EXTRANOS:
            return
        if len(self._extranos) >= MAX_EXTRANOS:
            self._extranos.clear()
        self._extranos[chat] = ahora
        self._decir("Telegram: ha escrito el chat %d, que no está autorizado, y no le contesto. Para autorizarlo, añade %d a "
                    "telegram.chat_ids en bishop.local.json (se aplica al recargar el panel)." % (chat, chat))

    def procesar(self, u):
        """Atiende una novedad de Telegram: ignora lo que no sea un mensaje de un chat autorizado y contesta a lo demás."""
        m = u.get("message") if isinstance(u, dict) else None
        chat = m.get("chat") if isinstance(m, dict) else None
        cid = chat.get("id") if isinstance(chat, dict) else None
        if not _entero(cid):
            return
        de = m.get("from")
        if isinstance(de, dict) and de.get("is_bot") is True:
            return
        if cid not in self.autorizados():
            self._extrano(cid)
            return
        texto = m.get("text") if isinstance(m.get("text"), str) else ""
        try:
            respuesta = self.atender(cid, texto)
        except Exception as e:
            self._decir("Telegram: no he podido atender un mensaje (%s)." % type(e).__name__)
            respuesta = "Ahora mismo no puedo leer tus datos. Inténtalo de nuevo en un momento."
        try:
            self._enviar(cid, respuesta)
        except ErrorTelegram as e:          # la orden ya está recibida y no se repite: se dice y se sigue con las demás
            if e.fatal:
                raise
            self._decir("Telegram: no he podido contestar a un mensaje: %s." % e)

    def atender(self, chat, texto):
        """La respuesta (texto plano) a un mensaje de un chat autorizado; no toca la red."""
        if chat in self._cierres and not texto.strip().startswith("/"):
            return self._responder_cierre(chat, texto)
        orden = _orden(texto)
        if orden is None:
            enlace = recursos.url_de(texto)
            if enlace:
                return self._guardar_enlace(*enlace)
            return AYUDA
        nombre, argumentos = orden
        if nombre == "status":
            return self._status()
        if nombre == "ahora":
            return self._ahora()
        if nombre == "uso":
            return enrutador.texto_uso(self._ctx)
        if nombre == "cierre":
            return self._empezar_cierre(chat)
        if nombre == "vence":
            return self._vence(argumentos)
        if nombre == "personas":
            return personas.resumen(self._ctx) or "Nada que recordar hoy: ni cumpleaños ni contactos pendientes."
        if nombre == "contacto":
            try:
                return personas.contacto_por_texto(self._ctx, argumentos)
            except ValueError as e:
                return str(e)
        return self._foco(chat, argumentos)

    def _status(self):
        """Solo cifras y la hora del próximo evento: ni títulos ni nada del correo (SPEC-004, privacidad)."""
        m = panel.modelo(self._ctx)
        hoy = date.fromisoformat(m["hoy"])
        pendientes = [t for t in m["tareas"] if not t["hecha"] and not t.get("ro")]
        p, c = m["puntuacion"], m["correo"]
        correos = c["no_leidos"] if c.get("ok") is True and _entero(c.get("no_leidos")) else "Gmail no está conectado"
        proximo = _proximo_evento(m["eventos"], self._ctx.ahora())
        return "\n".join((
            "Hoy · %s" % _fecha_corta(hoy),
            "Puntuación del día: %d/100 (tareas %d · foco %d · hábitos %d · entreno %d)" % (p["total"], p["tareas"], p["foco"], p["hab"], p["ent"]),
            "Tareas · vencidas: %d · de hoy: %d · hechas hoy: %d" % (sum(1 for t in pendientes if t["col"] == "v"),
                                                                       sum(1 for t in pendientes if t["col"] == "h"), len(m["hechas_hoy"])),
            "Próximo evento: %s" % (_cuando(proximo, hoy) if proximo else "ninguno"),
            "Decisiones pendientes: %d" % len(m["decidir"]),
            "Correos por responder: %s" % correos,
            "Proyectos estancados: %d" % sum(1 for x in m["proyectos"] if panel.estancado(x))))

    def _ahora(self):
        a = panel.modelo(self._ctx)["ahora"]
        if a["tarea"] is None:
            return a["motivo"]
        texto = "Ahora: %s\n%s" % (" ".join(str(a["tarea"]["x"]).split()), a["motivo"])
        if a["pendientes"] > 1:
            texto += "\nDespués te quedan %d más (entre vencidas y de hoy)." % (a["pendientes"] - 1)
        return texto

    def _en_marcha(self, a):
        return "Ya hay una sesión de foco en marcha (%s). Para pararla: /foco parar" % _queda(datos.restante(a, self._ctx.ahora()))

    def _foco(self, chat, argumentos):
        if argumentos.lower() in PARAR_FOCO:
            return self._foco_parar()
        minutos, texto, partes = FOCO_DEFECTO, argumentos, argumentos.split(None, 1)
        if partes and RE_INTENTO.match(partes[0]):
            if not RE_MINUTOS.match(partes[0]) or not 1 <= int(partes[0]) <= datos.FOCO_MAX:
                return DURACION_MAL
            minutos, texto = int(partes[0]), partes[1] if len(partes) > 1 else ""
        a = self._activa()
        if a is not None:
            return self._en_marcha(a)
        try:
            s = datos.foco_iniciar(self._ctx, texto=texto or None, minutos=minutos, origen="telegram", chat=chat)
        except ValueError:                  # otra sesión se coló entre medias, por ejemplo desde el panel
            a = self._activa()
            return self._en_marcha(a) if a is not None else "No he podido empezar la sesión de foco. Inténtalo de nuevo."
        fin = ("a las %s" if s["fin"][:10] == s["ini"][:10] else "mañana a las %s") % s["fin"][11:16]
        return "Sesión de foco en marcha: %d min%s. Termina %s. Te aviso aquí cuando acabe." % (
            s["min"], " · «%s»" % s["t"] if texto else "", fin)

    def _foco_parar(self):
        a = self._activa()
        if a is None:
            return "No hay ninguna sesión de foco en marcha."
        llevaba = (self._ctx.ahora() - datetime.strptime(a["ini"], datos.FMT_MOMENTO)).total_seconds()
        s = datos.foco_cerrar(self._ctx, True)
        if s is None:
            if llevaba < 30:
                return "La sesión llevaba menos de medio minuto: la dejo sin apuntar."
            return "La sesión acaba de terminar sola; ya consta en tu historial."
        datos.foco_avisado(self._ctx, [datos.clave_sesion(s)])
        if s["min"] == a["min"]:
            return "Sesión parada. Apunto %d min." % s["min"]
        return "Sesión parada. Apunto %d min de los %d previstos." % (s["min"], a["min"])

    def _avisar_sesiones(self):
        """Anuncia, en el chat que la empezó, cada sesión de foco de Telegram que ha terminado. Las del panel no se anuncian."""
        autorizados = self.autorizados()
        for s in datos.foco_por_avisar(self._ctx):
            clave = datos.clave_sesion(s)
            if s.get("origen") != "telegram" or s.get("chat") not in autorizados or clave in self._enviadas:
                continue
            try:
                self._enviar(s["chat"], "Sesión de foco terminada: «%s», %d min. Ya cuenta en tu historial y en la puntuación."
                             % (s["t"], s["min"]))
            except ErrorTelegram as e:
                if e.fatal or e.codigo not in (400, 403):
                    raise
                self._decir("Telegram: no he podido avisar de que terminó una sesión de foco (el chat no admite mensajes).")
            self._enviadas.add(clave)
            datos.foco_avisado(self._ctx, [clave])


    def _avisar_agotados(self):
        """Un aviso por cada proveedor de IA que se agota: hasta cuándo y que mientras responde el siguiente de la cadena."""
        pendientes = enrutador.agotados_por_avisar(self._ctx)
        autorizados = self.autorizados()
        if not pendientes or not autorizados:
            return
        for a in pendientes:
            texto = "%s se ha agotado; vuelve a las %s. Mientras, respondo con el siguiente de la cadena." % (a["nombre"], a["hasta"])
            for chat in sorted(autorizados):
                try:
                    self._enviar(chat, texto)
                except ErrorTelegram as e:
                    if e.fatal or e.codigo not in (400, 403):
                        raise
                    self._decir("Telegram: no he podido avisar de que %s se agotó (el chat no admite mensajes)." % a["nombre"])
            enrutador.agotado_avisado(self._ctx, a["proveedor"])

    # ------------------------------------------------------------ cierre del día (diario y ánimo)

    def _empezar_cierre(self, chat):
        if not diario.activo(self._ctx):
            return "El cierre del día está apagado (diario.activo)."
        self._cierres[chat] = {"resp": [], "desde": self._mono()}
        return "Cierre del día. Contesta en una línea; «-» para saltar una pregunta.\n" + diario.preguntas(self._ctx)[0]

    def _responder_cierre(self, chat, texto):
        c = self._cierres[chat]
        c["desde"] = self._mono()
        qs = diario.preguntas(self._ctx)
        t = " ".join(texto.split())
        if len(c["resp"]) < len(qs):
            c["resp"].append("" if t in ("-", "—") else t[:diario.MAX_RESPUESTA])
            if len(c["resp"]) < len(qs):
                return qs[len(c["resp"])]
            return "Último: ¿qué tal tu ánimo hoy, del 1 al 5?"
        if t not in ("1", "2", "3", "4", "5"):
            return "Dime un número del 1 al 5."
        del self._cierres[chat]
        try:
            r = diario.guardar(self._ctx, c["resp"], int(t))
        except ValueError as e:
            return "No he podido guardar el diario: %s" % e
        return "Guardado en %s con ánimo %s. Buenas noches." % (r["nota"], t)

    def _preguntar_cierre(self):
        """A la hora de diario.hora pregunta una vez a los chats autorizados; si en 30 min no contestan, se cierra sin insistir."""
        ahora = self._mono()
        for chat in [k for k, v in self._cierres.items() if ahora - v["desde"] > diario.ESPERA_MAX]:
            del self._cierres[chat]
        if not diario.toca_preguntar(self._ctx):
            return
        autorizados = self.autorizados()
        if not autorizados:
            return
        diario.preguntado(self._ctx)
        for chat in sorted(autorizados):
            try:
                self._enviar(chat, self._empezar_cierre(chat))
            except ErrorTelegram as e:
                self._cierres.pop(chat, None)
                if e.fatal or e.codigo not in (400, 403):
                    raise
                self._decir("Telegram: no he podido empezar el cierre del día (el chat no admite mensajes).")

    def _guardar_enlace(self, url, nota):
        try:
            r = recursos.capturar(self._ctx, url, nota)
        except (ValueError, OSError) as e:
            return "No he podido guardar el enlace: %s" % e
        if not r["nuevo"]:
            return "Ese enlace ya lo tenías guardado (%s)." % r["titulo"]
        return "Guardado para ver luego: %s. Lo tienes en Conocimiento, en «Por ver»." % r["titulo"]

    def _vence(self, argumentos):
        if not argumentos:
            return vencimientos.texto_proximos(self._ctx)
        try:
            c = vencimientos.de_texto(argumentos, self._ctx.hoy())
            x = vencimientos.nuevo(self._ctx, c["nombre"], c["fecha"], c["categoria"], c["repeticion"])
        except ValueError as e:
            return str(e)
        return "Apuntado: %s, %s%s. Te aviso %d días antes." % (
            x["nombre"], vencimientos.cuando(x, self._ctx.hoy()), "" if x["repeticion"] == "ninguna" else " (se repite: %s)" % x["repeticion"],
            x["aviso"])

    def _avisar_vencimientos(self):
        """Una vez por vencimiento y fecha, cuando entra en sus días de aviso (de 9:00 en adelante)."""
        if self._ctx.ahora().hour < 9:
            return
        xs = vencimientos.por_avisar(self._ctx)
        autorizados = self.autorizados()
        if not xs or not autorizados:
            return
        hoy = self._ctx.hoy()
        texto = "Vencimientos:\n%s\nLos tienes en el panel, en Áreas." % "\n".join("· %s: %s" % (x["nombre"], vencimientos.cuando(x, hoy)) for x in xs)
        for chat in sorted(autorizados):
            try:
                self._enviar(chat, texto)
            except ErrorTelegram as e:
                if e.fatal or e.codigo not in (400, 403):
                    raise
                self._decir("Telegram: no he podido avisar de los vencimientos (el chat no admite mensajes).")
        vencimientos.avisados(self._ctx, {x["id"] for x in xs})

    def texto_lunes(self):
        """Proyectos estancados y lo que vence en los próximos 30 días ("" si no hay nada)."""
        m = panel.modelo(self._ctx)
        hoy = self._ctx.hoy()
        partes = []
        quietos = [p for p in m["proyectos"] if panel.estancado(p)]
        if quietos:
            partes.append("Proyectos estancados:\n%s" % "\n".join("· %s (%d días sin cambios)" % (p["n"], p["dias"])
                                                                for p in sorted(quietos, key=lambda p: -p["dias"])[:10]))
        vence = [x for x in m["vencimientos"]["lista"] if x["falta"] <= 30]
        if vence:
            partes.append("Vence en los próximos 30 días:\n%s" % "\n".join("· %s: %s" % (x["nombre"], vencimientos.cuando(x, hoy))
                                                                         for x in vence[:10]))
        return ("Repaso del lunes\n\n" + "\n\n".join(partes)) if partes else ""

    def _avisar_lunes(self):
        """Los lunes, de 9:00 en adelante y una sola vez: estancados y vencimientos (sustituye al flujo de n8n de los lunes)."""
        ahora = self._ctx.ahora()
        if ahora.weekday() != 0 or ahora.hour < 9:
            return
        hoy = ahora.date().isoformat()
        if datos.cargar(self._ctx).get("lunes_avisado") == hoy:
            return
        texto, autorizados = self.texto_lunes(), self.autorizados()
        if texto and autorizados:
            for chat in sorted(autorizados):
                try:
                    self._enviar(chat, texto)
                except ErrorTelegram as e:
                    if e.fatal or e.codigo not in (400, 403):
                        raise
                    self._decir("Telegram: no he podido mandar el repaso del lunes (el chat no admite mensajes).")

        def marcar(d):
            d["lunes_avisado"] = hoy
        datos.actualizar(self._ctx, marcar)

    def _avisar_personas(self):
        """Una vez al día, de 9:00 en adelante: cumpleaños de hoy y con quién toca hablar."""
        if self._ctx.ahora().hour < 9:
            return
        texto = personas.por_avisar(self._ctx)
        autorizados = self.autorizados()
        if not texto or not autorizados:
            return
        for chat in sorted(autorizados):
            try:
                self._enviar(chat, texto)
            except ErrorTelegram as e:
                if e.fatal or e.codigo not in (400, 403):
                    raise
                self._decir("Telegram: no he podido avisar de las personas (el chat no admite mensajes).")
        personas.avisado(self._ctx)

    def _avisar_trimestral(self):
        """Una vez por trimestre, cuando empieza a tocar la revisión de los objetivos anuales."""
        k = trimestral.por_avisar(self._ctx)
        if k is None:
            return
        autorizados = self.autorizados()
        if not autorizados:
            return
        texto = ("Toca la revisión trimestral (%s): mira cómo van tus objetivos del año. La tienes en el panel, en Semana."
                 % k.replace("-T", " · trimestre "))
        for chat in sorted(autorizados):
            try:
                self._enviar(chat, texto)
            except ErrorTelegram as e:
                if e.fatal or e.codigo not in (400, 403):
                    raise
                self._decir("Telegram: no he podido avisar de la revisión trimestral (el chat no admite mensajes).")
        trimestral.avisada(self._ctx, k)

    def _avisar_capsula(self):
        """El día de apertura avisa a los chats autorizados de que la cápsula del tiempo ya se puede leer (sin la carta)."""
        c = capsula.por_avisar(self._ctx)
        if c is None:
            return
        autorizados = self.autorizados()
        if not autorizados:
            return
        texto = ("Hoy se abre tu cápsula del tiempo, la que escribiste el %s. La tienes en el panel, en Inicio y en Semana."
                 % date.fromisoformat(c["escrita"]).strftime("%d/%m/%Y"))
        for chat in sorted(autorizados):
            try:
                self._enviar(chat, texto)
            except ErrorTelegram as e:
                if e.fatal or e.codigo not in (400, 403):
                    raise
                self._decir("Telegram: no he podido avisar de la cápsula del tiempo (el chat no admite mensajes).")
        capsula.avisada(self._ctx)

def chats_autorizados(ctx):
    """Los números de chat de telegram.chat_ids (enteros, o texto con un entero); lo que no lo sea se ignora."""
    t = ctx.conf.get("telegram")
    ids = t.get("chat_ids") if isinstance(t, dict) else None
    out = set()
    for i in ids if isinstance(ids, list) else []:
        if _entero(i):
            out.add(i)
        elif isinstance(i, str) and RE_ID.match(i.strip()):
            out.add(int(i.strip()))
    return out


def describir(ctx, entorno=None):
    """Una línea para --diagnostico: si el bot está activado, con cuántos chats habla y si encuentra el token (nunca lo muestra)."""
    conf = ctx.conf.get("telegram")
    if not isinstance(conf, dict) or conf.get("activo") is not True:
        return "desactivado"
    if ctx.demo:
        return "no se activa en la demostración"
    n = len(chats_autorizados(ctx))
    chats = "%d %s" % (n, "chat autorizado" if n == 1 else "chats autorizados") if n else "sin chats autorizados"
    token = leer_token(ctx, entorno)
    if not token:
        return "activado · %s · FALTA EL TOKEN (archivo %s o variable %s)" % (chats, FICHERO_TOKEN, ENV_TELEGRAM)
    if not RE_TOKEN.match(token):
        return "activado · %s · EL TOKEN NO TIENE EL FORMATO ESPERADO" % chats
    return "activado · %s · token encontrado" % chats


def arrancar(ctx, salida=print, entorno=None, **opciones):
    """Arranca el bot si está activado y se puede. Devuelve el Bot en marcha o None; nunca lanza un error."""
    conf = ctx.conf.get("telegram")
    if not isinstance(conf, dict) or conf.get("activo") is not True:
        return None
    try:
        if ctx.demo:
            salida("Telegram: en la demostración el bot no se activa.")
            return None
        token = leer_token(ctx, entorno)
        if not token:
            salida("Telegram: está activado pero falta el token (archivo %s o variable %s). El panel sigue sin el bot."
                   % (FICHERO_TOKEN, ENV_TELEGRAM))
            return None
        if not RE_TOKEN.match(token):
            salida("Telegram: el token no tiene el formato esperado (como 123456:ABC…). El panel sigue sin el bot.")
            return None
        bot = Bot(ctx, token, salida=salida, **opciones)
        n = len(bot.autorizados())
        if n:
            salida("Telegram: bot activado (%d %s)." % (n, "chat autorizado" if n == 1 else "chats autorizados"))
        else:
            salida("Telegram: bot activado, pero sin chats autorizados: no contestará a nadie. Escríbele al bot y añade el "
                   "número de chat que saldrá aquí a telegram.chat_ids en bishop.local.json.")
        return bot.iniciar()
    except Exception as e:
        salida("Telegram: no he podido arrancar el bot (%s). El panel sigue sin él." % type(e).__name__)
        return None
