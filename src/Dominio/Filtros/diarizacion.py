"""Filtro de identificacion de hablantes (SCRUM-406).

Toma la salida del filtro de audio (``ObtenerAudio.data``: iterador vivo
de ``TramaAudiovisual`` en PCM s16le) y devuelve las marcas de tiempo de
cuando habla cada persona con el formato::

    [{hora: persona}, ...]

Ejemplo: ``[{12.0: "Persona1"}, {18.5: "Persona2"}]`` (hora en segundos
desde el inicio del fragmento, ordenada de menor a mayor). Esa lista la
usa un filtro posterior para formatear la transcripcion como
"persona: lo que dice".
"""

import array

from Dominio.Filtros.filtro import Filtro

MUESTREO_POR_DEFECTO = 16000


def crear_pipeline_diart(config=None):
    """Crea el pipeline real de diarizacion de ``diart``.

    Import diferido para no obligar a tener ``torch``/``diart`` instalado
    al importar el filtro (los tests inyectan un modelo falso).
    """
    try:
        from diart import SpeakerDiarization
    except ImportError as error:
        raise ImportError(
            "diart no esta instalado. Instale con 'pip install diart' "
            "y acepte los modelos pyannote/segmentation y pyannote/embedding "
            "en HuggingFace (ver README de diart)."
        ) from error
    if config is not None:
        return SpeakerDiarization(config)
    return SpeakerDiarization()


