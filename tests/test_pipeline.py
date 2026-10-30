import os
import sys
import unittest
from datetime import datetime
from unittest.mock import patch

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
    def __init__(self):
        self.data = None

    def process(self, nBox):
        self.data = object()


class ObtenerAudioFalso:
    def __init__(self):
        self.data = object()

    def process(self, data):
        self.data = data


class PrepararAudioFalso:
    def __init__(self):
        self.data = None

    def process(self, data):
        self.data = VentanaFalsa()


class DiarizacionFalsa:
    def __init__(self):
        self.data = None

    def process(self, data):
        self.data = [{0.0: "Persona1"}]


class SegmentoFalso:
    inicio = 0.0
    texto = "hola"


class TranscribirAudioFalso:
    def __init__(self):
        self.data = None

    def process(self, data):
        self.data = [SegmentoFalso()]


class ParametrosAcusticosFalso:
    def __init__(self):
        self.data = None

    def process(self, data):
        self.data = {"f0Media": 120.0, "jitter": 0.01}


class SincronizacionFalsa:
    def __init__(self):
        self.data = None

    def process(self, v1, v2):
        assert v1 == [{0.0: "hola"}]
        assert v2 == [{0.0: "Persona1"}]
        self.data = [{"Persona1": "hola"}]


class ContextoLlamaFalso:
    def __init__(self):
        self.data = None

    def process(self, data):
        assert data == [{"Persona1": "hola"}]
        self.data = {"esVD": True, "estaPlanificado": False}


class ClasificacionFalsa:
    ultimaEntrada = None

    def __init__(self, supervisor=None, nBox=None):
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


class NotificadorFalso:
    def __init__(self):
        self.alertas = []

    def send(self, alerta):
        self.alertas.append(alerta)
        return True


class PipelineTest(unittest.TestCase):

    def test_entrega_al_dict_de_clasificacion_y_envia_la_alerta(self):
        notificador = NotificadorFalso()
        pipeline = Pipeline(
            nBox=7,
            supervisor="supervisor@ejemplo.cl",
            stop_event=EventoDeUnaIteracion(),
            notificador=notificador,
        )

        with patch("Dominio.pipeline.ConexionStreaming", ConexionFalsa), \
             patch("Dominio.pipeline.ObtenerAudio", ObtenerAudioFalso), \
             patch("Dominio.pipeline.PrepararAudio", PrepararAudioFalso), \
             patch("Dominio.pipeline.Diarizacion", DiarizacionFalsa), \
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
        self.assertEqual(entrada["fragmentoConversacion"], "Persona1: hola")

        self.assertEqual(len(notificador.alertas), 1)
        self.assertIsInstance(notificador.alertas[0], Alerta)
        self.assertEqual(notificador.alertas[0].nivel, NivelAlerta.ALTO)
        self.assertEqual(notificador.alertas[0].supervisor, "supervisor@ejemplo.cl")

    def test_no_envia_nada_si_el_filtro_devuelve_none(self):
        class ClasificacionSinAlerta(ClasificacionFalsa):
            def process(self, data):
                type(self).ultimaEntrada = data
                self.data = None
                return None

        notificador = NotificadorFalso()
        pipeline = Pipeline(
            nBox=1,
            supervisor="supervisor@ejemplo.cl",
            stop_event=EventoDeUnaIteracion(),
            notificador=notificador,
        )

        with patch("Dominio.pipeline.ConexionStreaming", ConexionFalsa), \
             patch("Dominio.pipeline.ObtenerAudio", ObtenerAudioFalso), \
             patch("Dominio.pipeline.PrepararAudio", PrepararAudioFalso), \
             patch("Dominio.pipeline.Diarizacion", DiarizacionFalsa), \
             patch("Dominio.pipeline.TranscribirAudio", TranscribirAudioFalso), \
             patch("Dominio.pipeline.ParametrosAcusticos", ParametrosAcusticosFalso), \
             patch("Dominio.pipeline.Sincronizacion", SincronizacionFalsa), \
             patch("Dominio.pipeline.ContextoLlama", ContextoLlamaFalso), \
             patch("Dominio.pipeline.Clasificacion", ClasificacionSinAlerta):
            pipeline.start()

        self.assertEqual(notificador.alertas, [])


if __name__ == "__main__":
    unittest.main()
