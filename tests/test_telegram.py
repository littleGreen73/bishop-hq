"""Bot de Telegram opcional (SPEC-004): token, quién puede hablarle, /status, /ahora, /foco, el aviso al acabar una sesión y los
fallos de la red. Todo contra un Telegram de mentira: ninguna prueba sale a Internet."""
import http.client
import io
import os
import ssl
import threading
import time
import unittest
import urllib.error
from datetime import date, datetime, timedelta
from unittest import mock

from mother_hq import datos, madre, telegram
from mother_hq.config import ENV_TELEGRAM

from .ayuda import ApiFalsa, Reloj, contexto_demo, contexto_vacio, escribir, esperar, instantanea

TOKEN = "123456:ABC-def_GHI"
SECRETO = "ABC-def_GHI"
CHAT, OTRO = 111, 222
HOY = date(2026, 11, 4)
NADA_PENDIENTE = "Nada pendiente para hoy. Buen momento para avanzar en la factoría o revisar Decidir."
ERROR_FOCO_EN_MARCHA = "Ya hay una sesión de foco en marcha (%s). Para pararla: /foco parar"


def mensaje(chat, texto=None, numero=1, **extra):
    """Una novedad de getUpdates con un mensaje de un chat privado (sin «texto» es, por ejemplo, una pegatina)."""
    m = {"message_id": numero, "date": 0, "chat": {"id": chat, "type": "private"}, "from": {"id": chat, "is_bot": False}}
    if texto is not None:
        m["text"] = texto
    m.update(extra)
    return {"update_id": numero, "message": m}


class TelegramFalso:
    """Un Telegram de mentira con memoria: guarda lo que se le escribe, lo entrega por getUpdates y anota lo que contesta el bot.

    sondeo y envio son ganchos opcionales: reciben la petición y, si devuelven algo (un objeto o (código, objeto)), eso es lo que
    contesta el servidor; si devuelven None se contesta lo normal.
    """

    def __init__(self, test, token=TOKEN):
        self.token, self.cola, self.enviados, self.numero = token, [], [], 0
        self.sondeo_propio = self.envio_propio = None
        self.candado = threading.Lock()
        self.ruta_sondeo, self.ruta_envio = "/bot%s/getUpdates" % token, "/bot%s/sendMessage" % token
        self.api = ApiFalsa(test, {self.ruta_sondeo: self._sondeo, self.ruta_envio: self._envio})
        self.url = self.api.url

    def escribir(self, chat, texto=None, **extra):
        with self.candado:
            self.numero += 1
            self.cola.append(mensaje(chat, texto, self.numero, **extra))
            return self.numero

    def sondeos(self):
        return [p["cuerpo"] for p in self.api.a(self.ruta_sondeo)]

    def textos(self, chat=None):
        with self.candado:
            return [e["text"] for e in self.enviados if chat is None or e["chat_id"] == chat]

    def _sondeo(self, p):
        propio = self.sondeo_propio(p) if self.sondeo_propio else None
        if propio is not None:
            return propio
        offset = p["cuerpo"].get("offset") if isinstance(p["cuerpo"], dict) else None
        with self.candado:
            if offset == -1:                 # solo la última novedad; todas las anteriores se olvidan
                self.cola = self.cola[-1:]
            elif offset is not None:         # lo anterior al offset ya está confirmado
                self.cola = [u for u in self.cola if u["update_id"] >= offset]
            return {"ok": True, "result": list(self.cola)}

    def _envio(self, p):
        propio = self.envio_propio(p) if self.envio_propio else None
        if propio is not None:
            return propio
        with self.candado:
            self.enviados.append(p["cuerpo"])
        return {"ok": True, "result": {"message_id": len(self.enviados)}}


class Base(unittest.TestCase):
    """Un contexto vacío con el chat CHAT autorizado, el reloj a las 10:00 del 4 de noviembre y un Telegram de mentira."""

    def setUp(self):
        self.ctx = contexto_vacio(self, telegram={"activo": True, "chat_ids": [CHAT]})
        self.reloj = Reloj(self.ctx)
        self.tg = TelegramFalso(self)
        self.bot, self.salida = self.nuevo_bot()

    def nuevo_bot(self, token=TOKEN, **opciones):
        salida = []
        opciones.setdefault("pausa", 0.02)
        opciones.setdefault("esperas", (0.02,))
        bot = telegram.Bot(self.ctx, token, api=self.tg.url, salida=salida.append, **opciones)
        self.addCleanup(bot.parar)
        return bot, salida

    def foco(self):
        return datos.cargar(self.ctx)["foco"]

    def arrancar(self, bot=None):
        """Pone el hilo en marcha y espera a que ya haya hecho su primera consulta (la que descarta lo escrito antes)."""
        (bot or self.bot).iniciar()
        self.assertTrue(esperar(lambda: len(self.tg.sondeos()) >= 2, 10))

    def mas_consultas(self, n=4):
        """Deja pasar unas cuantas vueltas del bot: sirve para comprobar que algo NO se repite."""
        antes = len(self.tg.sondeos())
        self.assertTrue(esperar(lambda: len(self.tg.sondeos()) >= antes + n, 10))

    def tarea_de_hoy(self, texto):
        datos.tarea_nueva(self.ctx, texto, "personal", 25, HOY.isoformat())
        self.ctx.invalidar()


class TestToken(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)
        self.archivo = self.ctx.aqui / telegram.FICHERO_TOKEN

    def test_sale_de_la_variable_de_entorno(self):
        self.assertEqual(telegram.leer_token(self.ctx, {ENV_TELEGRAM: "  %s \n" % TOKEN}), TOKEN)

    def test_sin_argumento_lee_el_entorno_del_proceso(self):
        with mock.patch.dict(os.environ, {ENV_TELEGRAM: TOKEN}):
            self.assertEqual(telegram.leer_token(self.ctx), TOKEN)

    def test_sin_variable_sale_del_archivo_junto_al_programa(self):
        escribir(self.ctx.aqui, ".telegram_token", "\n  %s  \nuna segunda línea que no es el token\n" % TOKEN)
        self.assertEqual(telegram.leer_token(self.ctx, {}), TOKEN)

    def test_el_archivo_puede_venir_con_bom_y_saltos_de_windows(self):
        self.archivo.write_bytes(b"\xef\xbb\xbf" + TOKEN.encode("utf-8") + b"\r\n")
        self.assertEqual(telegram.leer_token(self.ctx, {}), TOKEN)

    def test_la_variable_manda_sobre_el_archivo_y_una_variable_vacia_no(self):
        escribir(self.ctx.aqui, ".telegram_token", "9:DELARCHIVO\n")
        self.assertEqual(telegram.leer_token(self.ctx, {ENV_TELEGRAM: TOKEN}), TOKEN)
        self.assertEqual(telegram.leer_token(self.ctx, {ENV_TELEGRAM: "   "}), "9:DELARCHIVO")

    def test_sin_nada_no_hay_token(self):
        self.assertEqual(telegram.leer_token(self.ctx, {}), "")

    def test_un_archivo_vacio_ilegible_o_que_es_una_carpeta_no_da_token(self):
        escribir(self.ctx.aqui, ".telegram_token", "  \n\n")
        self.assertEqual(telegram.leer_token(self.ctx, {}), "")
        self.archivo.write_bytes(b"\xff\xfe\x00\x80 esto no es UTF-8")
        self.assertEqual(telegram.leer_token(self.ctx, {}), "")
        self.archivo.unlink()
        self.archivo.mkdir()
        self.assertEqual(telegram.leer_token(self.ctx, {}), "")


