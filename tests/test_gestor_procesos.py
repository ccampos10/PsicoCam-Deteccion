import multiprocessing as mp
import time
import unittest
from unittest.mock import patch

from src.Dominio.gestorProcesos import GestorProcesos


def trabajador_aislado(nBox, supervisor, stop_event):
    if nBox == 1:
        raise SystemExit(1)
    stop_event.wait(10)


class GestorProcesosTest(unittest.TestCase):
    def test_la_caida_de_un_box_no_detiene_los_demas(self):
        gestor = GestorProcesos()
        with patch("src.Dominio.gestorProcesos.Pipeline.init", new=trabajador_aislado):
            try:
                gestor.iniciar_proceso(1, "uno@test.cl")
                gestor.iniciar_proceso(2, "dos@test.cl")

                limite = time.monotonic() + 10
                procesos = {}
                while time.monotonic() < limite:
                    procesos = gestor.listar_streamings()
                    if 1 not in procesos and procesos.get(2, {}).get("activo"):
                        break
                    time.sleep(0.05)

                self.assertNotIn(1, procesos)
                self.assertTrue(procesos[2]["activo"])
            finally:
                gestor.detener_todos()


if __name__ == "__main__":
    unittest.main()
