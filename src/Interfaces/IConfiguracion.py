from abc import ABC, abstractmethod

class IConfiguracion(ABC):
    @abstractmethod
    def obtenerModo(self) -> str:
        """Obtiene el modo de notificación por correo desde la configuración"""
        pass

    @abstractmethod
    def incluirAdministradores(self) -> bool:
        """Obtiene si se deben incluir administradores en las notificaciones"""
        pass

    @abstractmethod
    def obtenerCorreoRespaldo(self) -> str:
        """Obtiene el correo de respaldo desde la configuración"""
        pass