class TestTexto(unittest.TestCase):
    def test_un_texto_que_cabe_no_se_toca(self):
        self.assertEqual(telegram.recortar("hola"), "hola")
        self.assertEqual(telegram.recortar("x" * 4096), "x" * 4096)
        self.assertEqual(telegram.recortar("😀" * 2048), "😀" * 2048)       # dos unidades cada uno: 4096 justas
        self.assertEqual(telegram.recortar(12345), "12345")

    def test_uno_largo_se_corta_y_acaba_en_puntos_suspensivos(self):
        self.assertEqual(telegram.recortar("x" * 5000), "x" * 4095 + "…")

    def test_cuenta_unidades_utf16_y_no_caracteres(self):
        r = telegram.recortar("😀" * 3000)
        self.assertEqual((telegram._unidades(r), r), (4095, "😀" * 2047 + "…"))
        self.assertEqual(telegram._unidades("a😀"), 3)

    def test_nunca_parte_un_caracter_de_dos_unidades_ni_deja_un_espacio_delante(self):
        self.assertEqual(telegram.recortar("a😀😀😀", 4), "a😀…")
        self.assertEqual(telegram.recortar("hola mundo", 6), "hola…")

    def test_limpiar_tapa_el_token_entero_y_tambien_su_parte_secreta(self):
        self.assertEqual(telegram._limpiar("fallo con %s y con %s" % (TOKEN, SECRETO), TOKEN), "fallo con *** y con ***")
        self.assertEqual(telegram._limpiar("sin nada", TOKEN), "sin nada")
        self.assertEqual(telegram._limpiar("sin token", ""), "sin token")
        self.assertEqual(telegram._limpiar(ValueError(TOKEN), TOKEN), "***")


class TestOrden(unittest.TestCase):
    def test_las_ordenes_que_entiende(self):
        casos = (("/status", ("status", "")), ("/STATUS", ("status", "")), ("  /ahora  ", ("ahora", "")),
                 ("/status@MadreBot", ("status", "")), ("/foco", ("foco", "")),
                 ("/foco 25 revisar la propuesta", ("foco", "25 revisar la propuesta")),
                 ("/foco@MadreBot   parar ", ("foco", "parar")),
                 ("Roboti, dime status", ("status", "")), ("roboti dime el status", ("status", "")),
                 ("ROBOTI: dime status!", ("status", "")))
        for texto, esperado in casos:
            with self.subTest(texto=texto):
                self.assertEqual(telegram._orden(texto), esperado)

    def test_todo_lo_demas_no_es_una_orden(self):
        for texto in ("", "hola", "/", "/start", "/otra cosa", "/status2", "status", "dime status", "Roboti, dime status por favor"):
            with self.subTest(texto=texto):
                self.assertIsNone(telegram._orden(texto))


class TestProximoEvento(unittest.TestCase):
    def proximo(self, eventos, hora=(10, 0)):
        return telegram._proximo_evento(eventos, datetime(2026, 11, 4, *hora))

    def test_hoy_cuenta_desde_la_hora_actual_y_las_tareas_no_son_eventos(self):
        ev = {"2026-11-04": [["Una tarea", "tarea", "personal"], ["Ya pasó", "09:59", "x"], ["Ahora", "10:00", "x"],
                             ["Luego", "17:30", "x"]]}
        self.assertEqual(self.proximo(ev), (HOY, "10:00"))
        self.assertEqual(self.proximo(ev, (10, 1)), (HOY, "17:30"))
        self.assertIsNone(self.proximo(ev, (17, 31)))

    def test_el_de_todo_el_dia_de_hoy_ya_empezo_pero_el_de_otro_dia_cuenta(self):
        self.assertIsNone(self.proximo({"2026-11-04": [["Cumple", "todo el día", "x"]]}))
        ev = {"2026-11-05": [["Dentista", "09:30", "x"], ["Entrega", "todo el día", "x"]]}
        self.assertEqual(self.proximo(ev), (date(2026, 11, 5), ""))       # el de todo el día va antes que los de hora

    def test_gana_el_mas_cercano_se_cuenten_como_se_cuenten(self):
        ev = {"2026-11-09": [["B", "08:00", "x"]], "2026-11-05": [["A", "12:00", "x"]], "2026-11-03": [["Ayer", "23:00", "x"]]}
        self.assertEqual(self.proximo(ev), (date(2026, 11, 5), "12:00"))

    def test_datos_raros_no_rompen_nada(self):
        ev = {"no es una fecha": [["x", "10:00", "y"]], "2026-11-05": "no es una lista", None: [],
              "2026-11-06": [["solo titulo"], 5, None, ["h", 7], ["h", "25:99"], ["h", "9:30"], ["h", ""]]}
        self.assertIsNone(self.proximo(ev))
        for crudo in (None, [], "x", 5):
            self.assertIsNone(self.proximo(crudo))

    def test_como_se_dice_cuando(self):
        casos = (((HOY, "10:00"), "hoy a las 10:00"), ((HOY + timedelta(days=1), "09:30"), "mañana a las 09:30"),
                 ((HOY + timedelta(days=1), ""), "mañana, todo el día"), ((date(2026, 11, 9), "18:00"), "el lun 9 nov a las 18:00"),
                 ((date(2026, 12, 25), ""), "el vie 25 dic, todo el día"))
        for evento, esperado in casos:
            with self.subTest(evento=evento):
                self.assertEqual(telegram._cuando(evento, HOY), esperado)


class TestAutorizados(Base):
    def autorizados(self, ids):
        self.ctx.conf["telegram"]["chat_ids"] = ids
        return self.bot.autorizados()

    def test_son_los_chats_de_chat_ids(self):
        self.assertEqual(self.bot.autorizados(), {CHAT})

    def test_acepta_enteros_y_numeros_escritos_como_texto(self):
        self.assertEqual(self.autorizados([111, "222", " -100333 "]), {111, 222, -100333})

    def test_ignora_lo_que_no_es_un_numero_de_chat(self):
        self.assertEqual(self.autorizados([True, False, "abc", 1.5, None, "12.5", [5], {"a": 1}, "", "1" * 19, 7]), {7})

    def test_sin_lista_o_con_otra_cosa_no_hay_nadie(self):
        for valor in (None, 111, "111", {"a": 1}):
            with self.subTest(valor=valor):
                self.assertEqual(self.autorizados(valor), set())
        self.ctx.conf["telegram"] = "roto"
        self.assertEqual(self.bot.autorizados(), set())
        del self.ctx.conf["telegram"]
        self.assertEqual(self.bot.autorizados(), set())


