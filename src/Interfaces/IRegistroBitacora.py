from abc import ABC, abstractmethod
from src.entidades.SystemInfo import SystemInfo

class IRegistroBitacora(ABC):
    @abstractmethod
    def registrar(self, error: SystemInfo, usuario="Sistema", accion="registrar_error", alerta=None):
        # Registra un evento de la aplicacion en la bitacora.
        pass
