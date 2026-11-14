import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.Adaptadores.ObsAdaptador import ObsAdaptador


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


if __name__ == "__main__":
    unittest.main()
