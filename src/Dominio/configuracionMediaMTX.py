import os

from entidades.ConfiguracionBoxMediaMTX import ConfiguracionBoxMediaMTX, ProtocoloMediaMTX
from entidades.OpcionesMediaMTX import OpcionesMediaMTX

CANTIDAD_BOXES = 5


def cargarConfiguracionesMediamtx(cantidadBoxes: int = CANTIDAD_BOXES) -> dict:
    """Arma la configuracion de red de cada box clinico a partir de las variables de entorno.

    SCRUM-506: centraliza IP, puerto, canal (path), protocolo y credenciales de MediaMTX.
    Devuelve solo los boxes que quedaron configurados, de modo que main.py pueda
    informar quais quedaron fuera sin interferir con los que si operan.
    """
    host = _texto("MEDIAMTX_HOST")
    protocolo = (_texto("MEDIAMTX_PROTOCOLO") or ProtocoloMediaMTX.SRT).lower()
    puertoSrt = _entero("MEDIAMTX_SRT_PUERTO", ConfiguracionBoxMediaMTX.PUERTO_SRT_POR_DEFECTO)
    puertoRtsp = _entero("MEDIAMTX_RTSP_PUERTO", ConfiguracionBoxMediaMTX.PUERTO_RTSP_POR_DEFECTO)
    puertoGeneral = _entero("MEDIAMTX_PUERTO", None)
    usuario = _texto("MEDIAMTX_USUARIO")
    clave = _texto("MEDIAMTX_CLAVE")
    passphrase = _texto("MEDIAMTX_PASSPHRASE")
    latenciaMs = _entero("MEDIAMTX_LATENCIA_MS", ConfiguracionBoxMediaMTX.LATENCIA_MS_POR_DEFECTO)

    configuraciones = {}
    for nBox in range(1, cantidadBoxes + 1):
        hostBox = _texto(f"MEDIAMTX_HOST_BOX{nBox}") or host
        if not hostBox:
            continue
        canal = _texto(f"MEDIAMTX_CANAL_BOX{nBox}")
        if not canal:
            continue
        puerto = _entero(f"MEDIAMTX_PUERTO_BOX{nBox}", puertoGeneral)
        configuraciones[nBox] = ConfiguracionBoxMediaMTX(
            nBox=nBox,
            host=hostBox,
            puerto=puerto,
            canal=canal,
            protocolo=protocolo,
            puertoSrt=puertoSrt,
            puertoRtsp=puertoRtsp,
            usuario=usuario,
            clave=clave,
            passphrase=passphrase,
            latenciaMs=latenciaMs,
        )
    return configuraciones


def cargarOpcionesMediaMTX() -> OpcionesMediaMTX:
    """Ajustes de recepcion y de reconexion automatica tomados del entorno."""
    return OpcionesMediaMTX(
        ancho=_entero("MEDIAMTX_ANCHO", 640),
        alto=_entero("MEDIAMTX_ALTO", 480),
        fps=_entero("MEDIAMTX_FPS", 15),
        muestreoAudio=_entero("MEDIAMTX_MUESTREO_AUDIO", 16000),
        canalesAudio=_entero("MEDIAMTX_CANALES_AUDIO", 1),
        milisegundosAudio=_entero("MEDIAMTX_MS_AUDIO", 100),
        ffmpegPath=_texto("MEDIAMTX_FFMPEG_PATH"),
        timeoutConexion=_decimal("MEDIAMTX_TIMEOUT_CONEXION", 10.0),
        timeoutEstablecimiento=_decimal("MEDIAMTX_TIMEOUT_ESTABLECIMIENTO", 8.0),
        timeoutSinDatos=_decimal("MEDIAMTX_TIMEOUT_SIN_DATOS", 15.0),
        delayInicialReconexion=_decimal("MEDIAMTX_RECONEXION_DELAY_INICIAL", 2.0),
        factorReconexion=_decimal("MEDIAMTX_RECONEXION_FACTOR", 2.0),
        delayMaximoReconexion=_decimal("MEDIAMTX_RECONEXION_DELAY_MAXIMO", 30.0),
        jitter=_decimal("MEDIAMTX_RECONEXION_JITTER", 0.2),
        maxIntentos=_entero("MEDIAMTX_RECONEXION_MAX_INTENTOS", 0),
        intentosAntesDeAlternativa=_entero("MEDIAMTX_INTENTOS_ANTES_DE_ALTERNATIVA", 3),
        transportePreferido=_texto("MEDIAMTX_TRANSPORTE"),
        colaMaxima=_entero("MEDIAMTX_COLA_MAXIMA", 250),
        probeTcp=_booleano("MEDIAMTX_PROBE_TCP", True),
    )


def boxesSinConfigurar(cantidadBoxes: int = CANTIDAD_BOXES) -> list:
    """Boxes que quedaron fuera porque no tienen host o canal configurado."""
    return [nBox for nBox in range(1, cantidadBoxes + 1)
            if nBox not in cargarConfiguracionesMediamtx(cantidadBoxes)]


def resumenConfiguraciones(configuraciones: dict) -> list:
    return [config.descripcion for config in configuraciones.values()]


def _texto(nombre: str) -> str:
    valor = os.getenv(nombre)
    if valor is None:
        return None
    valor = valor.strip().strip('"').strip("'")
    return valor or None


def _entero(nombre: str, porDefecto: int) -> int:
    valor = _texto(nombre)
    if valor is None:
        return porDefecto
    try:
        return int(valor)
    except ValueError:
        return porDefecto


def _decimal(nombre: str, porDefecto: float) -> float:
    valor = _texto(nombre)
    if valor is None:
        return porDefecto
    try:
        return float(valor)
    except ValueError:
        return porDefecto


def _booleano(nombre: str, porDefecto: bool) -> bool:
    valor = _texto(nombre)
    if valor is None:
        return porDefecto
    return valor.lower() in ("1", "true", "t", "yes", "y", "si", "sí")