class TestProcesar(Base):
    def test_contesta_en_el_chat_autorizado_y_en_texto_plano(self):
        self.bot.procesar(mensaje(CHAT, "/ahora"))
        self.assertEqual(self.tg.enviados, [{"chat_id": CHAT, "text": NADA_PENDIENTE}])      # sin parse_mode ni nada más

    def test_un_chat_desconocido_no_recibe_respuesta_y_se_dice_su_numero_nunca_su_texto(self):
        self.bot.procesar(mensaje(999, "contraseña-123"))
        self.assertEqual((self.tg.enviados, self.tg.api.peticiones), ([], []))
        self.assertEqual(len(self.salida), 1)
        self.assertIn("el chat 999", self.salida[0])
        self.assertIn("telegram.chat_ids", self.salida[0])
        self.assertNotIn("contraseña-123", self.salida[0])

    def test_un_chat_desconocido_no_puede_empezar_sesiones_ni_nada(self):
        for orden in ("/foco 25 intruso", "/foco parar", "/status", "/ahora"):
            self.bot.procesar(mensaje(999, orden))
        self.assertEqual((self.foco(), self.tg.api.peticiones), ({"hist": [], "activo": None}, []))

    def test_el_aviso_de_un_desconocido_se_repite_como_mucho_cada_cinco_minutos(self):
        reloj = [1000.0]
        bot, salida = self.nuevo_bot(mono=lambda: reloj[0])
        bot.procesar(mensaje(999, "a"))
        bot.procesar(mensaje(999, "b"))
        reloj[0] += telegram.AVISO_EXTRANOS - 1
        bot.procesar(mensaje(999, "c"))
        self.assertEqual(len(salida), 1)
        reloj[0] += 1
        bot.procesar(mensaje(999, "d"))
        bot.procesar(mensaje(998, "e"))                 # otro chat desconocido: aviso propio
        self.assertEqual(len(salida), 3)
        self.assertIn("el chat 998", salida[2])

    def test_la_memoria_de_desconocidos_tiene_tope(self):
        for n in range(telegram.MAX_EXTRANOS + 5):
            self.bot.procesar(mensaje(1000 + n, "hola"))
        self.assertLessEqual(len(self.bot._extranos), telegram.MAX_EXTRANOS)

    def test_la_lista_de_chats_se_lee_en_cada_mensaje(self):
        self.bot.procesar(mensaje(OTRO, "/ahora"))
        self.assertEqual(self.tg.enviados, [])
        self.ctx.conf["telegram"]["chat_ids"].append(OTRO)
        self.bot.procesar(mensaje(OTRO, "/ahora"))
        self.assertEqual(self.tg.textos(OTRO), [NADA_PENDIENTE])

    def test_vale_un_grupo_con_numero_negativo(self):
        self.ctx.conf["telegram"]["chat_ids"] = [-100123]
        self.bot.procesar(mensaje(-100123, "/status"))
        self.assertEqual(len(self.tg.enviados), 1)
        self.assertEqual(self.tg.enviados[0]["chat_id"], -100123)

    def test_ignora_a_otros_bots(self):
        self.bot.procesar(mensaje(CHAT, "/status", **{"from": {"id": 5, "is_bot": True}}))
        self.bot.procesar(mensaje(999, "/status", **{"from": {"id": 6, "is_bot": True}}))
        self.assertEqual((self.tg.enviados, self.salida), ([], []))

    def test_lo_que_no_es_una_orden_recibe_la_ayuda(self):
        casos = (mensaje(CHAT, "hola"), mensaje(CHAT, "/start"), mensaje(CHAT, "/otra"), mensaje(CHAT, ""),
                 mensaje(CHAT, None), mensaje(CHAT, None, photo=[{"file_id": "x"}]), mensaje(CHAT, None, text=123))
        for n, caso in enumerate(casos):
            with self.subTest(n=n):
                self.bot.procesar(caso)
        self.assertEqual(self.tg.textos(), [telegram.AYUDA] * len(casos))
        for trozo in ("/status", "/ahora", "/foco [minutos] [texto]", "/foco parar", "Roboti, dime status"):
            self.assertIn(trozo, telegram.AYUDA)

    def test_roboti_dime_status_es_lo_mismo_que_status(self):
        self.assertEqual(self.bot.atender(CHAT, "Roboti, dime status"), self.bot.atender(CHAT, "/status"))

    def test_los_asteriscos_y_los_guiones_bajos_llegan_tal_cual(self):
        titulo = "Revisar *negrita* y _cursiva_ [enlace](http://x) <b>x</b>"
        self.tarea_de_hoy(titulo)
        self.bot.procesar(mensaje(CHAT, "/ahora"))
        self.assertEqual(len(self.tg.enviados), 1)
        self.assertIn("Ahora: %s\n" % titulo, self.tg.enviados[0]["text"])
        self.assertEqual(set(self.tg.enviados[0]), {"chat_id", "text"})

    def test_los_emojis_y_los_acentos_hacen_el_viaje_completo(self):
        self.bot.procesar(mensaje(CHAT, "/foco 10 café ☕ 😀 niño"))
        self.assertIn("«café ☕ 😀 niño»", self.tg.textos()[0])
        self.assertEqual(self.foco()["activo"]["t"], "café ☕ 😀 niño")

    def test_un_texto_largo_se_corta_al_enviarlo(self):
        self.bot._enviar(CHAT, "x" * 5000)
        self.assertEqual(self.tg.textos(), ["x" * 4095 + "…"])

    def test_un_fallo_al_contestar_se_dice_sin_el_texto_y_no_tira_nada(self):
        self.tg.envio_propio = lambda p: (403, {"ok": False, "description": "Forbidden: bot was blocked by the user"})
        self.bot.procesar(mensaje(CHAT, "/foco 25 contraseña-123"))
        self.assertEqual(self.salida, ["Telegram: no he podido contestar a un mensaje: responde con el error 403 (Forbidden: "
                                       "bot was blocked by the user)."])

    def test_un_fallo_fatal_al_contestar_si_se_propaga(self):
        self.tg.envio_propio = lambda p: (401, {"ok": False, "description": "Unauthorized"})
        with self.assertRaises(telegram.ErrorTelegram) as c:
            self.bot.procesar(mensaje(CHAT, "/ahora"))
        self.assertTrue(c.exception.fatal)

    def test_si_atender_falla_se_contesta_algo_amable_sin_contar_el_detalle(self):
        with mock.patch.object(madre, "modelo", side_effect=RuntimeError("secreto-xyz")):
            self.bot.procesar(mensaje(CHAT, "/status"))
        self.assertEqual(self.tg.textos(), ["Ahora mismo no puedo leer tus datos. Inténtalo de nuevo en un momento."])
        self.assertEqual(self.salida, ["Telegram: no he podido atender un mensaje (RuntimeError)."])

    def test_novedades_raras_no_hacen_nada(self):
        otras = ({"edited_message": mensaje(CHAT, "/status")["message"]}, {"channel_post": mensaje(CHAT, "/status")["message"]})
        raras = (None, [], "x", 5, {}, {"message": None}, {"message": "x"}, {"message": {}}, {"message": {"chat": None}},
                 {"message": {"chat": {}}}, {"message": {"chat": {"id": "111"}, "text": "/status"}},
                 {"message": {"chat": {"id": True}, "text": "/status"}}, {"message": {"chat": {"id": 1.5}, "text": "/status"}})
        for u in otras + raras:
            with self.subTest(u=u):
                self.bot.procesar(u)
        self.assertEqual((self.tg.enviados, self.salida), ([], []))

    def test_el_contenido_de_los_mensajes_no_va_a_la_consola(self):
        self.bot.procesar(mensaje(CHAT, "/foco 25 contraseña-123"))
        self.bot.procesar(mensaje(CHAT, "contraseña-123"))
        self.bot.procesar(mensaje(999, "contraseña-123"))
        self.assertFalse([l for l in self.salida if "contraseña-123" in l])

    def test_status_ahora_y_la_ayuda_no_escriben_nada(self):
        foto = instantanea(self.ctx.raiz, self.ctx.datos)
        for texto in ("/status", "/ahora", "hola", "/start", "Roboti, dime status", "/foco parar", "/foco 0"):
            self.bot.procesar(mensaje(CHAT, texto))
        self.bot.procesar(mensaje(999, "/foco 25"))
        self.assertEqual(instantanea(self.ctx.raiz, self.ctx.datos), foto)


