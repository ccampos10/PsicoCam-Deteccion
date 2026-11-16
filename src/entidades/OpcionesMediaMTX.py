import random


class OpcionesMediaMTX:
    """Ajustes de la recepcion de audio de MediaMTX y de la reconexion automatica.

    Solo se trata la pista de audio incrustada en el video (PCM s16le listo
    para ASR): no hay parametros de video.

    SCRUM-506: parametros de red y decodificacion del audio.
    SCRUM-507: ``colaMaxima`` y ``milisegundosAudio`` gobiernan el flujo continuo.
    SCRUM-508: ``delayInicialReconexion``, ``factorReconexion``, ``delayMaximoReconexion``,
    ``jitter`` y ``maxIntentos`` definen la politica de reconexion ante caidas de red.
    """

    def __init__(self,
                 muestreoAudio: int = 16000,
                 canalesAudio: int = 1,
                 milisegundosAudio: int = 100,
                 ffmpegPath: str = None,
                 timeoutConexion: float = 10.0,
                 timeoutEstablecimiento: float = 8.0,
                 timeoutSinDatos: float = 15.0,
                 delayInicialReconexion: float = 2.0,
                 factorReconexion: float = 2.0,
                 delayMaximoReconexion: float = 30.0,
                 jitter: float = 0.2,
                 maxIntentos: int = 0,
                 intentosAntesDeAlternativa: int = 3,
                 colaMaxima: int = 250,
                 probeTcp: bool = True):
        self.__muestreoAudio = max(8000, int(muestreoAudio))
        self.__canalesAudio = max(1, int(canalesAudio))
        self.__milisegundosAudio = max(20, int(milisegundosAudio))
        self.__ffmpegPath = ffmpegPath or None
        self.__timeoutConexion = float(timeoutConexion)
        self.__timeoutEstablecimiento = float(timeoutEstablecimiento)
        self.__timeoutSinDatos = float(timeoutSinDatos)
        self.__delayInicialReconexion = max(0.0, float(delayInicialReconexion))
        self.__factorReconexion = max(1.0, float(factorReconexion))
        self.__delayMaximoReconexion = max(self.__delayInicialReconexion, float(delayMaximoReconexion))
        self.__jitter = min(1.0, max(0.0, float(jitter)))
        self.__maxIntentos = max(0, int(maxIntentos))
        self.__intentosAntesDeAlternativa = max(0, int(intentosAntesDeAlternativa))
        self.__colaMaxima = max(1, int(colaMaxima))
        self.__probeTcp = bool(probeTcp)

    @property
    def muestreoAudio(self) -> int:
        return self.__muestreoAudio

    @property
    def canalesAudio(self) -> int:
        return self.__canalesAudio

    @property
    def milisegundosAudio(self) -> int:
        return self.__milisegundosAudio

    @property
    def muestrasPorBloque(self) -> int:
        """Muestras de audio por trama entregada a los consumidores."""
        return max(1, int(self.__muestreoAudio * self.__milisegundosAudio / 1000.0))

    @property
    def bytesPorBloqueAudio(self) -> int:
        return self.muestrasPorBloque * self.__canalesAudio * 2

    @property
    def ffmpegPath(self) -> str:
        return self.__ffmpegPath

    @property
    def timeoutConexion(self) -> float:
        return self.__timeoutConexion

    @property
    def timeoutEstablecimiento(self) -> float:
        return self.__timeoutEstablecimiento

    @property
    def timeoutSinDatos(self) -> float:
        return self.__timeoutSinDatos

    @property
    def delayInicialReconexion(self) -> float:
        return self.__delayInicialReconexion

    @property
    def factorReconexion(self) -> float:
        return self.__factorReconexion

    @property
    def delayMaximoReconexion(self) -> float:
        return self.__delayMaximoReconexion

    @property
    def jitter(self) -> float:
        return self.__jitter

    @property
    def maxIntentos(self) -> int:
        """0 significa reintento indefinido (recomendado para operacion continua)."""
        return self.__maxIntentos

    def siguienteEspera(self, espera: float) -> float:
        siguiente = min(
            self.__delayMaximoReconexion,
            max(espera, 0.1) * self.__factorReconexion,
        )
        if self.__jitter > 0:
            siguiente += random.uniform(-self.__jitter, self.__jitter) * siguiente
        return max(0.0, siguiente)

    @property
    def intentosAntesDeAlternativa(self) -> int:
        """Fallos consecutivos del protocolo primario antes de probar el de respaldo."""
        return self.__intentosAntesDeAlternativa

    @property
    def colaMaxima(self) -> int:
        return self.__colaMaxima

    @property
    def probeTcp(self) -> bool:
        return self.__probeTcp

    @property
    def toJSON(self) -> str:
        return (f"{{ audio: {self.__muestreoAudio}Hz x{self.__canalesAudio} "
                f"({self.__milisegundosAudio}ms), timeoutSinDatos: {self.__timeoutSinDatos}s, "
                f"reconexion: {self.__delayInicialReconexion}s x{self.__factorReconexion} "
                f"hasta {self.__delayMaximoReconexion}s, maxIntentos: {self.__maxIntentos} }}")
