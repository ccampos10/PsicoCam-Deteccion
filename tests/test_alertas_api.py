import unittest
from unittest.mock import MagicMock
from datetime import datetime

from src.Adaptadores.AlertasAPI import AlertasAPI
from src.entidades.Alerta import Alerta, CategoriaAlerta, NivelAlerta


class TestAlertasAPI(unittest.TestCase):
    def setUp(self):
        self.alerta_con_fragmento = Alerta(
            fecha=datetime(2026, 11, 10, 15, 30),
            nBox=2,
            categoria=CategoriaAlerta.RS,
            nivel=NivelAlerta.ALTO,
            supervisor="supervisor@test.cl",
            fragmentoConversacion="frase sospechosa detectada",
        )
        self.alerta_sin_fragmento = Alerta(
            fecha=datetime(2026, 11, 10, 15, 30),
            nBox=1,
            categoria=CategoriaAlerta.VD,
            nivel=NivelAlerta.BAJO,
            supervisor="supervisor2@test.cl",
            fragmentoConversacion="",
        )

    def test_registrar_alerta_exitoso(self):
        mock_sesion = MagicMock()
        mock_res_login = MagicMock()
        mock_res_login.raise_for_status.return_value = None

        mock_res_alerta = MagicMock()
        mock_res_alerta.raise_for_status.return_value = None

        mock_sesion.request.side_effect = [mock_res_login, mock_res_alerta]

        adaptador = AlertasAPI(
            correo="api@test.com",
            password="pass",
            urlBase="http://localhost:3000",
            sesion=mock_sesion,
        )

        res = adaptador.registrar(self.alerta_con_fragmento)
        self.assertIsNotNone(res)

        self.assertEqual(mock_sesion.request.call_count, 2)
        login_call = mock_sesion.request.call_args_list[0]
        self.assertEqual(login_call[1]["url"], "http://localhost:3000/api/login")

        alerta_call = mock_sesion.request.call_args_list[1]
        self.assertEqual(alerta_call[1]["url"], "http://localhost:3000/api/alertas")
        payload = alerta_call[1]["json"]
        self.assertEqual(payload["numero_BOX"], 2)
        self.assertEqual(payload["tipo_alerta"], "RS")
        self.assertEqual(payload["nivel_urgencia"], "Rojo")
        self.assertEqual(payload["conversacion"], [
            {"persona": "desconocido", "frase": "frase sospechosa detectada", "detectado": True}
        ])

    def test_registrar_alerta_sin_fragmento(self):
        mock_sesion = MagicMock()
        mock_res = MagicMock()
        mock_res.raise_for_status.return_value = None
        mock_sesion.request.side_effect = [mock_res, mock_res]

        adaptador = AlertasAPI(
            correo="api@test.com",
            password="pass",
            urlBase="http://localhost:3000",
            sesion=mock_sesion,
        )

        adaptador.registrar(self.alerta_sin_fragmento)
        payload = mock_sesion.request.call_args_list[1][1]["json"]
        self.assertEqual(payload["conversacion"], [])
        self.assertEqual(payload["nivel_urgencia"], "Verde")

    def test_error_login_rechazado(self):
        mock_sesion = MagicMock()
        mock_res_error = MagicMock()
        mock_res_error.raise_for_status.side_effect = Exception("401 Unauthorized")
        mock_sesion.request.return_value = mock_res_error

        adaptador = AlertasAPI(
            correo="api@test.com",
            password="wrong",
            urlBase="http://localhost:3000",
            sesion=mock_sesion,
        )

        with self.assertRaises(Exception):
            adaptador.registrar(self.alerta_con_fragmento)


if __name__ == "__main__":
    unittest.main()