class TestEstado(unittest.TestCase):
    """Lo que dicen /status y /ahora con la demostración, a las 10:00 del 4 de noviembre."""

    def setUp(self):
        self.ctx = contexto_demo(self)
        self.ctx.conf["telegram"] = {"activo": True, "chat_ids": [CHAT]}
        self.reloj = Reloj(self.ctx)
        self.bot = telegram.Bot(self.ctx, TOKEN, salida=lambda texto: None)

    def test_status_de_la_demo(self):
        self.assertEqual(self.bot.atender(CHAT, "/status"), "\n".join((
            "Hoy · mié 4 nov",
            "Puntuación del día: 20/100 (tareas 8 · foco 8 · hábitos 4 · entreno 0)",
            "Tareas · vencidas: 2 · de hoy: 2 · hechas hoy: 1",
            "Próximo evento: hoy a las 10:00",
            "Decisiones pendientes: 6",
            "Correos por responder: 9",
            "Proyectos estancados: 1")))

    def test_las_cifras_son_las_del_panel(self):
        m, texto = madre.modelo(self.ctx), self.bot.atender(CHAT, "/status")
        p = m["puntuacion"]
        for linea in ("Puntuación del día: %d/100 (tareas %d · foco %d · hábitos %d · entreno %d)" % (p["total"], p["tareas"], p["foco"], p["hab"], p["ent"]),
                      "Decisiones pendientes: %d" % len(m["decidir"]), "Correos por responder: %d" % m["correo"]["no_leidos"],
                      "Proyectos estancados: %d" % sum(1 for x in m["proyectos"] if madre.estancado(x)),
                      "hechas hoy: %d" % len(m["hechas_hoy"])):
            self.assertIn(linea, texto)

    def test_no_cuenta_nada_de_lo_que_hay_dentro(self):
        m, texto = madre.modelo(self.ctx), self.bot.atender(CHAT, "/status")
        secretos = [t["x"] for t in m["tareas"]] + [p["n"] for p in m["proyectos"]]
        secretos += [e[0] for dia in m["eventos"].values() for e in dia]
        secretos += [c[k] for c in m["correo"]["items"] for k in ("de", "as")]
        secretos = [s for s in secretos if isinstance(s, str) and len(s) >= 5]
        self.assertGreater(len(secretos), 40)
        for s in secretos:
            self.assertNotIn(s, texto)

    def test_el_proximo_evento_avanza_con_la_hora_y_con_los_dias(self):
        for cuando, esperado in ((datetime(2026, 11, 4, 10, 0, 59), "hoy a las 10:00"), (datetime(2026, 11, 4, 10, 1), "hoy a las 17:30"),
                                 (datetime(2026, 11, 4, 17, 31), "mañana a las 09:30"),
                                 (datetime(2026, 11, 5, 10, 0), "mañana, todo el día"),
                                 (datetime(2026, 11, 11, 12, 0), "el vie 13 nov a las 11:00")):
            with self.subTest(cuando=cuando):
                self.reloj.cuando = cuando
                self.assertIn("Próximo evento: %s\n" % esperado, self.bot.atender(CHAT, "/status") + "\n")

    def test_ahora_de_la_demo(self):
        self.assertEqual(self.bot.atender(CHAT, "/ahora"), "\n".join((
            "Ahora: Renovar el carné de la biblioteca",
            "Está vencida desde el 30 oct. Quitártela ahora libera el resto del día.",
            "Después te quedan 3 más (entre vencidas y de hoy).")))


class TestPanelVacio(Base):
    def test_status_responde_con_ceros_y_dice_que_gmail_no_esta_conectado(self):
        self.assertEqual(self.bot.atender(CHAT, "/status"), "\n".join((
            "Hoy · mié 4 nov",
            "Puntuación del día: 0/100 (tareas 0 · foco 0 · hábitos 0 · entreno 0)",
            "Tareas · vencidas: 0 · de hoy: 0 · hechas hoy: 0",
            "Próximo evento: ninguno",
            "Decisiones pendientes: 0",
            "Correos por responder: Gmail no está conectado",
            "Proyectos estancados: 0")))

    def test_ahora_dice_que_no_hay_nada_pendiente(self):
        self.assertEqual(self.bot.atender(CHAT, "/ahora"), NADA_PENDIENTE)

    def test_con_una_sola_tarea_no_habla_de_mas(self):
        self.tarea_de_hoy("Escribir la propuesta")
        self.assertEqual(self.bot.atender(CHAT, "/ahora"),
                         "Ahora: Escribir la propuesta\nEs para hoy y es lo siguiente de tu plan.")
        self.assertIn("de hoy: 1", self.bot.atender(CHAT, "/status"))

    def test_si_hay_mas_cuenta_cuantas(self):
        self.tarea_de_hoy("Escribir la propuesta")
        self.tarea_de_hoy("Llamar al banco")
        self.assertTrue(self.bot.atender(CHAT, "/ahora").endswith("\nDespués te quedan 1 más (entre vencidas y de hoy)."))


