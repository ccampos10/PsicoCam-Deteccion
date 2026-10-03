from urllib.parse import quote


class ProtocoloMediaMTX:
    """Protocolos de red soportados para leer un path del servidor MediaMTX."""

    SRT = "srt"
    RTSP = "rtsp"
    SOPORTADOS = (SRT, RTSP)


class ConfiguracionBoxMediaMTX:
    """Parametros de red de un box clinico para leer su flujo desde MediaMTX.

    SCRUM-506: centraliza la IP/puerto, el canal (path) y las credenciales usadas
    para la conexion directa con el servidor de streaming MediaMTX.

    MediaMTX publica cada box como un *path* (por ejemplo ``box1``) y lo expone
    simultaneamente por SRT (puerto 8890) y por RTSP (puerto 8554). El formato
    de lectura por SRT es::

        srt://<host>:<puerto>?streamid=read:<path>[:<usuario>:<clave>]

    donde ``read`` es obligatorio: sin el MediaMTX rechaza la suscripcion.
    """

    PUERTO_SRT_POR_DEFECTO = 8890
    PUERTO_RTSP_POR_DEFECTO = 8554
    LATENCIA_MS_POR_DEFECTO = 250

    def __init__(self, nBox: int, host: str, puerto: int = None,
                 canal: str = None, protocolo: str = ProtocoloMediaMTX.SRT,
                 puertoSrt: int = PUERTO_SRT_POR_DEFECTO,
                 puertoRtsp: int = PUERTO_RTSP_POR_DEFECTO,
                 usuario: str = None, clave: str = None, passphrase: str = None,
                 latenciaMs: int = LATENCIA_MS_POR_DEFECTO,
                 urlCompleta: str = None):
        self.__nBox = nBox
        self.__host = (host or "").strip()
        self.__protocolo = (protocolo or ProtocoloMediaMTX.SRT).strip().lower()
        self.__canal = (canal or f"box{nBox}").strip().lstrip("/")
        self.__puertoSrt = (puerto if puerto and self.__protocolo == ProtocoloMediaMTX.SRT
                         else puertoSrt) or PUERTO_SRT_POR_DEFECTO
        self.__puertoRtsp = (puerto if puerto and self.__protocolo == ProtocoloMediaMTX.RTSP
                           else puertoRtsp) or PUERTO_RTSP_POR_DEFECTO
        self.__puerto = (self.__puertoSrt if self.__protocolo == ProtocoloMediaMTX.SRT
                         else self.__puertoRtsp)
        self.__usuario = usuario or None
        self.__clave = clave or None
        self.__passphrase = passphrase or None
        self.__latenciaMs = latenciaMs if latenciaMs and latenciaMs > 0 else LATENCIA_MS_POR_DEFECTO
        self.__urlCompleta = urlCompleta or None

    @property
    def nBox(self) -> int:
        return self.__nBox

    @property
    def host(self) -> str:
        return self.__host

    @property
    def puerto(self) -> int:
        return self.__puerto

    @property
    def puertoSrt(self) -> int:
        return self.__puertoSrt

    @property
    def puertoRtsp(self) -> int:
        return self.__puertoRtsp

    @property
    def canal(self) -> str:
        return self.__canal

    @property
    def protocolo(self) -> str:
        return self.__protocolo

    @property
    def usuario(self) -> str:
        return self.__usuario

    @property
    def clave(self) -> str:
        return self.__clave

    @property
    def passphrase(self) -> str:
        return self.__passphrase

    @property
    def latenciaMs(self) -> int:
        return self.__latenciaMs

    @property
    def url(self) -> str:
        """URL de suscripcion del box con el protocolo configurado."""
        return self.urlDe(self.__protocolo)

    @property
    def protocoloAlternativo(self) -> str:
        otro = ProtocoloMediaMTX.RTSP if self.__protocolo == ProtocoloMediaMTX.SRT else ProtocoloMediaMTX.SRT
        return otro if self.__otroProtocoloDisponible(otro) else None

    @property
    def urlAlternativa(self) -> str:
        """URL de respaldo en el otro protocolo (SRT <-> RTSP) del mismo path."""
        if self.__urlCompleta or not self.__otroProtocoloDisponible(self.protocoloAlternativo):
            return None
        return self.urlDe(self.protocoloAlternativo)

    @property
    def esValida(self) -> bool:
        return self.errorValidacion is None

    @property
    def errorValidacion(self) -> str:
        if self.__urlCompleta:
            return None
        if not self.__host:
            return f"no se indico la direccion IP o nombre del host MediaMTX del box {self.__nBox}"
        if self.__protocolo not in ProtocoloMediaMTX.SOPORTADOS:
            return (f"el protocolo '{self.__protocolo}' del box {self.__nBox} no esta soportado; "
                    f"use uno de: {', '.join(ProtocoloMediaMTX.SOPORTADOS)}")
        if not self.__canal:
            return f"no se indico el canal (path) de MediaMTX del box {self.__nBox}"
        if not self.puertoDe(self.__protocolo):
            return f"no se indico el puerto de MediaMTX para el box {self.__nBox}"
        return None

    @property
    def descripcion(self) -> str:
        if self.__urlCompleta:
            return f"box {self.__nBox} -> {self.__urlCompleta} (url completa)"
        return f"box {self.__nBox} -> {self.url} (canal '{self.__canal}', protocolo {self.__protocolo})"

    def puertoDe(self, protocolo: str = None) -> int:
        protocolo = (protocolo or self.__protocolo).lower()
        if protocolo == ProtocoloMediaMTX.SRT:
            return self.__puertoSrt
        if protocolo == ProtocoloMediaMTX.RTSP:
            return self.__puertoRtsp
        return self.__puerto

    def urlDe(self, protocolo: str = None) -> str:
        protocolo = (protocolo or self.__protocolo).lower()
        if self.__urlCompleta:
            return self.__urlCompleta
        if protocolo == ProtocoloMediaMTX.SRT:
            return self.__urlSrt()
        if protocolo == ProtocoloMediaMTX.RTSP:
            return self.__urlRtsp()
        raise ValueError(f"Protocolo de MediaMTX no soportado: '{protocolo}'")

    def conProtocolo(self, protocolo: str) -> "ConfiguracionBoxMediaMTX":
        """Devuelve la misma configuracion de red, expressada en otro protocolo."""
        protocolo = (protocolo or self.__protocolo).lower()
        if protocolo not in ProtocoloMediaMTX.SOPORTADOS:
            raise ValueError(f"Protocolo de MediaMTX no soportado: '{protocolo}'")
        return ConfiguracionBoxMediaMTX(
            nBox=self.__nBox,
            host=self.__host,
            puerto=None,
            canal=self.__canal,
            protocolo=protocolo,
            puertoSrt=self.__puertoSrt,
            puertoRtsp=self.__puertoRtsp,
            usuario=self.__usuario,
            clave=self.__clave,
            passphrase=self.__passphrase,
            latenciaMs=self.__latenciaMs,
        )

    def __otroProtocoloDisponible(self, protocolo: str) -> bool:
        return protocolo in ProtocoloMediaMTX.SOPORTADOS and bool(self.puertoDe(protocolo))

    def __urlSrt(self) -> str:
        streamid = f"streamid=read:{quote(self.__canal, safe='/')}"
        if self.__usuario:
            streamid += f":{quote(self.__usuario, safe='')}:{quote(self.__clave or '', safe='')}"
        # libsrt expresa latencia y timeouts en microsegundos.
        parametros = [streamid, "mode=caller", f"latency={int(self.__latenciaMs) * 1000}"]
        if self.__passphrase:
            parametros.append(f"passphrase={quote(self.__passphrase, safe='')}")
            parametros.append("pbkeylen=16")
        return f"srt://{self.__host}:{self.__puertoSrt}?" + "&".join(parametros)

    def __urlRtsp(self) -> str:
        credenciales = ""
        if self.__usuario:
            credenciales = f"{quote(self.__usuario, safe='')}:{quote(self.__clave or '', safe='')}@"
        return f"rtsp://{credenciales}{self.__host}:{self.__puertoRtsp}/{quote(self.__canal, safe='/')}"

    def __repr__(self) -> str:
        return f"ConfiguracionBoxMediaMTX({self.descripcion})"