import time
import atexit
from datetime import datetime

from src.Dominio.debug import Debug
from .filtro import Filtro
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
                 creadorStreaming=None,
                 stop_event=None):
        # Solo se crea lo faltante: evita construir adaptadores desechables.
        if obs is None:
            obs = crearObsStreaming(registroBitacora)
        if opcionesMediaMTX is None:
            from src.Dominio.configuracionMediaMTX import cargarOpcionesMediaMTX
            opcionesMediaMTX = cargarOpcionesMediaMTX()
        if streaming is None:
            streaming = crearMediaMTXStreaming(configuracionesMediaMTX,
                                               opcionesMediaMTX,
                                               registroBitacora,
                                               creador=creadorStreaming)
        self.__obs = obs
        self.__streaming = streaming
        self.__opcionesMediaMTX = opcionesMediaMTX
        self.__bitacora = registroBitacora
        self.__stop_event = stop_event
        self.__ultimoErrorObs = None
        self.__nBox = None
        self._data = None

        atexit.register(self.stop)

    def stop(self):
        Debug.info(f"Conexion-Streaming", "Deteniendo transmision...")
        # Si nunca se conecto un box no hay transmision OBS que detener.
        if self.__obs is not None and self.__nBox is not None:
            self.__obs.detener(self.__nBox)
        time.sleep(2)
        if self.__streaming is not None:
            self.__streaming.detener()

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

    def __continuar(self):
        return self.__stop_event is None or not self.__stop_event.is_set()

    def __esperar(self, segundos: float):
        if self.__stop_event is None:
            time.sleep(segundos)
            return True
        return not self.__stop_event.wait(segundos)

    def process(self, data):
        """Conecta el box indicado y guarda la referencia activa en ``data``.

        ``data`` conserva el nombre exigido por la interfaz ``Filtro`` y
        contiene el numero de box (``nBox``). Devuelve el transporte activo
        (``ITransporteAudiovisual``) o ``None`` si no se pudo conectar.
        Ante un fallo se limpia ``self.data`` a ``None`` para no exponer
        una conexion anterior obsoleta.
        """
        nBox = data  # alias: la interfaz lo llama ``data``, el dominio ``nBox``.
        self.__nBox = nBox
        self._data = None
        if not self.__continuar():
            return None
        # SCRUM-572: iniciar la transmision en el OBS del box correspondiente.
        # La logica de la notificacion y manejo de errores la maneja el adaptador OBS y el pipeline
        
        self.__obs.iniciar(nBox)
        if not self.__esperar(3.0):
            return None
        espera = self.__opcionesMediaMTX.delayInicialReconexion
        intentos = 0
        while self.__continuar():
            try:
                conexion = self.__streaming.conectar(nBox)
            except Exception:
                Debug.info("Filtro-Streaming", "Ocurrio un error con MediaMTX", Debug.error())
                conexion = None
            if conexion is not None:
                self._data = conexion
                return self._data

            intentos += 1
            max_intentos = self.__opcionesMediaMTX.maxIntentos
            if max_intentos and intentos >= max_intentos:
                break
            if not self.__esperar(espera):
                break
            espera = self.__opcionesMediaMTX.siguienteEspera(espera)

        return None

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