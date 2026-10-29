import time
from datetime import datetime

from src.Dominio.debug import Debug
from src.Dominio.Filtros.filtro import Filtro
from src.Interfaces.IStreaming import IStreaming


def crearObsStreaming(registroBitacora=None, creador=None):
    """Crea la instancia de OBS con todos sus datos de configuracion.

    Si ``creador`` se indica (callable ``(configs, bitacora) -> IStreaming``)
    se usa en lugar del adaptador concreto: permite inversion de dependencias
    y tests sin importar OBS. Si no, se instancia ``ObsAdaptador``.
    """
    if creador is not None:
        return creador(registroBitacora)
    from src.Adaptadores.ObsAdaptador import ObsAdaptador
    return ObsAdaptador(registroBitacora=registroBitacora)


def crearMediaMTXStreaming(configuracionesMediaMTX: dict = None,
                           opcionesMediaMTX=None, registroBitacora=None,
                           creador=None):
    """Crea la instancia de MediaMTX con todos sus datos de configuracion.

    Acepta ``creador`` con la misma idea que :func:`crearObsStreaming`.
    """
    if creador is not None:
        return creador(configuracionesMediaMTX, opcionesMediaMTX,
                       registroBitacora)
    from src.Adaptadores.MediaMTXAdaptador import MediaMTXAdaptador
    if configuracionesMediaMTX is None or opcionesMediaMTX is None:
        from src.Dominio.configuracionMediaMTX import (
            cargarConfiguracionesMediamtx, cargarOpcionesMediaMTX)
        if configuracionesMediaMTX is None:
            configuracionesMediaMTX = cargarConfiguracionesMediamtx()
        if opcionesMediaMTX is None:
            opcionesMediaMTX = cargarOpcionesMediaMTX()
    return MediaMTXAdaptador(configuracionesMediaMTX,
                             registroBitacora=registroBitacora,
                             opciones=opcionesMediaMTX)


def crearAdaptadoresStreaming(configuracionesObs: dict = None,
                              configuracionesMediaMTX: dict = None,
                              opcionesMediaMTX=None,
                              registroBitacora=None,
                              creadorObs=None,
                              creadorStreaming=None):
    """Crea las instancias de OBS y MediaMTX con todos sus datos de configuracion.

    Si no se reciben configuraciones, se cargan desde las variables de entorno
    (.env): OBS_BOX<n>_HOST/PUERTO/PASSWORD y MEDIAMTX_HOST/CANAL_*/... .
    Devuelve la tupla (obs, streaming) lista para operar.

    El pipeline no debe armar estos adaptadores por su cuenta: debe usar esta
    funcion (o ``crearConexionStreaming``) para no conocer el detalle.
    """
    obs = crearObsStreaming(configuracionesObs, registroBitacora,
                            creador=creadorObs)
    streaming = crearMediaMTXStreaming(configuracionesMediaMTX,
                                       opcionesMediaMTX, registroBitacora,
                                       creador=creadorStreaming)
    return obs, streaming


def crearConexionStreaming(configuracionesObs: dict = None,
                           configuracionesMediaMTX: dict = None,
                           opcionesMediaMTX=None,
                           registroBitacora=None,
                           creadorObs=None,
                           creadorStreaming=None):
    """Fabrica del filtro listo para el pipeline.

    El pipeline solo hace::

        filtro = crearConexionStreaming()
        filtro.process(nBox)

    sin construir ni conocer los adaptadores de OBS/MediaMTX.
    """
    return ConexionStreaming(configuracionesObs=configuracionesObs,
                             configuracionesMediaMTX=configuracionesMediaMTX,
                             opcionesMediaMTX=opcionesMediaMTX,
                             registroBitacora=registroBitacora,
                             creadorObs=creadorObs,
                             creadorStreaming=creadorStreaming)


class ConexionStreaming(Filtro):
    """Filtro que gestiona la conexion de transmision de un box.

    SCRUM-570: establece una conexion en tiempo real con el streaming del
    box indicado a traves de MediaMTX y conserva la referencia viva en
    ``data`` para que el filtro posterior (ObtenerAudio) la consuma como
    fuente de lectura constante en memoria, sin fragmentarla.

    El filtro maneja internamente las instancias de OBS y MediaMTX: el
    pipeline debe usar ``crearConexionStreaming()`` y no crear adaptadores.
    Los parametros ``obs``/``streaming`` existen SOLO para tests e inversion
    de dependencias; su uso desde el pipeline rompe el encapsulamiento.
    """

    def __init__(self, obs: IStreaming = None, streaming: IStreaming = None,
                 configuracionesMediaMTX: dict = None,
                 opcionesMediaMTX=None,
                 registroBitacora=None,
                 creadorStreaming=None):
        # Solo se crea lo faltante: evita construir adaptadores desechables.
        if obs is None:
            obs = crearObsStreaming(registroBitacora)
        if streaming is None:
            streaming = crearMediaMTXStreaming(configuracionesMediaMTX,
                                               opcionesMediaMTX,
                                               registroBitacora,
                                               creador=creadorStreaming)
        self.__obs = obs
        self.__streaming = streaming
        self.__bitacora = registroBitacora
        self.__ultimoErrorObs = None
        self._data = None

    @property
    def ultimoErrorObs(self):
        """Ultimo error de OBS (None si el ultimo iniciar tuvo exito)."""
        return self.__ultimoErrorObs

    @property
    def data(self):
        """Conexion activa (transporte vivo) o None si no hay conexion."""
        return self._data

    @data.setter
    def data(self, valor):
        self._data = valor

    def process(self, data):
        """Conecta el box indicado y guarda la referencia activa en ``data``.

        ``data`` conserva el nombre exigido por la interfaz ``Filtro`` y
        contiene el numero de box (``nBox``). Devuelve el transporte activo
        (``ITransporteAudiovisual``) o ``None`` si no se pudo conectar.
        Ante un fallo se limpia ``self.data`` a ``None`` para no exponer
        una conexion anterior obsoleta.
        """
        nBox = data  # alias: la interfaz lo llama ``data``, el dominio ``nBox``.
        # SCRUM-572: iniciar la transmision en el OBS del box correspondiente.
        # La logica de la notificacion y manejo de errores la maneja el adaptador OBS y el pipeline
        
        self.__obs.iniciar(nBox)
        time.sleep(2)
        # SCRUM-570: conexion en tiempo real via MediaMTX.
        try:
            conexion = self.__streaming.conectar(nBox)
        except Exception:
            Debug.info("Filtro-Streaming", "Ocurrio un error con MediaMTX", Debug.error())
            conexion = None
        if conexion is None:
            # SCRUM-599: no dejar referencia obsoleta ante un fallo.
            self._data = None
            return None
        # SCRUM-599: guardar la referencia de la conexion activa en data.
        # Se guarda el objeto vivo (con su generador .tramas()), sin
        # copiarlo, cerrarlo ni fragmentarlo: la conexion permanece abierta
        # como fuente de lectura constante en memoria para ObtenerAudio.
        self._data = conexion
        return self._data

# Guardar trama de audio
# import wave
# first = True
# with wave.open("captura.wav", "wb") as wav:
#     # wav.setnchannels(2)       # usa trama.canales
#     wav.setsampwidth(2)       # 16 bits
#     # wav.setframerate(48000)   # usa trama.muestreo
#     for i, trama in enumerate(conexion.tramas()):
#         if first:
#             wav.setnchannels(trama.canales)
#             wav.setframerate(trama.muestreo)
#             first = False
#         wav.writeframes(trama.audio)
#         if i >= 500:          # detén la captura cuando quieras
#             break