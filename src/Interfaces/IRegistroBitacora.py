from abc import ABC, abstractmethod
from entidades.SystemInfo import SystemInfo

class IRegistroBitacora(ABC):
    @abstractmethod
    def registrar(self, error: SystemInfo):
        """Registra el error en la base de datos"""
        pass