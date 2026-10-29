
import sys
import unittest
from pathlib import Path
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch, call

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from Dominio.orquestador import Orquestador
from entidades.SesionClinica import SesionClinica


class TestOrquestadorProcesos(unittest.TestCase):

    def setUp(self):
        self.adaptador_clinico = MagicMock()
        self.adaptador_operativo = MagicMock()

        with patch("Dominio.orquestador.GestorProcesos") as gestor:
            self.orquestador = Orquestador(
                self.adaptador_clinico,
                self.adaptador_operativo,
                cantidad_boxes=5
            )
            self.gestor = gestor.return_value

    def test_iniciar_proceso(self):
        self.orquestador.iniciarProceso(
            1, "supervisor@psicocam.cl"
        )

        self.gestor.iniciar_proceso.assert_called_once_with(
            1, "supervisor@psicocam.cl"
        )

    def test_detener_proceso(self):
        self.orquestador.detenerProceso(1)

        self.gestor.detener_proceso.assert_called_once_with(1)

    def test_iniciar_varios_boxes(self):
        self.orquestador.iniciarProceso(1, "uno@correo.cl")
        self.orquestador.iniciarProceso(2, "dos@correo.cl")

        self.gestor.iniciar_proceso.assert_has_calls([
            call(1, "uno@correo.cl"),
            call(2, "dos@correo.cl")
        ])

        self.assertEqual(
            self.gestor.iniciar_proceso.call_count, 2
        )

    def test_detener_varios_boxes(self):
        self.orquestador.detenerProceso(1)
        self.orquestador.detenerProceso(2)

        self.gestor.detener_proceso.assert_has_calls([
            call(1),
            call(2)
        ])

    def test_emergencia(self):
        self.orquestador._Orquestador__fin_operaciones = (
            datetime.now() + timedelta(hours=8)
        )

        self.orquestador._Orquestador__encender_todos_los_boxes()

        self.assertEqual(
            self.gestor.iniciar_proceso.call_count, 5
        )

        for box in range(1, 6):
            self.gestor.iniciar_proceso.assert_any_call(
                box, "emergencia"
            )

    def test_supervisor_sesion_clinica(self):
        sesion = SesionClinica(
            datetime.now(),
            datetime.now() + timedelta(hours=1),
            3,
            "psicologo@correo.cl"
        )

        self.orquestador.iniciarProceso(
            sesion.nBox,
            sesion.supervisorEmail
        )

        self.gestor.iniciar_proceso.assert_called_once_with(
            3, "psicologo@correo.cl"
        )


if __name__ == "__main__":
    unittest.main()