class TestFoco(Base):
    def test_por_defecto_son_25_minutos(self):
        r = self.bot.atender(CHAT, "/foco")
        self.assertEqual(r, "Sesión de foco en marcha: 25 min. Termina a las 10:25. Te aviso aquí cuando acabe.")
        a = self.foco()["activo"]
        self.assertEqual((a["t"], a["min"], a["ini"], a["fin"], a["origen"], a["chat"]),
                         ("Sesión libre", 25, "2026-11-04T10:00:00", "2026-11-04T10:25:00", "telegram", CHAT))

    def test_con_minutos_y_descripcion(self):
        r = self.bot.atender(CHAT, "/foco 50 revisar la propuesta")
        self.assertEqual(r, "Sesión de foco en marcha: 50 min · «revisar la propuesta». Termina a las 10:50. "
                            "Te aviso aquí cuando acabe.")
        a = self.foco()["activo"]
        self.assertEqual((a["t"], a["min"], a["origen"], a["chat"]), ("revisar la propuesta", 50, "telegram", CHAT))

    def test_sin_numero_el_texto_es_la_descripcion(self):
        self.assertIn("25 min · «revisar la propuesta».", self.bot.atender(CHAT, "/foco revisar la propuesta"))

    def test_los_limites_y_el_signo_mas(self):
        for texto, minutos in (("/foco 1", 1), ("/foco 240", 240), ("/foco +25", 25), ("/foco 007", 7), ("/foco 25 25 minutos", 25)):
            with self.subTest(texto=texto):
                self.assertIn("en marcha: %d min" % minutos, self.bot.atender(CHAT, texto))
                self.assertEqual(self.foco()["activo"]["min"], minutos)
                datos.foco_cerrar(self.ctx, False)

    def test_una_duracion_mal_escrita_no_empieza_nada(self):
        for duracion in ("0", "-5", "25m", "25.5", "25,5", "241", "+0", "-0", "999999", "1000000", "9" * 30):
            with self.subTest(duracion=duracion):
                self.assertEqual(self.bot.atender(CHAT, "/foco %s revisar" % duracion), telegram.DURACION_MAL)
                self.assertIsNone(self.foco()["activo"])
        self.assertIn("240", telegram.DURACION_MAL)

    def test_con_una_sesion_en_marcha_no_empieza_otra(self):
        self.bot.atender(CHAT, "/foco 25")
        self.assertEqual(self.bot.atender(CHAT, "/foco 10"), ERROR_FOCO_EN_MARCHA % "quedan 25 min")
        self.reloj.avanzar(minutes=10, seconds=1)
        self.assertEqual(self.bot.atender(CHAT, "/foco 10"), ERROR_FOCO_EN_MARCHA % "quedan 15 min")
        self.reloj.avanzar(minutes=14, seconds=30)
        self.assertEqual(self.bot.atender(CHAT, "/foco 10"), ERROR_FOCO_EN_MARCHA % "queda menos de un minuto")
        self.assertEqual(self.foco()["activo"]["min"], 25)

    def test_una_sesion_empezada_en_el_panel_tambien_cuenta(self):
        datos.foco_iniciar(self.ctx, "Escribir", "personal", 30)
        self.assertEqual(self.bot.atender(CHAT, "/foco 10"), ERROR_FOCO_EN_MARCHA % "quedan 30 min")

    def test_la_duracion_se_valida_aunque_haya_una_sesion_en_marcha(self):
        self.bot.atender(CHAT, "/foco 25")
        self.assertEqual(self.bot.atender(CHAT, "/foco 0"), telegram.DURACION_MAL)

    def test_si_otra_sesion_se_cuela_entre_medias_lo_dice(self):
        datos.foco_iniciar(self.ctx, "Escribir", "personal", 30)
        activa = self.foco()["activo"]
        with mock.patch.object(self.bot, "_activa", side_effect=[None, activa]):
            self.assertEqual(self.bot.atender(CHAT, "/foco 10"), ERROR_FOCO_EN_MARCHA % "quedan 30 min")
        with mock.patch.object(self.bot, "_activa", side_effect=[None, None]):
            self.assertEqual(self.bot.atender(CHAT, "/foco 10"), "No he podido empezar la sesión de foco. Inténtalo de nuevo.")

    def test_pasada_la_medianoche_dice_mañana(self):
        self.reloj.cuando = datetime(2026, 11, 4, 23, 0, 0)
        self.assertEqual(self.bot.atender(CHAT, "/foco 90 tarde"),
                         "Sesión de foco en marcha: 90 min · «tarde». Termina mañana a las 00:30. Te aviso aquí cuando acabe.")

    def test_parar_sin_sesion(self):
        self.assertEqual(self.bot.atender(CHAT, "/foco parar"), "No hay ninguna sesión de foco en marcha.")

    def test_parar_apunta_los_minutos_que_llevaba(self):
        self.bot.atender(CHAT, "/foco 25 informe")
        self.reloj.avanzar(minutes=10)
        self.assertEqual(self.bot.atender(CHAT, "/foco parar"), "Sesión parada. Apunto 10 min de los 25 previstos.")
        f = self.foco()
        self.assertIsNone(f["activo"])
        s, = f["hist"]
        self.assertEqual((s["t"], s["min"], s["origen"], s["chat"], s["avisado"]), ("informe", 10, "telegram", CHAT, True))
        self.assertEqual(datos.foco_por_avisar(self.ctx), [])             # ya lo sabe quien la paró: no se anuncia

    def test_parar_casi_al_final_apunta_la_sesion_entera(self):
        self.bot.atender(CHAT, "/foco 25")
        self.reloj.avanzar(minutes=24, seconds=45)
        self.assertEqual(self.bot.atender(CHAT, "/foco parar"), "Sesión parada. Apunto 25 min.")

    def test_las_palabras_para_parar(self):
        for palabra in ("parar", "PARAR", "para", "stop", "detener", "terminar", "Parar "):
            with self.subTest(palabra=palabra):
                self.bot.atender(CHAT, "/foco 25")
                self.reloj.avanzar(minutes=5)
                self.assertEqual(self.bot.atender(CHAT, "/foco %s" % palabra), "Sesión parada. Apunto 5 min de los 25 previstos.")

    def test_parar_antes_de_medio_minuto_no_apunta_nada(self):
        self.bot.atender(CHAT, "/foco 25")
        self.reloj.avanzar(seconds=20)
        self.assertEqual(self.bot.atender(CHAT, "/foco parar"), "La sesión llevaba menos de medio minuto: la dejo sin apuntar.")
        self.assertEqual(self.foco(), {"hist": [], "activo": None})

    def test_parar_de_fumar_es_una_sesion_nueva_no_una_orden_de_parar(self):
        self.assertIn("25 min · «parar de fumar».", self.bot.atender(CHAT, "/foco parar de fumar"))
        self.assertEqual(self.foco()["activo"]["t"], "parar de fumar")

    def test_tambien_para_una_sesion_empezada_en_el_panel(self):
        datos.foco_iniciar(self.ctx, "Escribir", "personal", 30)
        self.reloj.avanzar(minutes=12)
        self.assertEqual(self.bot.atender(CHAT, "/foco parar"), "Sesión parada. Apunto 12 min de los 30 previstos.")
        s, = self.foco()["hist"]
        self.assertEqual(s["min"], 12)
        self.assertNotIn("origen", s)                  # lo del panel no lleva marca de origen: el historial no cambia de forma

    def test_si_la_sesion_acaba_justo_antes_de_pararla(self):
        self.bot.atender(CHAT, "/foco 25")
        self.reloj.avanzar(minutes=10)
        with mock.patch.object(telegram.datos, "foco_cerrar", return_value=None):
            self.assertEqual(self.bot.atender(CHAT, "/foco parar"), "La sesión acaba de terminar sola; ya consta en tu historial.")


class TestEsperaSondeo(Base):
    def test_sin_sesion_son_los_30_segundos_de_siempre(self):
        self.assertEqual(self.bot._espera_sondeo(), telegram.ESPERA_SONDEO)

    def test_con_una_sesion_de_telegram_la_consulta_no_pasa_de_su_final(self):
        self.bot.atender(CHAT, "/foco 25")
        self.assertEqual(self.bot._espera_sondeo(), 30)                 # queda mucho
        self.reloj.avanzar(minutes=24, seconds=45)
        self.assertEqual(self.bot._espera_sondeo(), 16)
        self.reloj.avanzar(seconds=14)
        self.assertEqual(self.bot._espera_sondeo(), 2)
        self.reloj.avanzar(seconds=1)                                   # ya terminó: la consolida cargar() y no hay activa
        self.assertEqual(self.bot._espera_sondeo(), 30)

    def test_una_sesion_del_panel_no_cambia_la_espera(self):
        datos.foco_iniciar(self.ctx, "Escribir", "personal", 25)
        self.reloj.avanzar(minutes=24, seconds=45)
        self.assertEqual(self.bot._espera_sondeo(), 30)

    def test_si_no_se_pueden_leer_los_datos_se_espera_lo_de_siempre(self):
        with mock.patch.object(telegram.datos, "cargar", side_effect=OSError("disco")):
            self.assertEqual(self.bot._espera_sondeo(), 30)


