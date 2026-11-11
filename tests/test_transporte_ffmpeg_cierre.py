import queue
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.Adaptadores.Transporte.TransporteFFmpeg import TransporteFFmpeg
from src.Interfaces.ITransporteAudiovisual import ErrorTransporte


class CierreFFmpegTest(unittest.TestCase):
    def crear_transporte(self):
        transporte = TransporteFFmpeg(
            SimpleNamespace(url="srt://localhost:8890"),
            SimpleNamespace(timeoutSinDatos=0.4),
        )
        transporte._TransporteFFmpeg__activo = True
        transporte._TransporteFFmpeg__cola = queue.Queue()
        transporte._TransporteFFmpeg__proceso = Mock(returncode=0)
        transporte._TransporteFFmpeg__proceso.poll.return_value = 0
        return transporte

    def test_fin_inesperado_codigo_cero_notifica_interrupcion(self):
        transporte = self.crear_transporte()
        with self.assertRaisesRegex(ErrorTransporte, "codigo 0"):
            next(transporte.tramas())

    def test_entrega_audio_en_cola_antes_de_informar_fin(self):
        transporte = self.crear_transporte()
        trama = object()
        transporte._TransporteFFmpeg__cola.put(trama)
        flujo = transporte.tramas()
        self.assertIs(next(flujo), trama)
        with self.assertRaises(ErrorTransporte):
            next(flujo)

    def test_cierre_solicitado_no_se_reporta_como_error(self):
        transporte = self.crear_transporte()
        transporte._TransporteFFmpeg__activo = False
        self.assertEqual(list(transporte.tramas()), [])


if __name__ == "__main__":
    unittest.main()
