class OpcionesMediaMTX:
    """Ajustes de la recepcion de MediaMTX y de la reconexion automatica.

    SCRUM-506: parametros de red y decodificacion del stream.
    SCRUM-507: ``colaMaxima`` y ``milisegundosAudio`` gobiernan el flujo continuo.
    SCRUM-508: ``delayInicialReconexion``, ``factorReconexion``, ``delayMaximoReconexion``,
    ``jitter`` y ``maxIntentos`` definen la politica de reconexion ante caidas de red.
    """

    def __init__(self,
                 ancho: int = 640,
                 alto: int = 480,
                 fps: int = 15,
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
                 transportePreferido: str = None,
                 intentosAntesDeAlternativa: int = 3,
                 colaMaxima: int = 250,
                 timeoutConsumidor: float = 0.0,
                 probeTcp: bool = True):
        self.__ancho = max(2, int(ancho))
        self.__alto = max(2, int(alto))
        self.__fps = max(1, int(fps))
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
        self.__transportePreferido = transportePreferido or None
        self.__intentosAntesDeAlternativa = max(0, int(intentosAntesDeAlternativa))
        self.__colaMaxima = max(1, int(colaMaxima))
        self.__timeoutConsumidor = max(0.0, float(timeoutConsumidor))
        self.__probeTcp = bool(probeTcp)

    @property
    def ancho(self) -> int:
        return self.__ancho

    @property
    def alto(self) -> int:
        return self.__alto

    @property
    def fps(self) -> int:
        return self.__fps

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
    def bytesPorFotograma(self) -> int:
        """Bytes de video crudos BGR24 por fotograma."""
        return self.__ancho * self.__alto * 3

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

    @property
    def transportePreferido(self) -> str:
        return self.__transportePreferido

    @property
    def intentosAntesDeAlternativa(self) -> int:
        """Fallos consecutivos del protocolo primario antes de probar el de respaldo."""
        return self.__intentosAntesDeAlternativa

    @property
    def colaMaxima(self) -> int:
        return self.__colaMaxima

    @property
    def timeoutConsumidor(self) -> float:
        return self.__timeoutConsumidor

    @property
    def probeTcp(self) -> bool:
        return self.__probeTcp

    @property
    def toJSON(self) -> str:
        return (f"{{ video: {self.__ancho}x{self.__alto}@{self.__fps}fps, "
                f"audio: {self.__muestreoAudio}Hz x{self.__canalesAudio} "
                f"({self.__milisegundosAudio}ms), timeoutSinDatos: {self.__timeoutSinDatos}s, "
                f"reconexion: {self.__delayInicialReconexion}s x{self.__factorReconexion} "
                f"hasta {self.__delayMaximoReconexion}s, maxIntentos: {self.__maxIntentos} }}")