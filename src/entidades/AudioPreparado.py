from datetime import datetime
import numpy as np


class AudioPreparado:
    MUESTREO_WHISPER = 16000

    def __init__(self, nBox: int, audio: np.ndarray,
                 muestreo: int = MUESTREO_WHISPER,
                 tiempoInicio: float = 0.0,
                 tiempoFin: float = 0.0,
                 fechaInicio: datetime = None,
                 indiceInicial: int = 0,
                 indiceFinal: int = 0,
                 cantidadTramas: int = 0):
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

    def __array__(self, dtype=None):
        # Permite que la entidad sea tratada directamente como un np.ndarray.
        if dtype is not None:
            return self.__audio.astype(dtype)
        return self.__audio

    @property
    def toJSON(self) -> str:
        return (f"{{ nBox: {self.__nBox}, muestras: {self.numeroMuestras}, "
                f"duracion: {self.duracionAudio:.2f}s, muestreo: {self.__muestreo}Hz, "
                f"tiempoInicio: {self.__tiempoInicio:.3f}, tiempoFin: {self.__tiempoFin:.3f}, "
                f"tramas: {self.__cantidadTramas} }}")

    def __repr__(self) -> str:
        return f"AudioPreparado({self.toJSON})"