class TestAvisos(Base):
    def acabada(self, texto="/foco 1 escribir informe"):
        self.bot.atender(CHAT, texto)
        self.reloj.avanzar(minutes=1, seconds=1)

    def test_avisa_en_el_chat_que_la_empezo_cuando_termina_y_una_sola_vez(self):
        self.bot.atender(CHAT, "/foco 1 escribir informe")
        self.bot._avisar_sesiones()
        self.assertEqual(self.tg.enviados, [])                           # aún en marcha
        self.reloj.avanzar(minutes=1, seconds=1)
        self.bot._avisar_sesiones()
        self.bot._avisar_sesiones()
        self.assertEqual(self.tg.enviados, [{"chat_id": CHAT, "text": "Sesión de foco terminada: «escribir informe», 1 min. "
                                                                      "Ya cuenta en tu historial y en la puntuación."}])
        s, = self.foco()["hist"]
        self.assertEqual((s["origen"], s["chat"], s["avisado"]), ("telegram", CHAT, True))

    def test_no_se_repite_aunque_no_se_pueda_marcar_como_avisada(self):
        self.acabada()
        with mock.patch.object(telegram.datos, "foco_avisado"):
            self.bot._avisar_sesiones()
            self.bot._avisar_sesiones()
        self.assertEqual(len(self.tg.enviados), 1)

    def test_va_al_chat_de_origen_y_no_a_los_demas(self):
        self.ctx.conf["telegram"]["chat_ids"] = [CHAT, OTRO]
        self.bot.atender(OTRO, "/foco 1 mia")
        self.reloj.avanzar(minutes=1, seconds=1)
        self.bot._avisar_sesiones()
        self.assertEqual((self.tg.textos(CHAT), len(self.tg.textos(OTRO))), ([], 1))

    def test_las_sesiones_del_panel_no_se_anuncian(self):
        datos.foco_iniciar(self.ctx, "Escribir", "personal", 1)
        self.reloj.avanzar(minutes=1, seconds=1)
        self.bot._avisar_sesiones()
        self.assertEqual(self.tg.enviados, [])

    def test_si_el_chat_ya_no_esta_autorizado_no_se_avisa(self):
        self.acabada()
        self.ctx.conf["telegram"]["chat_ids"] = [OTRO]
        self.bot._avisar_sesiones()
        self.assertEqual((self.tg.enviados, self.salida), ([], []))

    def test_una_sesion_terminada_hace_mucho_no_se_anuncia(self):
        self.bot.atender(CHAT, "/foco 1")
        self.reloj.avanzar(minutes=45)                                   # la app estuvo apagada
        self.bot._avisar_sesiones()
        self.assertEqual(self.tg.enviados, [])

    def test_si_el_chat_no_admite_mensajes_se_da_por_avisada_y_no_se_insiste(self):
        self.tg.envio_propio = lambda p: (403, {"ok": False, "description": "Forbidden"})
        self.acabada()
        self.bot._avisar_sesiones()
        self.bot._avisar_sesiones()
        self.assertEqual(len(self.tg.api.a(self.tg.ruta_envio)), 1)
        self.assertEqual(self.salida, ["Telegram: no he podido avisar de que terminó una sesión de foco (el chat no admite mensajes)."])

    def test_un_fallo_de_red_al_avisar_se_reintenta_en_la_vuelta_siguiente(self):
        n = []
        self.tg.envio_propio = lambda p: (500, {"ok": False}) if not n and not n.append(1) else None
        self.acabada()
        with self.assertRaises(telegram.ErrorTelegram):
            self.bot._avisar_sesiones()
        self.bot._avisar_sesiones()
        self.assertEqual(len(self.tg.textos(CHAT)), 1)
        self.assertEqual(len(self.tg.api.a(self.tg.ruta_envio)), 2)


class TestSondeo(Base):
    def test_lo_escrito_con_la_aplicacion_apagada_no_se_ejecuta(self):
        self.tg.escribir(CHAT, "/foco 30 viejo")
        self.tg.escribir(CHAT, "/foco 40 viejo")
        self.arrancar()
        self.mas_consultas()
        self.assertEqual((self.tg.enviados, self.foco()["activo"]), ([], None))
        self.tg.escribir(CHAT, "/ahora")
        self.assertTrue(esperar(lambda: self.tg.enviados, 10))
        self.assertEqual(self.tg.textos(), [NADA_PENDIENTE])
        primero = self.tg.sondeos()[0]
        self.assertEqual((primero["offset"], primero["limit"], primero["timeout"]), (-1, 1, 0))

    def test_sin_nada_pendiente_al_arrancar_se_atiende_lo_primero_que_llegue(self):
        self.arrancar()
        self.tg.escribir(CHAT, "/ahora")
        self.assertTrue(esperar(lambda: self.tg.enviados, 10))
        self.assertNotIn("offset", self.tg.sondeos()[1])

    def test_una_orden_no_se_repite_porque_el_offset_avanza(self):
        self.arrancar()
        numero = self.tg.escribir(CHAT, "/foco 25")
        self.assertTrue(esperar(lambda: self.tg.enviados, 10))
        self.mas_consultas()
        self.assertEqual(len(self.tg.enviados), 1)
        self.assertEqual(self.tg.sondeos()[-1]["offset"], numero + 1)

    def test_solo_pide_mensajes(self):
        self.arrancar()
        self.mas_consultas()
        for s in self.tg.sondeos():
            self.assertEqual(s["allowed_updates"], ["message"])

    def test_de_punta_a_punta_una_sesion_de_foco_con_su_aviso(self):
        self.arrancar()
        self.tg.escribir(CHAT, "/foco 1 informe")
        self.assertTrue(esperar(lambda: len(self.tg.enviados) >= 1, 10))
        self.reloj.avanzar(minutes=1, seconds=1)
        self.assertTrue(esperar(lambda: len(self.tg.enviados) >= 2, 10))
        self.mas_consultas()
        self.assertEqual(self.tg.textos(), [
            "Sesión de foco en marcha: 1 min · «informe». Termina a las 10:01. Te aviso aquí cuando acabe.",
            "Sesión de foco terminada: «informe», 1 min. Ya cuenta en tu historial y en la puntuación."])
        s, = self.foco()["hist"]
        self.assertEqual((s["origen"], s["chat"], s["avisado"]), ("telegram", CHAT, True))

    def test_con_una_sesion_en_marcha_la_consulta_se_acorta_para_avisar_a_tiempo(self):
        self.bot.atender(CHAT, "/foco 25")
        self.reloj.avanzar(minutes=24, seconds=45)
        self.arrancar()
        self.mas_consultas()
        self.assertEqual({s["timeout"] for s in self.tg.sondeos()[1:]}, {16})

    def test_sin_sesion_la_consulta_espera_los_30_segundos(self):
        self.arrancar()
        self.mas_consultas()
        self.assertEqual({s["timeout"] for s in self.tg.sondeos()[1:]}, {30})

    def test_parar_acaba_el_hilo_y_no_deja_mas_peticiones(self):
        self.arrancar()
        self.assertTrue(self.bot.parar())
        self.assertFalse(self.bot._hilo.is_alive())
        n = len(self.tg.api.peticiones)
        time.sleep(0.15)
        self.assertEqual(len(self.tg.api.peticiones), n)
        self.assertTrue(self.bot.parar())

    def test_parar_sin_haber_arrancado_no_hace_nada(self):
        self.assertTrue(self.bot.parar())

    def test_si_esta_en_medio_de_una_consulta_larga_acaba_solo_y_en_silencio(self):
        def lenta(p):
            if p["cuerpo"].get("offset") != -1:
                time.sleep(0.4)
                return 500, {"ok": False, "description": "Internal"}
        self.tg.sondeo_propio = lenta
        self.arrancar()
        self.assertFalse(self.bot.parar(0.05))
        self.assertTrue(esperar(lambda: not self.bot._hilo.is_alive(), 10))
        self.assertEqual(self.salida, [])


