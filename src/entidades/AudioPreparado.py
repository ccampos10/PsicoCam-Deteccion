from datetime import datetime
import numpy as np


class AudioPreparado:
    MUESTREO_WHISPER = 16000
    UMBRAL_SILENCIO_RMS_POR_DEFECTO = 0.010
    UMBRAL_PICO_VOZ_POR_DEFECTO = 0.040

    def __init__(self, nBox: int, audio: np.ndarray,
                 muestreo: int = MUESTREO_WHISPER,
                 tiempoInicio: float = 0.0,
                 tiempoFin: float = 0.0,
                 fechaInicio: datetime = None,
                 indiceInicial: int = 0,
                 indiceFinal: int = 0,
                 cantidadTramas: int = 0,
                 umbralSilencioRms: float = UMBRAL_SILENCIO_RMS_POR_DEFECTO,
                 tieneVozActiva: bool = None,
                 tramas: list = None):
        self.__nBox = nBox
        self.__audio = (
            np.asarray(audio, dtype=np.float32)
            if audio is not None else np.empty(0, dtype=np.float32)
        )
        self.__muestreo = int(muestreo)
        self.__tiempoInicio = float(tiempoInicio)
        self.__tiempoFin = float(tiempoFin)
        self.__fechaInicio = fechaInicio or datetime.now()
        self.__indiceInicial = int(indiceInicial)
        self.__indiceFinal = int(indiceFinal)
        self.__cantidadTramas = int(cantidadTramas)
        self.__umbralSilencioRms = max(0.0, float(umbralSilencioRms))
        self.__tramas = list(tramas) if tramas is not None else []

        if self.__audio.size > 0:
            self.__energiaRms = float(np.sqrt(np.mean(np.square(self.__audio, dtype=np.float64))))
            self.__picoMaximo = float(np.max(np.abs(self.__audio)))
        else:
            self.__energiaRms = 0.0
            self.__picoMaximo = 0.0

        if tieneVozActiva is None:
            self.__tieneVozActiva = (
                self.__energiaRms >= self.__umbralSilencioRms
                and self.__picoMaximo >= self.UMBRAL_PICO_VOZ_POR_DEFECTO
            )
        else:
            self.__tieneVozActiva = bool(tieneVozActiva)

    @property
    def nBox(self) -> int:
        return self.__nBox

    @property
    def audio(self) -> np.ndarray:
        # Arreglo 1D numpy float32 en el rango [-1.0, 1.0] a 16 kHz.
        return self.__audio

    @property
    def muestreo(self) -> int:
        return self.__muestreo

    @property
    def tiempoInicio(self) -> float:
        # Marca de tiempo monotona (segundos) de la primera trama del bloque.
        return self.__tiempoInicio

    @property
    def tiempoFin(self) -> float:
        # Marca de tiempo monotona (segundos) del final del bloque.
        return self.__tiempoFin

    @property
    def fechaInicio(self) -> datetime:
        # Fecha y hora de inicio de captura del bloque.
        return self.__fechaInicio

    @property
    def indiceInicial(self) -> int:
        return self.__indiceInicial

    @property
    def indiceFinal(self) -> int:
        return self.__indiceFinal

    @property
    def cantidadTramas(self) -> int:
        return self.__cantidadTramas

    @property
    def tramas(self) -> list:
        # Tramas originales del bloque para filtros que requieran PCM o metadatos por trama.
        return list(self.__tramas)

    @property
    def hayAudio(self) -> bool:
        return self.__audio is not None and self.__audio.size > 0

    @property
    def numeroMuestras(self) -> int:
        return int(self.__audio.size) if self.hayAudio else 0

    @property
    def duracionAudio(self) -> float:
        if not self.hayAudio or self.__muestreo <= 0:
            return 0.0
        return self.numeroMuestras / float(self.__muestreo)

    @property
    def energiaRms(self) -> float:
        # Energia RMS global del bloque en escala float32 [0.0, 1.0].
        return self.__energiaRms

    @property
    def picoMaximo(self) -> float:
        # Amplitud absoluta maxima del bloque en escala float32 [0.0, 1.0].
        return self.__picoMaximo

    @property
    def umbralSilencioRms(self) -> float:
        return self.__umbralSilencioRms

    @property
    def tieneVozActiva(self) -> bool:
        # True si el bloque presenta energia acustica compatible con voz humana.
        return self.__tieneVozActiva

    @property
    def esSilencio(self) -> bool:
        # True cuando el bloque no tiene muestras o solo contiene silencio/ruido de fondo.
        return not self.hayAudio or not self.__tieneVozActiva

    def __array__(self, dtype=None):
        # Permite que la entidad sea tratada directamente como un np.ndarray.
        if dtype is not None:
            return self.__audio.astype(dtype)
        return self.__audio

    @property
    def toJSON(self) -> str:
        return (f"{{ nBox: {self.__nBox}, muestras: {self.numeroMuestras}, "
                f"duracion: {self.duracionAudio:.2f}s, muestreo: {self.__muestreo}Hz, "
                f"rms: {self.__energiaRms:.4f}, vozActiva: {self.__tieneVozActiva}, "
                f"tiempoInicio: {self.__tiempoInicio:.3f}, tiempoFin: {self.__tiempoFin:.3f}, "
                f"tramas: {self.__cantidadTramas} }}")

    def __repr__(self) -> str:
        return f"AudioPreparado({self.toJSON})"