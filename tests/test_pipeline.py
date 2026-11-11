"""Unitarias del pipeline (SCRUM-790 y flujo completo con datos simulados).

Los filtros pesados o con dependencias externas (MongoDB, streaming de red,
Whisper, LLM de Ollama, clasificador y notificador de correo) se parchean.
Diarizacion se simula con el formato real de salida [{hora: persona}], y
Sincronizacion y Combinacion se dejan REALES para verificar la integracion
de la diarizacion con la transcripcion.

Uso desde la raiz del repo:
  python -m unittest tests.test_pipeline -v
"""
import os
import sys
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from Dominio.pipeline import Pipeline
from entidades.Alerta import Alerta, CategoriaAlerta, NivelAlerta


class EventoDeUnaIteracion:
    """Deja que el pipeline ejecute exactamente una vuelta del while."""

    def __init__(self):
        self.__consultas = 0

    def is_set(self):
        self.__consultas += 1
        return self.__consultas > 1


class VentanaFalsa:
    esSilencio = False
    tramas = ["trama"]
    audio = "audio"


class ConexionFalsa:
    def __init__(self, *args, **kwargs):
        self.data = None

    def process(self, nBox):
        self.data = SimpleNamespace(metricas=lambda: {"descartadas": 0})
        return self.data


class ObtenerAudioFalso:
    def __init__(self):
        self.data = None

    def process(self, data):
        self.data = data


class PrepararAudioFalso:
    def __init__(self):
        self.data = None

    def process(self, data):
        self.data = VentanaFalsa()


class DiarizacionFalsa:
    """Simula la salida real de Diarizacion: [{hora: persona}]."""

    def __init__(self):
        self.data = None

    def process(self, data):
        self.data = [{0.0: "Persona1"}]
        return self.data

    def reiniciar(self):
        self.data = None


class SegmentoFalso:
    """Simula un SegmentoTranscripcion con marcas relativas al bloque."""

    inicio = 0.0
    fin = 1.0
    texto = "hola"


class TranscribirAudioFalso:
    def __init__(self, *args, **kwargs):
        self.data = None

    def process(self, data):
        self.data = [SegmentoFalso()]
        return self.data


class ParametrosAcusticosFalso:
    def __init__(self):
        self.data = None

    def process(self, data):
        self.data = {"f0Media": 120.0, "jitter": 0.01}


class ContextoLlamaFalso:
    def __init__(self, *args, **kwargs):
        self.data = None

    def process(self, data, test=False, sinDiarizacion=False):
        assert data == [{"Persona1": "hola"}]
        self.data = {"esVD": True, "estaPlanificado": False}
        return self.data


class ClasificacionFalsa:
    ultimaEntrada = None

    def __init__(self, supervisor=None, nBox=None, sinModelo=False, **kwargs):
        self.supervisor = supervisor
        self.nBox = nBox
        self.data = None

    def process(self, data):
        type(self).ultimaEntrada = data
        self.data = Alerta(
            datetime.now(), self.nBox, CategoriaAlerta.VD, NivelAlerta.ALTO,
            self.supervisor, data["fragmentoConversacion"],
        )
        return self.data


class FiltroNotificacionFalso:
    """Reemplaza al notificador real (correo + Mongo) y registra lo recibido."""

    enviadas = None

    def __init__(self, registroBitacora=None, registroAlerta=None, **kwargs):
        self.registroAlerta = registroAlerta

    def process(self, data):
        type(self).enviadas.append(data)

    @classmethod
    def reiniciar(cls):
        cls.enviadas = []