class TestFallos(Base):
    def test_si_telegram_falla_lo_dice_una_vez_y_avisa_al_recuperarse(self):
        n = []

        def sondeo(p):
            n.append(1)
            if len(n) <= 4:
                return 500, {"ok": False, "description": "Internal Server Error"}
        self.tg.sondeo_propio = sondeo
        self.arrancar()
        self.assertTrue(esperar(lambda: "Telegram: conexión recuperada." in self.salida, 10))
        self.assertEqual(self.salida, ["Telegram: responde con el error 500 (Internal Server Error). Lo reintento solo.",
                                       "Telegram: conexión recuperada."])

    def test_sin_conexion_lo_dice_una_sola_vez_aunque_siga_reintentando(self):
        with mock.patch.object(telegram.urllib.request, "urlopen", side_effect=urllib.error.URLError("sin red")) as abrir:
            self.bot.iniciar()
            self.assertTrue(esperar(lambda: abrir.call_count >= 5, 10))
            self.bot.parar()
        self.assertEqual(self.salida, ["Telegram: sin conexión. Lo reintento solo."])

    def test_otros_errores_de_red_tambien_son_sin_conexion(self):
        for error in (OSError("reset"), TimeoutError("lento"), http.client.RemoteDisconnected("cerró"), http.client.IncompleteRead(b""),
                      ValueError("unknown url type")):
            with self.subTest(error=type(error).__name__), mock.patch.object(telegram.urllib.request, "urlopen", side_effect=error):
                with self.assertRaises(telegram.ErrorTelegram) as c:
                    self.bot._llamar("getUpdates", {}, 5)
            self.assertEqual((str(c.exception), c.exception.codigo, c.exception.fatal), ("sin conexión", None, False))

    def test_si_falla_el_certificado_lo_explica(self):
        fallo = urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed"))
        for error in (fallo, ssl.SSLError("fallo a mitad")):
            with self.subTest(error=type(error).__name__), mock.patch.object(telegram.urllib.request, "urlopen", side_effect=error):
                with self.assertRaises(telegram.ErrorTelegram) as c:
                    self.bot._llamar("getUpdates", {}, 5)
            self.assertIn("certificado", str(c.exception))
            self.assertIn("Install Certificates.command", str(c.exception))

    def test_el_token_no_sale_en_la_consola_ni_cuando_telegram_lo_repite(self):
        self.tg.sondeo_propio = lambda p: (502, {"ok": False, "description": "Bad gateway para bot%s y %s" % (TOKEN, SECRETO)})
        self.arrancar()
        self.mas_consultas()
        self.bot.parar()
        self.assertEqual(self.salida, ["Telegram: responde con el error 502 (Bad gateway para bot*** y ***). Lo reintento solo."])

    def test_un_error_inesperado_no_cuenta_su_detalle_y_se_reintenta(self):
        with mock.patch.object(self.bot, "_sondear", side_effect=RuntimeError(TOKEN)) as sondear:
            self.bot._saltado = True
            self.bot.iniciar()
            self.assertTrue(esperar(lambda: sondear.call_count >= 3, 10))
            self.bot.parar()
        self.assertEqual(self.salida, ["Telegram: error interno (RuntimeError). Lo reintento solo."])

    def test_un_401_para_el_bot_para_siempre(self):
        self.tg.sondeo_propio = lambda p: (401, {"ok": False, "description": "Unauthorized"})
        self.bot.iniciar()
        self.assertTrue(esperar(lambda: not self.bot._hilo.is_alive(), 10))
        self.assertEqual(self.salida, ["Telegram: responde con el error 401 (Unauthorized). El bot se queda parado; revisa el token y reinicia."])
        self.assertEqual(len(self.tg.sondeos()), 1)

    def test_un_token_que_telegram_no_conoce_tambien_para_el_bot(self):
        bot, salida = self.nuevo_bot(token="999:MALO")
        bot.iniciar()
        self.assertTrue(esperar(lambda: not bot._hilo.is_alive(), 10))
        self.assertEqual(salida, ["Telegram: responde con el error 404. El bot se queda parado; revisa el token y reinicia."])

    def test_un_409_sugiere_otra_copia_y_se_sigue_intentando(self):
        n = []

        def sondeo(p):
            n.append(1)
            if len(n) <= 2:
                return 409, {"ok": False, "description": "Conflict: terminated by other getUpdates request"}
        self.tg.sondeo_propio = sondeo
        self.arrancar()
        self.assertTrue(esperar(lambda: len(self.salida) >= 2, 10))
        self.assertIn("responde con el error 409 (Conflict: terminated by other getUpdates request); puede que haya otra copia "
                      "de Madre CG usando este mismo bot. Lo reintento solo.", self.salida[0])
        self.assertEqual(self.salida[1], "Telegram: conexión recuperada.")

    def test_un_429_espera_lo_que_pide_telegram(self):
        marcas = []

        def sondeo(p):
            marcas.append(time.monotonic())
            if len(marcas) == 1:
                return 429, {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 0.4}}
        self.tg.sondeo_propio = sondeo
        self.arrancar()
        self.assertTrue(esperar(lambda: len(marcas) >= 2, 10))
        self.assertGreaterEqual(marcas[1] - marcas[0], 0.35)

    def test_una_respuesta_que_no_es_una_lista_se_trata_como_un_fallo(self):
        n = []

        def sondeo(p):
            n.append(1)
            if len(n) <= 2:
                return {"ok": True, "result": "no es una lista"}
        self.tg.sondeo_propio = sondeo
        self.arrancar()
        self.assertTrue(esperar(lambda: len(self.salida) >= 2, 10))
        self.mas_consultas()                      # ya recuperado: no vuelven a salir ni el fallo ni el aviso
        self.assertEqual(self.salida, ["Telegram: respuesta inesperada. Lo reintento solo.", "Telegram: conexión recuperada."])

    def test_el_cuerpo_de_un_error_http_se_cierra(self):
        cierres = []

        class Cerrable(urllib.error.HTTPError):
            def close(self):
                cierres.append(self.code)
                super().close()

        fallo = Cerrable("http://telegram.invalido/", 500, "Internal", {}, io.BytesIO(b'{"ok": false}'))
        with mock.patch.object(telegram.urllib.request, "urlopen", side_effect=fallo), self.assertRaises(telegram.ErrorTelegram):
            self.bot._llamar("getUpdates", {}, 5)
        self.assertEqual(cierres, [500])

    def test_una_respuesta_demasiado_grande_se_rechaza(self):
        self.tg.sondeo_propio = lambda p: {"ok": True, "result": [], "relleno": "y" * 200}
        with mock.patch.object(telegram, "MAX_RESPUESTA", 100), self.assertRaises(telegram.ErrorTelegram) as c:
            self.bot._llamar("getUpdates", {}, 5)
        self.assertEqual((str(c.exception), c.exception.codigo), ("respuesta demasiado grande", 200))


class TestLlamar(Base):
    def llamar(self, respuesta):
        self.tg.sondeo_propio = lambda p: respuesta
        return self.bot._llamar("getUpdates", {}, 5)

    def test_devuelve_el_resultado_cuando_telegram_dice_ok(self):
        self.assertEqual(self.llamar({"ok": True, "result": [1, 2]}), [1, 2])

    def test_lo_demas_es_un_error_aunque_el_codigo_sea_200(self):
        for respuesta in ({"ok": False}, {"ok": "true", "result": []}, {"result": []}, [], "texto", 5, None):
            with self.subTest(respuesta=respuesta):
                with self.assertRaises(telegram.ErrorTelegram) as c:
                    self.llamar((200, respuesta))
                self.assertEqual((str(c.exception), c.exception.codigo), ("responde con el error 200", 200))

    def test_el_cuerpo_va_en_json_con_el_token_en_la_ruta(self):
        self.llamar({"ok": True, "result": []})
        p, = self.tg.api.peticiones
        self.assertEqual((p["metodo"], p["ruta"], p["cuerpo"]), ("POST", self.tg.ruta_sondeo, {}))


class TestError(Base):
    def error(self, codigo, r):
        return self.bot._error(codigo, r)

    def test_retry_after_se_respeta_con_tope(self):
        for pedido, esperado in ((7, 7), (0.4, 0.4), (99999, telegram.MAX_ESPERA), (-4, 0), (True, 0), ("7", 0), (None, 0)):
            with self.subTest(pedido=pedido):
                self.assertEqual(self.error(429, {"parameters": {"retry_after": pedido}}).espera, esperado)
        for r in ({}, {"parameters": "x"}, {"parameters": None}):
            self.assertEqual(self.error(429, r).espera, 0)

    def test_solo_el_401_y_el_404_son_fatales(self):
        for codigo in (400, 401, 403, 404, 409, 429, 500, 502):
            with self.subTest(codigo=codigo):
                self.assertEqual(self.error(codigo, {}).fatal, codigo in (401, 404))

    def test_el_texto_lleva_el_detalle_recortado_y_sin_el_token(self):
        self.assertEqual(str(self.error(500, {})), "responde con el error 500")
        self.assertEqual(str(self.error(500, {"description": 5})), "responde con el error 500")
        self.assertEqual(str(self.error(500, {"description": "x" * 500})), "responde con el error 500 (%s)" % ("x" * 120))
        self.assertEqual(str(self.error(500, {"description": "mal %s" % TOKEN})), "responde con el error 500 (mal ***)")


