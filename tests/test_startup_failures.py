import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch

import main as aplicacion
from src.Dominio.orquestador import Orquestador


class FallosArranqueTest(unittest.TestCase):
    def test_error_de_configuracion_se_reporta_y_devuelve_codigo_no_cero(self):
        with patch("main.load_dotenv"), \
             patch("main.validarDotEnv", side_effect=ValueError("MEDIAMTX_PATH")), \
             patch("main.Orquestador") as crear_orquestador, \
             patch("main.Debug.info") as registrar_error:
            resultado = aplicacion.main()

        self.assertEqual(resultado, 1)
        crear_orquestador.assert_not_called()
        registrar_error.assert_called_once()
        self.assertIn("MEDIAMTX_PATH", registrar_error.call_args.args[1])
        self.assertFalse(registrar_error.call_args.kwargs["onlyOnVerbose"])

    def test_error_del_orquestador_no_provoca_un_error_al_reportarse(self):
        with patch("main.load_dotenv"), \
             patch("main.validarDotEnv"), \
             patch("main.Orquestador", side_effect=RuntimeError("fallo de inicio")), \
             patch("main.Debug.info") as registrar_error:
            resultado = aplicacion.main()

        self.assertEqual(resultado, 1)
        registrar_error.assert_called_once()
        self.assertEqual(registrar_error.call_args.args[2], aplicacion.Debug.error())

    def test_fallo_de_mediamtx_se_propaga_en_vez_de_terminar_silenciosamente(self):
        mediamtx = Mock()
        mediamtx.iniciarMediaMTX.side_effect = RuntimeError("MEDIAMTX_PATH invalido")

        with self.assertRaisesRegex(RuntimeError, "MEDIAMTX_PATH invalido"):
            Orquestador(
                boxs_controlados=[],
                adaptador_clinico=Mock(),
                adaptador_operativo=Mock(),
                bitacora=Mock(),
                gestor_procesos=Mock(),
                mediamtx=mediamtx,
            )

    def test_401_no_reintenta_escribir_bitacora_y_usa_horario_respaldo(self):
        error = RuntimeError("401 Unauthorized")
        error.response = SimpleNamespace(status_code=401)
        adaptador_operativo = Mock()
        adaptador_operativo.obtenerHorario.side_effect = error
        bitacora = Mock()
        orquestador = Orquestador(
            boxs_controlados=[],
            adaptador_clinico=Mock(),
            adaptador_operativo=adaptador_operativo,
            bitacora=bitacora,
            gestor_procesos=Mock(),
            mediamtx=Mock(),
        )

        orquestador._Orquestador__configurar_horario_operacion()

        bitacora.registrar.assert_not_called()
        self.assertEqual(
            orquestador._Orquestador__fin_operaciones
            - orquestador._Orquestador__inicio_operaciones,
            timedelta(hours=13),
        )


if __name__ == "__main__":
    unittest.main()
