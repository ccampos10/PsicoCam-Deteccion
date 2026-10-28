"""Unitarias permanentes SCRUM-571 / QAG04-QAG06 (CP-04, CP-05, CP-06, CP-10b).

Regresion E01: ObtenerAudio debe instanciarse y cumplir el contrato Filtro.
QAG06: salida solo-audio en streaming continuo (generador vivo + ffmpeg
descarta video con -map 0:a:0 -vn, SCRUM-427).

Uso desde la raiz del repo:
  python3 -m unittest tests.test_obtener_audio -v
"""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from Dominio.Filtros.ObtenerAudio import ObtenerAudio
from Dominio.Filtros.filtro import Filtro


class ObtenerAudioContratoTest(unittest.TestCase):
    """QAG04: implementa Filtro con campo data y metodo process."""

    def test_instancia_sin_type_error_e01(self):
        self.assertIsInstance(ObtenerAudio(), Filtro)

    def test_data_inicial_none(self):
        self.assertIsNone(ObtenerAudio().data)

    def test_data_acepta_escritura(self):
        filtro = ObtenerAudio()
        flujo = object()
        filtro.data = flujo
        self.assertIs(filtro.data, flujo)


class ObtenerAudioProcessTest(unittest.TestCase):
    """QAG05: recibe el mismo tipo que guarda ConexionStreaming.data."""

    def test_expone_tramas_del_transporte(self):
        generador = (x for x in range(3))
        transporte = MagicMock()
        transporte.tramas.return_value = generador
        filtro = ObtenerAudio()

        resultado = filtro.process(transporte)

        self.assertIs(resultado, generador)
        self.assertIs(filtro.data, generador)

    def test_sin_conexion_retorna_none(self):
        filtro = ObtenerAudio()
        self.assertIsNone(filtro.process(None))
        self.assertIsNone(filtro.data)

    def test_no_materializa_streaming_continuo(self):
        # QAG06: la referencia sigue siendo fuente de lectura constante.
        generador = (x for x in range(3))
        transporte = MagicMock()
        transporte.tramas.return_value = generador
        filtro = ObtenerAudio()

        filtro.process(transporte)

        self.assertIsInstance(filtro.data, types.GeneratorType)
        self.assertEqual(list(filtro.data), [0, 1, 2])

    def test_objeto_sin_tramas_se_guarda_tal_cual(self):
        # CP-10b: comportamiento actual documentado; si se decide validar
        # el tipo, este test debe cambiar a assertRaises / None.
        filtro = ObtenerAudio()
        plano = [1, 2, 3]
        self.assertIs(filtro.process(plano), plano)


class SoloAudioFFmpegTest(unittest.TestCase):
    """QAG06: el video se descarta en ffmpeg, Python solo recibe audio."""

    def test_comando_descarta_video_y_mapea_solo_audio(self):
        from Adaptadores.Transporte.TransporteFFmpeg import TransporteFFmpeg
        from entidades.ConfiguracionBoxMediaMTX import ConfiguracionBoxMediaMTX
        from entidades.OpcionesMediaMTX import OpcionesMediaMTX

        transporte = TransporteFFmpeg(
            ConfiguracionBoxMediaMTX(nBox=1, host="127.0.0.1"),
            OpcionesMediaMTX(),
        )
        # Sin binario real: ruta ficticia para solo construir el comando.
        transporte._TransporteFFmpeg__rutaFfmpeg = lambda: "/usr/bin/ffmpeg"
        comando = transporte._TransporteFFmpeg__construirComando()

        self.assertIn("-vn", comando)
        self.assertIn("-map", comando)
        self.assertIn("0:a:0", comando)
        self.assertNotIn("-map", comando[comando.index("0:a:0") + 1:])


if __name__ == "__main__":
    unittest.main()
