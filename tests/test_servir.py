"""Ciclo de vida del servidor: arranque, puerto ocupado, reinicio, apagado por inactividad, Ctrl+C, servicios auxiliares
(el bot de Telegram) y apagar_anterior."""
import socket
import threading
import unittest
import urllib.request
from unittest import mock

from mother_hq import servidor
from mother_hq.config import HOST

from .ayuda import ServidorPrueba, contexto_demo, esperar


def puerto_libre():
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def escucha(puerto):
    try:
        socket.create_connection((HOST, puerto), timeout=0.3).close()
        return True
    except OSError:
        return False


def pedir(puerto, ruta, cuerpo=None):
    req = urllib.request.Request("http://%s:%d%s" % (HOST, puerto, ruta), data=cuerpo,
                                 method="GET" if cuerpo is None else "POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.status, r.read()


class Instancia:
    """servir() en un hilo. Se apaga sola al terminar la prueba. Los argumentos de servir() van en **kw."""

    def __init__(self, test, ctx, escucha_en=None, esperar_a_que_escuche=True, **kw):
        kw.setdefault("puerto", puerto_libre())
        kw.setdefault("abrir", False)
        kw.setdefault("siempre", True)
        self.puerto = escucha_en or kw["puerto"]
        self.resultado = []
        self.hilo = threading.Thread(target=lambda: self.resultado.append(servidor.servir(ctx, **kw)), daemon=True)
        self.hilo.start()
        test.addCleanup(self.apagar)
        if esperar_a_que_escuche and not esperar(lambda: escucha(self.puerto), 10):
            raise AssertionError("el servidor no ha llegado a escuchar")

    def apagar(self):
        if self.hilo.is_alive():
            try:
                pedir(self.puerto, "/api/apagar", b"{}")
            except OSError:
                pass
            self.hilo.join(10)

    def terminada(self, segundos=10):
        self.hilo.join(segundos)
        return not self.hilo.is_alive()


class Servicio:
    """Un servicio de mentira para servir(): cuenta las veces que lo paran."""

    def __init__(self):
        self.paradas = 0

    def parar(self):
        self.paradas += 1


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_demo(self)
        for parche in (mock.patch.object(servidor, "print", create=True), mock.patch.object(servidor.webbrowser, "open")):
            self.addCleanup(parche.stop)
            valor = parche.start()
            if parche.attribute == "print":
                self.imprimido = valor
            else:
                self.navegador = valor

    def mensajes(self):
        return [c.args[0] for c in self.imprimido.call_args_list]

    def url(self, puerto):
        return "http://%s:%d/" % (HOST, puerto)


class TestServir(Base):
    def test_arranca_sirve_y_se_apaga(self):
        i = Instancia(self, self.ctx)
        self.assertEqual(pedir(i.puerto, "/api/diagnostico")[0], 200)
        self.assertEqual(pedir(i.puerto, "/api/apagar", b"{}"), (200, b'{"ok": true}'))
        self.assertTrue(i.terminada())
        self.assertEqual(i.resultado, [0])
        self.assertFalse(escucha(i.puerto))
        self.assertIn("Madre CG en %s  (Ctrl+C para parar)" % self.url(i.puerto), self.mensajes())
        self.navegador.assert_not_called()

    def test_abre_el_navegador_una_vez_arrancado(self):
        i = Instancia(self, self.ctx, abrir=True)
        self.assertTrue(esperar(lambda: self.navegador.called, 5))
        self.navegador.assert_called_once_with(self.url(i.puerto))

    def test_el_puerto_sale_de_la_configuracion_y_el_argumento_lo_sustituye(self):
        configurado, pedido = puerto_libre(), puerto_libre()
        self.ctx.conf["puerto"] = configurado
        Instancia(self, self.ctx, escucha_en=configurado, puerto=None)
        self.assertEqual(pedir(configurado, "/api/diagnostico")[0], 200)
        Instancia(self, self.ctx, puerto=pedido)
        self.assertEqual(pedir(pedido, "/api/diagnostico")[0], 200)

    def test_puerto_ocupado_no_arranca_otro_servidor(self):
        with socket.socket() as ocupante:
            ocupante.bind((HOST, 0))
            ocupante.listen(5)
            puerto = ocupante.getsockname()[1]
            r = servidor.servir(self.ctx, abrir=False, siempre=True, puerto=puerto)
        self.assertEqual(r, 0)
        self.assertEqual(self.mensajes(), ["El puerto %d ya está en uso (¿Madre CG ya está en marcha?)." % puerto])
        self.navegador.assert_not_called()

    def test_puerto_ocupado_abre_la_pagina_del_que_ya_esta_en_marcha(self):
        with socket.socket() as ocupante:
            ocupante.bind((HOST, 0))
            ocupante.listen(5)
            puerto = ocupante.getsockname()[1]
            self.assertEqual(servidor.servir(self.ctx, abrir=True, siempre=True, puerto=puerto), 0)
        self.navegador.assert_called_once_with(self.url(puerto))

    def test_reiniciar_cierra_el_servidor_anterior_y_arranca_otro(self):
        viejo = Instancia(self, self.ctx)
        nuevo = Instancia(self, self.ctx, esperar_a_que_escuche=False, puerto=viejo.puerto, reiniciar=True)
        self.assertTrue(viejo.terminada(15))
        self.assertEqual(viejo.resultado, [0])
        arrancados = lambda: [m for m in self.mensajes() if m.startswith("Madre CG en")]
        self.assertTrue(esperar(lambda: len(arrancados()) == 2, 15))
        self.assertEqual(pedir(nuevo.puerto, "/api/diagnostico")[0], 200)
        self.assertTrue(nuevo.hilo.is_alive())

    def test_se_apaga_solo_por_inactividad(self):
        with mock.patch.object(servidor, "MINUTOS_INACTIVO", 0):
            i = Instancia(self, self.ctx, esperar_a_que_escuche=False, siempre=False)
            self.assertTrue(i.terminada())
        self.assertEqual(i.resultado, [0])

    def test_siempre_no_se_apaga_por_inactividad(self):
        with mock.patch.object(servidor, "MINUTOS_INACTIVO", 0):
            i = Instancia(self, self.ctx, siempre=True)
            self.assertIsNone(esperar(lambda: not i.hilo.is_alive(), 1.0))
        self.assertEqual(pedir(i.puerto, "/api/diagnostico")[0], 200)

    def test_cada_peticion_renueva_la_marca_de_actividad(self):
        s = ServidorPrueba(self, self.ctx)
        antes = s.servidor.ultimo
        self.assertEqual(s.get("/api/diagnostico").codigo, 200)
        despues_de_get = s.servidor.ultimo
        self.assertEqual(s.post("/api/compilar/cancelar").codigo, 400)
        self.assertGreater(despues_de_get, antes)
        self.assertGreater(s.servidor.ultimo, despues_de_get)

    def test_el_servicio_arranca_con_el_puerto_ya_tomado_y_se_para_al_cerrar(self):
        servicio = Servicio()
        arrancar = mock.Mock(return_value=servicio)
        i = Instancia(self, self.ctx, servicio=arrancar)
        arrancar.assert_called_once_with()
        self.assertEqual(servicio.paradas, 0)
        self.assertEqual(pedir(i.puerto, "/api/apagar", b"{}"), (200, b'{"ok": true}'))
        self.assertTrue(i.terminada())
        self.assertEqual(servicio.paradas, 1)

    def test_con_el_puerto_ocupado_no_se_arranca_el_servicio(self):
        arrancar = mock.Mock()
        with socket.socket() as ocupante:
            ocupante.bind((HOST, 0))
            ocupante.listen(5)
            puerto = ocupante.getsockname()[1]
            self.assertEqual(servidor.servir(self.ctx, abrir=False, siempre=True, puerto=puerto, servicio=arrancar), 0)
        arrancar.assert_not_called()

    def test_con_un_servicio_en_marcha_no_se_apaga_por_inactividad(self):
        with mock.patch.object(servidor, "MINUTOS_INACTIVO", 0):
            i = Instancia(self, self.ctx, siempre=False, servicio=Servicio)
            self.assertIsNone(esperar(lambda: not i.hilo.is_alive(), 1.0))
        self.assertEqual(pedir(i.puerto, "/api/diagnostico")[0], 200)

    def test_si_el_servicio_no_arranca_se_vigila_la_inactividad_como_siempre(self):
        with mock.patch.object(servidor, "MINUTOS_INACTIVO", 0):
            i = Instancia(self, self.ctx, esperar_a_que_escuche=False, siempre=False, servicio=lambda: None)
            self.assertTrue(i.terminada())
        self.assertEqual(i.resultado, [0])

    def test_un_servicio_que_falla_al_arrancar_no_tumba_el_panel(self):
        def falla():
            raise RuntimeError("clave-secreta-123")

        i = Instancia(self, self.ctx, servicio=falla)
        self.assertEqual(pedir(i.puerto, "/api/diagnostico")[0], 200)
        self.assertIn("No he podido arrancar un servicio opcional (RuntimeError). El panel sigue sin él.", self.mensajes())
        self.assertFalse(any("clave-secreta-123" in m for m in self.mensajes()))

    def test_el_servicio_se_para_tambien_con_ctrl_c_y_con_un_error(self):
        for excepcion in (KeyboardInterrupt, RuntimeError):
            with self.subTest(excepcion=excepcion.__name__):
                servicio, falso = Servicio(), self.servidor_falso(excepcion)
                with mock.patch.object(servidor, "Servidor", falso):
                    if excepcion is KeyboardInterrupt:
                        self.assertEqual(servidor.servir(self.ctx, abrir=False, siempre=True, puerto=9, servicio=lambda: servicio), 0)
                    else:
                        with self.assertRaises(RuntimeError):
                            servidor.servir(self.ctx, abrir=False, siempre=True, puerto=9, servicio=lambda: servicio)
                self.assertEqual((servicio.paradas, falso.cerrado), (1, True))

    def test_ctrl_c_cierra_el_servidor_y_sale_bien(self):
        falso = self.servidor_falso(KeyboardInterrupt)
        with mock.patch.object(servidor, "Servidor", falso):
            self.assertEqual(servidor.servir(self.ctx, abrir=False, siempre=True, puerto=9), 0)
        self.assertEqual((falso.direccion, falso.cerrado), ((HOST, 9), True))
        self.assertIn("Madre CG en %s  (Ctrl+C para parar)" % self.url(9), self.mensajes())

    def test_un_error_al_servir_tambien_cierra_el_servidor(self):
        falso = self.servidor_falso(RuntimeError)
        with mock.patch.object(servidor, "Servidor", falso), self.assertRaises(RuntimeError):
            servidor.servir(self.ctx, abrir=False, siempre=True, puerto=9)
        self.assertTrue(falso.cerrado)

    def servidor_falso(self, excepcion):
        class Falso:
            cerrado, direccion = False, None

            def __init__(self, direccion, ctx):
                self.ultimo = 0
                Falso.direccion = direccion

            def serve_forever(self):
                raise excepcion

            def server_close(self):
                Falso.cerrado = True

        return Falso


class TestApagarAnterior(Base):
    def test_sin_nadie_escuchando_el_puerto_ya_esta_libre(self):
        with mock.patch.object(servidor.urllib.request, "urlopen", side_effect=OSError("nadie")):
            self.assertTrue(servidor.apagar_anterior(puerto_libre()))

    def test_cierra_el_servidor_que_esta_en_marcha(self):
        i = Instancia(self, self.ctx)
        self.assertTrue(servidor.apagar_anterior(i.puerto))
        self.assertTrue(i.terminada())
        self.assertEqual(i.resultado, [0])

    def test_si_el_puerto_sigue_ocupado_lo_dice(self):
        with socket.socket() as ocupante:
            ocupante.bind((HOST, 0))
            ocupante.listen(128)
            puerto = ocupante.getsockname()[1]
            with mock.patch.object(servidor.urllib.request, "urlopen", side_effect=OSError("no responde")), \
                    mock.patch.object(servidor, "time"):                  # sin esperas reales
                self.assertFalse(servidor.apagar_anterior(puerto))


if __name__ == "__main__":
    unittest.main()