class Diarizacion(Filtro):
    """Identifica hablantes en el audio usando el modelo diart.

    Entrada de ``process``: lo que entrega ``ObtenerAudio.data`` (iterador
    de ``TramaAudiovisual``), aunque tambien acepta una trama suelta,
    ``bytes`` PCM s16le, ``numpy.ndarray`` o un transporte con ``.tramas()``.
    """

    def __init__(self, modelo=None, sample_rate=MUESTREO_POR_DEFECTO,
                 fabrica_pipeline=None):
        # SCRUM-644: el resultado vive en la variable privada __data.
        self.__data = []
        # Modelo diart inyectado (objeto, callable o lista de segmentos).
        # Si es None se crea con diart bajo demanda en process().
        self.__modelo = modelo
        self.__sample_rate = sample_rate
        self.__fabrica = fabrica_pipeline or crear_pipeline_diart

    @property
    def data(self):
        """Lista [{hora: persona}] ordenada por hora. Ver docstring del modulo."""
        return self.__data

    def process(self, data):
        """Ejecuta la diarizacion y guarda el resultado en ``self.__data``."""
        audio, muestreo = self._extraer_audio(data)
        if audio is None or len(audio) == 0:
            self.__data = []
            return self.__data
        pipeline = self._obtener_pipeline()
        segmentos = self._diarizar(pipeline, audio, muestreo)
        self.__data = self._a_resultado(segmentos)
        return self.__data

    # -- internos ------------------------------------------------------
    def _obtener_pipeline(self):
        if self.__modelo is not None:
            return self.__modelo
        self.__modelo = self.__fabrica()
        return self.__modelo

    def _diarizar(self, pipeline, audio, muestreo):
        """Devuelve segmentos crudos [(inicio, fin, etiqueta)] usando diart.

        Acepta tres formas de modelo para no acoplarse a una version exacta
        de diart y poder testear sin GPU/pesos:
        1. objeto con ``diarizar(waveform, sample_rate)`` (preferido),
        2. callable ``modelo(waveform, sample_rate)`` o ``modelo(waveform)``,
        3. pipeline diart real (``SpeakerDiarization``): se le alimenta por
           bloques y se lee su anotacion final.
        """
        if hasattr(pipeline, "diarizar") and callable(pipeline.diarizar):
            try:
                return list(pipeline.diarizar(audio, muestreo))
            except TypeError:
                return list(pipeline.diarizar(audio))
        if callable(pipeline) and not hasattr(pipeline, "append"):
            try:
                return list(pipeline(audio, muestreo))
            except TypeError:
                return list(pipeline(audio))
        return self._diarizar_con_diart(pipeline, audio, muestreo)

    def _diarizar_con_diart(self, pipeline, audio, muestreo):
        """Alimenta el pipeline diart real por bloques y lee su anotacion."""
        import numpy as np

        bloque = int(muestreo * 5)
        paso = int(muestreo * 0.5) or 1
        anotacion = None
        # diart trabaja en streaming: se le entregan ventanas de ~5 s con
        # desplazamiento de 0.5 s y al final se lee la anotacion acumulada.
        for inicio in range(0, max(1, len(audio)), paso):
            trozo = audio[inicio:inicio + bloque]
            if len(trozo) == 0:
                break
            try:
                import torch

                onda = torch.from_numpy(np.ascontiguousarray(trozo)).float().unsqueeze(0)
                salida = pipeline(onda)
            except Exception:
                continue
            if salida is not None:
                anotacion = salida
        if anotacion is None:
            return []
        segmentos = []
        # La anotacion diart/pyannote expone itertracks(yield_all=True)
        # -> (segment, track, speaker). Aceptamos tambien iterables simples.
        try:
            pistas = anotacion.itertracks(yield_all=True)
        except (AttributeError, TypeError):
            pistas = anotacion
        for item in pistas:
            try:
                segmento, _, etiqueta = item
                segmentos.append((float(segmento.start), float(segmento.end), str(etiqueta)))
            except (TypeError, ValueError, AttributeError):
                continue
        return segmentos

    def _a_resultado(self, segmentos):
        """Normaliza a [{hora: persona}] ordenado por hora (SCRUM-406).

        Las etiquetas crudas de diart (0, 1, "SPEAKER_00"...) se renombran a
        "Persona1", "Persona2"... segun su primera aparicion, para que el
        filtro posterior muestre un nombre legible junto a cada frase.
        """
        ordenados = sorted(segmentos, key=lambda s: (float(s[0]), float(s[1])))
        equivalencias = {}
        resultado = []
        for inicio, _fin, etiqueta in ordenados:
            clave = str(etiqueta)
            if clave not in equivalencias:
                equivalencias[clave] = f"Persona{len(equivalencias) + 1}"
            resultado.append({round(float(inicio), 2): equivalencias[clave]})
        return resultado

    def _extraer_audio(self, data):
        """Convierte la entrada en (numpy float32 mono, sample_rate)."""
        import numpy as np

        if data is None:
            return np.zeros(0, dtype=np.float32), self.__sample_rate
        if hasattr(data, "tramas") and callable(data.tramas):
            data = data.tramas()
        # Generador / lista de tramas (salida tipica de ObtenerAudio.data).
        if self._es_iterable_tramas(data):
            bloques = []
            muestreo = self.__sample_rate
            for trama in data:
                pcm, sr = self._trama_a_pcm(trama)
                if pcm is not None:
                    bloques.append(pcm)
                    muestreo = sr or muestreo
            if not bloques:
                return np.zeros(0, dtype=np.float32), muestreo
            return np.concatenate(bloques).astype(np.float32), muestreo
        # Trama suelta.
        pcm, sr = self._trama_a_pcm(data)
        if pcm is not None:
            return pcm.astype(np.float32), sr or self.__sample_rate
        # bytes PCM s16le directos.
        if isinstance(data, (bytes, bytearray)):
            return self._pcm_bytes_a_mono(bytes(data), 1, self.__sample_rate)
        # numpy directo (ya normalizado o PCM entero).
        if isinstance(data, np.ndarray):
            return self._numpy_a_mono(data), self.__sample_rate
        # array('h') u otra secuencia numerica.
        if isinstance(data, (array.array, list, tuple)):
            try:
                return np.asarray(data, dtype=np.float32).ravel(), self.__sample_rate
            except (ValueError, TypeError):
                pass
        return np.zeros(0, dtype=np.float32), self.__sample_rate

    def _trama_a_pcm(self, trama):
        """Extrae PCM float32 mono de una TramaAudiovisual (o similar)."""
        pcm_bytes = getattr(trama, "audio", None)
        if isinstance(trama, (bytes, bytearray)):
            return self._pcm_bytes_a_mono(bytes(trama), 1, self.__sample_rate)
        if pcm_bytes is None:
            return None, None
        muestreo = getattr(trama, "muestreo", None) or self.__sample_rate
        canales = getattr(trama, "canales", 1) or 1
        mono, _ = self._pcm_bytes_a_mono(bytes(pcm_bytes), canales, muestreo)
        return mono, muestreo

    def _pcm_bytes_a_mono(self, pcm_bytes, canales, muestreo):
        import numpy as np

        if not pcm_bytes:
            return np.zeros(0, dtype=np.float32), muestreo
        muestras = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if canales and canales > 1:
            recorte = len(muestras) - (len(muestras) % canales)
            muestras = muestras[:recorte].reshape(-1, canales).mean(axis=1)
        return muestras.astype(np.float32), muestreo

    @staticmethod
    def _numpy_a_mono(valores):
        import numpy as np

        onda = np.asarray(valores, dtype=np.float32)
        if onda.ndim > 1:
            onda = onda.mean(axis=-1)
        if onda.size and np.abs(onda).max() > 1.5:
            # Parece PCM entero sin normalizar.
            onda = onda / 32768.0
        return onda.astype(np.float32).ravel()

    @staticmethod
    def _es_iterable_tramas(data):
        if isinstance(data, (bytes, bytearray, str)):
            return False
        try:
            import numpy as np

            if isinstance(data, np.ndarray):
                return False
        except ImportError:
            pass
        return hasattr(data, "__iter__")
