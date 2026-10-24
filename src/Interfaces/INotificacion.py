from abc import ABC, abstractmethod
from src.entidades.Alerta import Alerta

class INotificacion(ABC):
    @abstractmethod
    def send(self, alerta: Alerta):
        """Envia la alerta al supervisor"""
        pass