class PipelineTest(unittest.TestCase):

    def _parches(self):
        return [
            patch("Dominio.pipeline.BitacoraMongo", MagicMock),
            patch("Dominio.pipeline.AlertasMongo", MagicMock),
            patch("Dominio.pipeline.ConexionStreaming", ConexionFalsa),
            patch("Dominio.pipeline.ObtenerAudio", ObtenerAudioFalso),
            patch("Dominio.pipeline.PrepararAudio", PrepararAudioFalso),
            patch("Dominio.pipeline.Diarizacion", DiarizacionFalsa),
            patch("Dominio.pipeline.TranscribirAudio", TranscribirAudioFalso),
            patch("Dominio.pipeline.ParametrosAcusticos", ParametrosAcusticosFalso),
            patch("Dominio.pipeline.ContextoLlama", ContextoLlamaFalso),
            patch("Dominio.pipeline.Clasificacion", ClasificacionFalsa),
            patch("Dominio.pipeline.FiltroNotificacion", FiltroNotificacionFalso),
        ]

    def test_entrega_al_dict_de_clasificacion_y_notifica_la_alerta(self):
        FiltroNotificacionFalso.reiniciar()

        parches = self._parches()
        for parche in parches:
            parche.start()
            self.addCleanup(parche.stop)

        pipeline = Pipeline(
            nBox=7,
            supervisor="supervisor@ejemplo.cl",
            stop_event=EventoDeUnaIteracion(),
        )

        with patch("Dominio.pipeline.ConexionStreaming", ConexionFalsa), \
             patch("Dominio.pipeline.ObtenerAudio", ObtenerAudioFalso), \
             patch("Dominio.pipeline.PrepararAudio", PrepararAudioFalso), \
             patch("Dominio.pipeline.TranscribirAudio", TranscribirAudioFalso), \
             patch("Dominio.pipeline.ParametrosAcusticos", ParametrosAcusticosFalso), \
             patch("Dominio.pipeline.Sincronizacion", SincronizacionFalsa), \
             patch("Dominio.pipeline.ContextoLlama", ContextoLlamaFalso), \
             patch("Dominio.pipeline.Clasificacion", ClasificacionFalsa):
            pipeline.start()

        entrada = ClasificacionFalsa.ultimaEntrada
        self.assertEqual(set(entrada), {"clasificacionLLM", "parametros", "fragmentoConversacion"})
        self.assertEqual(entrada["clasificacionLLM"], {"esVD": True, "estaPlanificado": False})
        self.assertEqual(entrada["parametros"], {"f0Media": 120.0, "jitter": 0.01})
        # La diarizacion (simulada) quedo integrada con la transcripcion:
        # Sincronizacion real etiqueta la frase con el hablante marcado.
        self.assertEqual(entrada["fragmentoConversacion"], "Persona1: hola")

        self.assertEqual(len(FiltroNotificacionFalso.enviadas), 1)
        alerta = FiltroNotificacionFalso.enviadas[0]
        self.assertIsInstance(alerta, Alerta)
        self.assertEqual(alerta.nivel, NivelAlerta.ALTO)
        self.assertEqual(alerta.supervisor, "supervisor@ejemplo.cl")

    def test_no_notifica_nada_si_el_clasificador_devuelve_none(self):
        FiltroNotificacionFalso.reiniciar()

        class ClasificacionSinAlerta(ClasificacionFalsa):
            def process(self, data):
                type(self).ultimaEntrada = data
                self.data = None
                return None

        parches = self._parches()
        parches[-1] = patch("Dominio.pipeline.Clasificacion", ClasificacionSinAlerta)
        for parche in parches:
            parche.start()
            self.addCleanup(parche.stop)

        pipeline = Pipeline(
            nBox=1,
            supervisor="supervisor@ejemplo.cl",
            stop_event=EventoDeUnaIteracion(),
        )
        pipeline.start()

        with patch("Dominio.pipeline.ConexionStreaming", ConexionFalsa), \
             patch("Dominio.pipeline.ObtenerAudio", ObtenerAudioFalso), \
             patch("Dominio.pipeline.PrepararAudio", PrepararAudioFalso), \
             patch("Dominio.pipeline.TranscribirAudio", TranscribirAudioFalso), \
             patch("Dominio.pipeline.ParametrosAcusticos", ParametrosAcusticosFalso), \
             patch("Dominio.pipeline.Sincronizacion", SincronizacionFalsa), \
             patch("Dominio.pipeline.ContextoLlama", ContextoLlamaFalso), \
             patch("Dominio.pipeline.Clasificacion", ClasificacionSinAlerta):
            pipeline.start()

        self.assertEqual(notificador.alertas, [])
        self.assertEqual(
            ClasificacionSinAlerta.ultimaEntrada["fragmentoConversacion"],
            "Persona1: hola",
        )
        self.assertEqual(FiltroNotificacionFalso.enviadas, [])


if __name__ == "__main__":
    unittest.main()