class TestDescribir(unittest.TestCase):
    """La línea de Telegram de --diagnostico: qué está activado y si hay token, sin enseñarlo nunca."""

    def contexto(self, **conf):
        t = {"activo": True, "chat_ids": [CHAT]}
        t.update(conf)
        return contexto_vacio(self, telegram=t)

    def test_por_defecto_esta_desactivado(self):
        self.assertEqual(telegram.describir(contexto_vacio(self), {ENV_TELEGRAM: TOKEN}), "desactivado")
        for activo in (False, None, "true", 1):
            self.assertEqual(telegram.describir(self.contexto(activo=activo), {ENV_TELEGRAM: TOKEN}), "desactivado")

    def test_en_la_demo_no_se_activa(self):
        ctx = contexto_demo(self)
        ctx.conf["telegram"] = {"activo": True, "chat_ids": [CHAT]}
        self.assertEqual(telegram.describir(ctx, {ENV_TELEGRAM: TOKEN}), "no se activa en la demostración")

    def test_activado_con_token_dice_cuantos_chats_y_no_enseña_el_token(self):
        for chats, esperado in (([CHAT], "chat autorizado"), ([CHAT, OTRO], "chats autorizados")):
            linea = telegram.describir(self.contexto(chat_ids=chats), {ENV_TELEGRAM: TOKEN})
            self.assertEqual(linea, "activado · %d %s · token encontrado" % (len(chats), esperado))
            self.assertNotIn(TOKEN, linea)
            self.assertNotIn(SECRETO, linea)

    def test_sin_chats_lo_dice(self):
        self.assertEqual(telegram.describir(self.contexto(chat_ids=[]), {ENV_TELEGRAM: TOKEN}),
                         "activado · sin chats autorizados · token encontrado")

    def test_sin_token_o_con_un_token_raro_avisa(self):
        linea = telegram.describir(self.contexto(), {})
        self.assertEqual(linea, "activado · 1 chat autorizado · FALTA EL TOKEN (archivo .telegram_token o variable "
                                "MOTHER_HQ_TELEGRAM_TOKEN)")
        linea = telegram.describir(self.contexto(), {ENV_TELEGRAM: "esto-no-es-un-token"})
        self.assertEqual(linea, "activado · 1 chat autorizado · EL TOKEN NO TIENE EL FORMATO ESPERADO")
        self.assertNotIn("esto-no-es-un-token", linea)

    def test_el_token_del_archivo_tambien_se_encuentra(self):
        ctx = self.contexto()
        escribir(ctx.aqui, ".telegram_token", TOKEN + "\n")
        self.assertEqual(telegram.describir(ctx, {}), "activado · 1 chat autorizado · token encontrado")


class TestArrancar(unittest.TestCase):
    def setUp(self):
        self.tg = TelegramFalso(self)
        self.salida = []

    def tearDown(self):
        for linea in self.salida:
            self.assertNotIn(TOKEN, linea)
            self.assertNotIn(SECRETO, linea)

    def contexto(self, **conf):
        t = {"activo": True, "chat_ids": [CHAT]}
        t.update(conf)
        return contexto_vacio(self, telegram=t)

    def arrancar(self, ctx, entorno=None):
        bot = telegram.arrancar(ctx, salida=self.salida.append, entorno={ENV_TELEGRAM: TOKEN} if entorno is None else entorno,
                                api=self.tg.url, pausa=0.02, esperas=(0.02,))
        if bot is not None:
            self.addCleanup(bot.parar)
        return bot

    def sin_peticiones(self):
        time.sleep(0.25)
        self.assertEqual(self.tg.api.peticiones, [])

    def test_si_no_esta_activado_no_hace_nada_ni_llama_a_telegram(self):
        for activo in (False, None, "true", "si", 1, 0, [], {}, [True]):
            with self.subTest(activo=activo):
                self.assertIsNone(self.arrancar(self.contexto(activo=activo)))
        self.assertIsNone(self.arrancar(contexto_vacio(self)))                     # la configuración por defecto
        for conf in ("roto", None, 5, []):
            ctx = contexto_vacio(self)
            ctx.conf["telegram"] = conf
            self.assertIsNone(self.arrancar(ctx))
        del ctx.conf["telegram"]
        self.assertIsNone(self.arrancar(ctx))
        self.assertEqual(self.salida, [])
        self.sin_peticiones()

    def test_en_la_demo_no_se_activa_aunque_se_pida(self):
        ctx = contexto_demo(self)
        ctx.conf["telegram"] = {"activo": True, "chat_ids": [CHAT]}
        self.assertIsNone(self.arrancar(ctx))
        self.assertEqual(self.salida, ["Telegram: en la demostración el bot no se activa."])
        self.sin_peticiones()

    def test_sin_token_avisa_y_el_panel_sigue(self):
        self.assertIsNone(self.arrancar(self.contexto(), entorno={}))
        self.assertEqual(self.salida, ["Telegram: está activado pero falta el token (archivo .telegram_token o variable "
                                       "MOTHER_HQ_TELEGRAM_TOKEN). El panel sigue sin el bot."])
        self.sin_peticiones()

    def test_un_token_mal_formado_avisa_sin_repetirlo(self):
        for token in ("no-es-un-token", "123456", "123456:", ":ABC", "abc:def", "123456:con espacios", "1:a/b"):
            with self.subTest(token=token):
                del self.salida[:]
                self.assertIsNone(self.arrancar(self.contexto(), entorno={ENV_TELEGRAM: token}))
                self.assertEqual(self.salida, ["Telegram: el token no tiene el formato esperado (como 123456:ABC…). "
                                               "El panel sigue sin el bot."])
        self.sin_peticiones()

    def test_arranca_con_el_token_del_entorno(self):
        bot = self.arrancar(self.contexto())
        self.assertEqual(self.salida, ["Telegram: bot activado (1 chat autorizado)."])
        self.assertTrue(esperar(lambda: self.tg.sondeos(), 10))
        self.assertEqual(self.tg.sondeos()[0]["offset"], -1)
        self.assertEqual((bot._hilo.name, bot._hilo.daemon), ("telegram", True))

    def test_arranca_con_el_token_del_archivo(self):
        ctx = self.contexto()
        escribir(ctx.aqui, ".telegram_token", TOKEN + "\n")
        self.assertIsNotNone(self.arrancar(ctx, entorno={}))
        self.assertTrue(esperar(lambda: self.tg.sondeos(), 10))

    def test_cuenta_los_chats_autorizados(self):
        self.arrancar(self.contexto(chat_ids=[CHAT, OTRO]))
        self.assertEqual(self.salida, ["Telegram: bot activado (2 chats autorizados)."])

    def test_sin_chats_explica_como_emparejarlo_y_sigue_en_marcha(self):
        bot = self.arrancar(self.contexto(chat_ids=[]))
        self.assertEqual(len(self.salida), 1)
        for trozo in ("bot activado, pero sin chats autorizados", "no contestará a nadie", "telegram.chat_ids", "mother_hq.local.json"):
            self.assertIn(trozo, self.salida[0])
        self.assertTrue(bot._hilo.is_alive())

    def test_un_error_al_crear_el_bot_no_tumba_nada_ni_cuenta_el_detalle(self):
        with mock.patch.object(telegram, "Bot", side_effect=RuntimeError("detalle-secreto")):
            self.assertIsNone(self.arrancar(self.contexto()))
        self.assertEqual(self.salida, ["Telegram: no he podido arrancar el bot (RuntimeError). El panel sigue sin él."])


if __name__ == "__main__":
    unittest.main()
