import obsws_python as obs
from datetime import datetime

from Interfaces.IStreaming import IStreaming
from Interfaces.IRegistroBitacora import IRegistroBitacora
from entidades.SystemInfo import SystemInfo, NivelError
from entidades.ConfiguracionBoxOBS import ConfiguracionBoxOBS


class ObsAdaptador(IStreaming):
    """Adaptador que implementa IStreaming usando el WebSocket de OBS Studio
    para controlar remotamente la transmisión de cada box clínico."""

    def __init__(self, configuraciones: dict, registroBitacora: IRegistroBitacora = None):
        self.__configuraciones = configuraciones
        self.__registroBitacora = registroBitacora
        self.__clientes = {}

    def conectar(self, nBox: int):
        config = self.__configuraciones.get(nBox)
        if not config:
            self.__registrarError(f"No existe configuración de OBS para el Box {nBox}", NivelError.GRAVE)
            return None

        try:
            cliente = obs.ReqClient(
                host=config.host,
                port=config.puerto,
                password=config.password,
                timeout=3,
            )
            self.__clientes[nBox] = cliente
            return cliente
        except Exception as error:
            self.__registrarError(f"No se pudo conectar a OBS en el Box {nBox}: {error}", NivelError.GRAVE)
            return None

    def iniciar(self, nBox: int):
        cliente = self.__clientes.get(nBox) or self.conectar(nBox)
        if not cliente:
            return False
        try:
            cliente.start_stream()
            return True
        except Exception as error:
            self.__registrarError(f"No se pudo iniciar la transmisión del Box {nBox}: {error}", NivelError.GRAVE)
            return False

    def detener(self, nBox: int):
        cliente = self.__clientes.get(nBox)
        if not cliente:
            self.__registrarError(f"No hay conexión activa con el Box {nBox} para detener la transmisión", NivelError.ADVERTENCIA)
            return False
        try:
            cliente.stop_stream()
            return True
        except Exception as error:
            self.__registrarError(f"No se pudo detener la transmisión del Box {nBox}: {error}", NivelError.GRAVE)
            return False

    def __registrarError(self, descripcion: str, nivel: NivelError):
        error = SystemInfo(descripcion, nivel, datetime.now())
        if self.__registroBitacora:
            self.__registroBitacora.registrar(error)
        else:
            print(f"[BITACORA-PENDIENTE] {error.toJSON}")