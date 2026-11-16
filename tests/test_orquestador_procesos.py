import sys
import unittest
from pathlib import Path
from datetime import datetime, timedelta
from unittest.mock import MagicMock, call, patch

RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
RUTA_SRC = RAIZ_PROYECTO / "src"
for ruta in (str(RAIZ_PROYECTO), str(RUTA_SRC)):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)

from src.Dominio.orquestador import Orquestador
from src.entidades.SesionClinica import SesionClinica


class TestOrquestadorProcesos(unittest.TestCase):

    def setUp(self):
        self.adaptador_clinico = MagicMock()
        self.adaptador_operativo = MagicMock()
        self.bitacora = MagicMock()
        self.gestor = MagicMock()
        self.mediamtx = MagicMock()
        self.boxs_controlados = [1, 2, 3, 4, 5]

        self.orquestador = Orquestador(
            boxs_controlados=self.boxs_controlados,
            adaptador_clinico=self.adaptador_clinico,
            adaptador_operativo=self.adaptador_operativo,
            bitacora=self.bitacora,
            gestor_procesos=self.gestor,
            mediamtx=self.mediamtx,
        )

    def test_iniciar_proceso_retorna_true(self):
        exito = self.orquestador.iniciarProceso(1, "supervisor@psicocam.cl")
        self.assertTrue(exito)
        self.gestor.iniciar_proceso.assert_called_once_with(1, "supervisor@psicocam.cl")

    def test_iniciar_proceso_retorna_false_ante_excepcion(self):
        self.gestor.iniciar_proceso.side_effect = Exception("Error al iniciar proceso")
        exito = self.orquestador.iniciarProceso(1, "supervisor@psicocam.cl")
        self.assertFalse(exito)

    def test_detener_proceso(self):
        self.orquestador.detenerProceso(1)
        self.gestor.detener_proceso.assert_called_once_with(1)

    def test_iniciar_varios_boxes(self):
        self.orquestador.iniciarProceso(1, "uno@correo.cl")
        self.orquestador.iniciarProceso(2, "dos@correo.cl")

        self.gestor.iniciar_proceso.assert_has_calls([
            call(1, "uno@correo.cl"),
            call(2, "dos@correo.cl"),
        ])
        self.assertEqual(self.gestor.iniciar_proceso.call_count, 2)

    def test_detener_varios_boxes(self):
        self.orquestador.detenerProceso(1)
        self.orquestador.detenerProceso(2)

        self.gestor.detener_proceso.assert_has_calls([
            call(1),
            call(2),
        ])

    def test_emergencia(self):
        self.orquestador._Orquestador__fin_operaciones = datetime.now() + timedelta(hours=8)
        self.orquestador._Orquestador__encender_todos_los_boxes()

        self.assertEqual(self.gestor.iniciar_proceso.call_count, 5)
        for box in range(1, 6):
            self.gestor.iniciar_proceso.assert_any_call(box, "emergencia")

    def test_supervisor_sesion_clinica(self):
        sesion = SesionClinica(
            datetime.now(),
            datetime.now() + timedelta(hours=1),
            3,
            "psicologo@correo.cl",
        )
        self.orquestador.iniciarProceso(sesion.nBox, sesion.supervisorEmail)
        self.gestor.iniciar_proceso.assert_called_once_with(3, "psicologo@correo.cl")

    def test_parar_detiene_procesos_y_mediamtx(self):
        self.orquestador.parar()
        self.gestor.detener_todos.assert_called_once()
        self.mediamtx.detener.assert_called_once()

    def test_reinicia_box_caido_despues_del_backoff(self):
        ahora = datetime.now()
        sesion = SesionClinica(
            ahora,
            ahora + timedelta(hours=1),
            1,
            "uno@correo.cl",
        )
        self.orquestador._Orquestador__sesiones_activas.append(sesion)
        self.orquestador._Orquestador__estadoReinicio[1] = {
            "fallos": 0,
            "iniciadoEn": 9.0,
            "proximoReinicio": None,
        }
        self.gestor.listar_streamings.return_value = {}

        with patch("src.Dominio.orquestador.time.monotonic", return_value=10.0):
            self.orquestador._Orquestador__supervisarProcesos()
        self.gestor.iniciar_proceso.assert_not_called()

        with patch("src.Dominio.orquestador.time.monotonic", return_value=10.9):
            self.orquestador._Orquestador__supervisarProcesos()
        self.gestor.iniciar_proceso.assert_not_called()

        with patch("src.Dominio.orquestador.time.monotonic", return_value=11.0):
            self.orquestador._Orquestador__supervisarProcesos()

        self.gestor.iniciar_proceso.assert_called_once_with(1, "uno@correo.cl")
        self.assertEqual(
            self.orquestador._Orquestador__estadoReinicio[1]["iniciadoEn"],
            11.0,
        )


if __name__ == "__main__":
    unittest.main()