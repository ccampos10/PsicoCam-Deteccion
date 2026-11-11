import unittest
from datetime import datetime
from unittest.mock import Mock, patch
import requests

from src.Adaptadores.ClienteAPI import ClienteAPI
from src.Adaptadores.BitacoraAPI import BitacoraAPI
from src.Adaptadores.HorarioOpAPI import HorarioOpAPI
from src.entidades.SystemInfo import SystemInfo, NivelError


def respuesta(estado=200, datos=None):
    res = Mock(status_code=estado)
    res.json.return_value = datos
    if estado >= 400:
        res.raise_for_status.side_effect = requests.HTTPError(str(estado))
    return res


class AdaptadoresAPITest(unittest.TestCase):
    def test_bitacora_conserva_contrato(self):
        cliente = Mock()
        cliente.consultar.return_value = {"id": "registro"}
        evento = SystemInfo("Sin señal", NivelError.ADVERTENCIA, datetime(2026, 11, 11, 10))
        self.assertEqual(BitacoraAPI(cliente).registrar(evento), "registro")
        cliente.consultar.assert_called_once_with("POST", "/api/bitacora", {
            "fecha_hora": "2026-11-11T10:00:00", "usuario": "Sistema",
            "clasificacion": "Advertencia", "accion": "registrar_error",
            "detalle": "Sin señal", "alerta": None,
        })

    def test_evento_vacio_no_envia(self):
        cliente = Mock()
        with self.assertRaises(ValueError):
            BitacoraAPI(cliente).registrar(None)
        cliente.consultar.assert_not_called()

    def test_horario_diurno_y_nocturno(self):
        cliente = Mock()
        for inicio, fin, ahora, esperado in [
            ("08:00", "22:00", datetime(2026, 11, 11, 10), (11, 11)),
            ("22:00", "06:00", datetime(2026, 11, 11, 23), (11, 12)),
            ("22:00", "06:00", datetime(2026, 11, 11, 2), (10, 11)),
        ]:
            cliente.consultar.return_value = {"horaOperacion": {"hora_inicio": inicio, "hora_termino": fin}}
            a, b = HorarioOpAPI(cliente, reloj=lambda: ahora).obtenerHorario()
            self.assertEqual((a.day, b.day), esperado)
            self.assertEqual(a.strftime("%H:%M"), inicio)
            self.assertEqual(b.strftime("%H:%M"), fin)
        cliente.consultar.assert_called_with("GET", "/api/configuracion")

    def test_horario_invalido(self):
        cliente = Mock()
        for datos in [None, {}, {"horaOperacion": {"hora_inicio": "25:00", "hora_termino": "22:00"}}]:
            cliente.consultar.return_value = datos
            with self.assertRaises(ValueError):
                HorarioOpAPI(cliente).obtenerHorario()

    @patch.dict("os.environ", {"API_URL": "https://demo.test/", "API_CORREO": "demo@test.cl", "API_PASSWORD": "prueba"})
    def test_login_y_renovacion_solo_una_vez(self):
        sesion = Mock()
        sesion.request.side_effect = [respuesta(), respuesta(401), respuesta(), respuesta(datos={"id": "ok"})]
        self.assertEqual(ClienteAPI(sesion).consultar("POST", "/api/bitacora", {}), {"id": "ok"})
        self.assertEqual([c.args[1] for c in sesion.request.call_args_list], [
            "https://demo.test/api/login", "https://demo.test/api/bitacora",
            "https://demo.test/api/login", "https://demo.test/api/bitacora"])

    @patch.dict("os.environ", {"API_URL": "https://demo.test", "API_CORREO": "demo@test.cl", "API_PASSWORD": "prueba"})
    def test_no_repite_post_timeout_o_error_servidor(self):
        for fallo in [requests.Timeout(), respuesta(500), respuesta(403)]:
            sesion = Mock()
            sesion.request.side_effect = [respuesta(), fallo]
            with self.assertRaises(requests.RequestException):
                ClienteAPI(sesion).consultar("POST", "/api/bitacora", {})
            self.assertEqual(sesion.request.call_count, 2)
