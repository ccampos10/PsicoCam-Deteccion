from abc import ABC, abstractmethod
from entidades.Alerta import Alerta

class IRegistroAlertas(ABC):
    @abstractmethod
    def registrar(self, alerta: Alerta):
        """Registrar la alerta en la base de datos."""
        pass