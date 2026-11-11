import unittest
from unittest.mock import MagicMock
from src.Adaptadores.ConfiguracionesAPI import ConfiguracionesAPI
from src.Interfaces.IConfiguracion import IConfiguracion


class TestConfiguracionesAPI(unittest.TestCase):
    def setUp(self):
        self.mock_sesion = MagicMock()
        self.mock_res_login = MagicMock()
        self.mock_res_login.status_code = 200
        self.mock_res_login.raise_for_status.return_value = None

        self.datos_config_ejemplo = {
            "horaOperacion": {
                "hora_inicio": "08:00",
                "hora_termino": "18:00"
            },
            "contactoRespaldo": "contacto_respaldo@psicocam.cl",
            "notificacionesCorreo": {
                "_id": "673294827abc",
                "incluirAdministradores": True,
                "modo": "solo_supervisor"
            }
        }

    def test_implementa_interfaz(self):
        adaptador = ConfiguracionesAPI(
            correo="admin@psicocam.cl",
            password="pass",
            urlBase="http://localhost:3000",
            sesion=self.mock_sesion
        )
        self.assertIsInstance(adaptador, IConfiguracion)

    def test_obtener_modo_exitoso(self):
        mock_res_config = MagicMock()
        mock_res_config.status_code = 200
        mock_res_config.raise_for_status.return_value = None
        mock_res_config.json.return_value = self.datos_config_ejemplo

        self.mock_sesion.request.side_effect = [self.mock_res_login, mock_res_config]

        adaptador = ConfiguracionesAPI(
            correo="admin@psicocam.cl",
            password="pass",
            urlBase="http://localhost:3000",
            sesion=self.mock_sesion
        )

        modo = adaptador.obtenerModo()
        self.assertEqual(modo, "solo_supervisor")
        self.assertEqual(self.mock_sesion.request.call_count, 2)

    def test_incluir_administradores_exitoso(self):
        mock_res_config = MagicMock()
        mock_res_config.status_code = 200
        mock_res_config.raise_for_status.return_value = None
        mock_res_config.json.return_value = self.datos_config_ejemplo

        self.mock_sesion.request.side_effect = [self.mock_res_login, mock_res_config]

        adaptador = ConfiguracionesAPI(
            correo="admin@psicocam.cl",
            password="pass",
            urlBase="http://localhost:3000",
            sesion=self.mock_sesion
        )

        self.assertTrue(adaptador.incluirAdministradores())

    def test_obtener_correo_respaldo_exitoso(self):
        mock_res_config = MagicMock()
        mock_res_config.status_code = 200
        mock_res_config.raise_for_status.return_value = None
        mock_res_config.json.return_value = self.datos_config_ejemplo

        self.mock_sesion.request.side_effect = [self.mock_res_login, mock_res_config]

        adaptador = ConfiguracionesAPI(
            correo="admin@psicocam.cl",
            password="pass",
            urlBase="http://localhost:3000",
            sesion=self.mock_sesion
        )

        correo = adaptador.obtenerCorreoRespaldo()
        self.assertEqual(correo, "contacto_respaldo@psicocam.cl")

    def test_error_login_rechazado(self):
        mock_res_error = MagicMock()
        mock_res_error.raise_for_status.side_effect = Exception("401 Unauthorized")
        self.mock_sesion.request.return_value = mock_res_error

        adaptador = ConfiguracionesAPI(
            correo="admin@psicocam.cl",
            password="wrong",
            urlBase="http://localhost:3000",
            sesion=self.mock_sesion
        )

        with self.assertRaises(Exception) as contexto:
            adaptador.obtenerModo()
        self.assertIn("Las credenciales son rechazadas", str(contexto.exception))


if __name__ == "__main__":
    unittest.main()