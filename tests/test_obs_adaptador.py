import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.Adaptadores.ObsAdaptador import ObsAdaptador
from src.entidades.SystemInfo import NivelError


def crear_adaptador(cliente):
    adaptador = ObsAdaptador.__new__(ObsAdaptador)
    adaptador._ObsAdaptador__registroBitacora = Mock()
    adaptador._ObsAdaptador__configuraciones = {}
    adaptador._ObsAdaptador__clientes = {1: cliente}
    return adaptador


class ObsAdaptadorIniciarTest(unittest.TestCase):
    def test_transmision_ya_activa_se_considera_exitosa(self):
        cliente = Mock()
        cliente.get_stream_status.return_value = SimpleNamespace(output_active=True)
        adaptador = crear_adaptador(cliente)

        self.assertTrue(adaptador.iniciar(1))

        cliente.start_stream.assert_not_called()
        adaptador._ObsAdaptador__registroBitacora.registrar.assert_not_called()

    def test_error_al_iniciar_se_acepta_si_ya_quedo_transmitiendo(self):
        cliente = Mock()
        cliente.get_stream_status.side_effect = [
            SimpleNamespace(output_active=False),
            SimpleNamespace(output_active=True),
        ]
        cliente.start_stream.side_effect = RuntimeError("500: stream already active")
        adaptador = crear_adaptador(cliente)

        self.assertTrue(adaptador.iniciar(1))

        self.assertEqual(cliente.get_stream_status.call_count, 2)
        adaptador._ObsAdaptador__registroBitacora.registrar.assert_not_called()

    def test_error_real_al_iniciar_sigue_fallando(self):
        cliente = Mock()
        cliente.get_stream_status.side_effect = [
            SimpleNamespace(output_active=False),
            SimpleNamespace(output_active=False),
        ]
        cliente.start_stream.side_effect = RuntimeError("OBS no responde")
        adaptador = crear_adaptador(cliente)

        self.assertFalse(adaptador.iniciar(1))

        adaptador._ObsAdaptador__registroBitacora.registrar.assert_called_once()


class ObsAdaptadorDescubrimientoTest(unittest.TestCase):
    @patch(
        "src.Adaptadores.ObsAdaptador.obs.ReqClient",
        side_effect=PermissionError("autenticación OBS rechazada"),
    )
    def test_auth_rechazada_no_se_propaga_si_bitacora_cae(self, crear_cliente):
        adaptador = crear_adaptador(Mock())
        bitacora = adaptador._ObsAdaptador__registroBitacora
        bitacora.registrar.side_effect = ConnectionError("Bitácora caída")

        resultado = adaptador._ObsAdaptador__identificarBox(
            "192.168.1.20",
            4455,
            None,
        )

        self.assertIsNone(resultado)
        crear_cliente.assert_called_once_with(
            host="192.168.1.20",
            port=4455,
            password=None,
            timeout=3,
        )
        bitacora.registrar.assert_called_once()
        error = bitacora.registrar.call_args.args[0]
        self.assertEqual(error.nivel, NivelError.ADVERTENCIA)


if __name__ == "__main__":
    unittest.main()
