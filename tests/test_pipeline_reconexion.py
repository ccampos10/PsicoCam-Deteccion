import importlib.util
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
RUTA_PIPELINE = RAIZ_PROYECTO / "src" / "Dominio" / "pipeline.py"


class ConexionStreamingFalsa:
    instancias = []

    def __init__(self, *args, **kwargs):
        self.kwargs = kwargs
        self.__class__.instancias.append(self)

    def process(self, nBox):
        self.nBox = nBox
        return None


class DependenciaFalsa:
    def __init__(self, *args, **kwargs):
        pass


class ErrorContextoLlamaFalso(Exception):
    pass


def crear_modulo_falso(nombre, simbolos):
    modulo = types.ModuleType(nombre)
    for nombre_simbolo, simbolo in simbolos.items():
        setattr(modulo, nombre_simbolo, simbolo)
    return modulo


class PipelineReconexionTest(unittest.TestCase):
    def test_cancelacion_durante_conexion_no_registra_fallo_grave(self):
        ConexionStreamingFalsa.instancias.clear()
        nombres_dependencias = {
            "src.Dominio.Filtros.ConexionStreaming": {
                "ConexionStreaming": ConexionStreamingFalsa,
            },
            "src.Dominio.Filtros.ObtenerAudio": {"ObtenerAudio": DependenciaFalsa},
            "src.Dominio.Filtros.PrepararAudio": {"PrepararAudio": DependenciaFalsa},
            "src.Dominio.Filtros.TranscribirAudio": {"TranscribirAudio": DependenciaFalsa},
            "src.Dominio.Filtros.parametrosAcusticos": {"ParametrosAcusticos": DependenciaFalsa},
            "src.Dominio.Filtros.contextoLlama": {
                "ContextoLlama": DependenciaFalsa,
                "ErrorContextoLlama": ErrorContextoLlamaFalso,
            },
            "src.Dominio.Filtros.clasificacion": {"Clasificacion": DependenciaFalsa},
            "src.Dominio.Filtros.FiltroNotificacion": {"FiltroNotificacion": DependenciaFalsa},
            "src.Dominio.Filtros.combinacion": {"Combinacion": DependenciaFalsa},
            "src.Adaptadores.FasterWhisperAdaptador": {"FasterWhisperAdaptador": DependenciaFalsa},
        }
        dependencias = {
            nombre: crear_modulo_falso(nombre, simbolos)
            for nombre, simbolos in nombres_dependencias.items()
        }
        stop_event = Mock()
        stop_event.is_set.return_value = True
        bitacora = Mock()

        with patch.dict(sys.modules, dependencias):
            nombre_modulo = "_pipeline_reconexion_test"
            spec = importlib.util.spec_from_file_location(nombre_modulo, RUTA_PIPELINE)
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[nombre_modulo] = modulo
            try:
                spec.loader.exec_module(modulo)
                pipeline = modulo.Pipeline(
                    nBox=1,
                    supervisor="supervisor@test.cl",
                    stop_event=stop_event,
                    bitacora=bitacora,
                    alertas=Mock(),
                )

                pipeline.start()
            finally:
                sys.modules.pop(nombre_modulo, None)

        conexion = ConexionStreamingFalsa.instancias[0]
        self.assertIs(conexion.kwargs["stop_event"], stop_event)
        self.assertEqual(conexion.nBox, 1)
        bitacora.registrar.assert_not_called()

    def test_omite_transcripcion_vacia_y_continua_ante_error_ollama(self):
        class Evento:
            detenido = False

            def is_set(self):
                return self.detenido

            def set(self):
                self.detenido = True

        class AudioFalso:
            def process(self, fuente):
                self.data = object()

        class PrepararAudioFalso:
            def process(self, audio):
                self.data = SimpleNamespace(esSilencio=False)

        class TranscribirAudioFalsa:
            def __init__(self, *args, **kwargs):
                self.llamadas = 0

            def process(self, audio):
                self.llamadas += 1
                if self.llamadas == 1:
                    self.data = [SimpleNamespace(texto="  ")]
                    return
                self.data = [SimpleNamespace(texto="Hola")]

        class ContextoLlamaFalso:
            def __init__(self, *args, **kwargs):
                self.llamadas = 0
                self.data = None

            def process(self, *args, **kwargs):
                self.llamadas += 1
                if self.llamadas == 1:
                    raise ErrorContextoLlamaFalso("Ollama no responde")
                self.data = {"analisisDisponible": True}

        class ParametrosAcusticosFalsos:
            def process(self, audio):
                self.data = {}

        class CombinacionFalsa:
            def __init__(self):
                self.llamadas = 0

            def process(self, contexto, parametros):
                self.llamadas += 1
                self.data = {"parametros": {}, "clasificacionLLM": {}}
                stop_event.set()

        class ClasificacionFalsa:
            def __init__(self, *args, **kwargs):
                self.data = None

            def process(self, datos):
                pass

        class NotificacionFalsa:
            def __init__(self, *args, **kwargs):
                pass

        stop_event = Evento()
        contexto = ContextoLlamaFalso()
        combinacion = CombinacionFalsa()
        transcripcion = TranscribirAudioFalsa()
        dependencias = {
            "src.Dominio.Filtros.ConexionStreaming": {
                "ConexionStreaming": ConexionStreamingFalsa,
            },
            "src.Dominio.Filtros.ObtenerAudio": {"ObtenerAudio": AudioFalso},
            "src.Dominio.Filtros.PrepararAudio": {"PrepararAudio": PrepararAudioFalso},
            "src.Dominio.Filtros.TranscribirAudio": {
                "TranscribirAudio": lambda *args, **kwargs: transcripcion,
            },
            "src.Dominio.Filtros.parametrosAcusticos": {
                "ParametrosAcusticos": ParametrosAcusticosFalsos,
            },
            "src.Dominio.Filtros.contextoLlama": {
                "ContextoLlama": lambda: contexto,
                "ErrorContextoLlama": ErrorContextoLlamaFalso,
            },
            "src.Dominio.Filtros.clasificacion": {"Clasificacion": ClasificacionFalsa},
            "src.Dominio.Filtros.FiltroNotificacion": {"FiltroNotificacion": NotificacionFalsa},
            "src.Dominio.Filtros.combinacion": {"Combinacion": lambda: combinacion},
            "src.Adaptadores.FasterWhisperAdaptador": {
                "FasterWhisperAdaptador": DependenciaFalsa,
            },
        }
        modulos_falsos = {
            nombre: crear_modulo_falso(nombre, simbolos)
            for nombre, simbolos in dependencias.items()
        }
        bitacora = Mock()
        observaciones = []

        with patch.dict(sys.modules, modulos_falsos):
            nombre_modulo = "_pipeline_ollama_test"
            spec = importlib.util.spec_from_file_location(nombre_modulo, RUTA_PIPELINE)
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[nombre_modulo] = modulo
            try:
                spec.loader.exec_module(modulo)
                pipeline = modulo.Pipeline(
                    nBox=1,
                    supervisor="supervisor@test.cl",
                    stop_event=stop_event,
                    fuente=object(),
                    bitacora=bitacora,
                    alertas=Mock(),
                    observador=lambda etapa, dato: observaciones.append((etapa, dato)),
                )

                pipeline.start()
            finally:
                sys.modules.pop(nombre_modulo, None)

        self.assertEqual(contexto.llamadas, 2)
        self.assertEqual(transcripcion.llamadas, 3)
        self.assertEqual(combinacion.llamadas, 1)
        bitacora.registrar.assert_called_once()
        self.assertEqual(
            [dato for etapa, dato in observaciones if etapa == "ContextoLlama"],
            [None, {"analisisDisponible": True}],
        )


if __name__ == "__main__":
    unittest.main()
