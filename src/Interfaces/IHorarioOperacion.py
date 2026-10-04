from abc import ABC, abstractmethod
from datetime import datetime

class IHorarioOperacion(ABC):
    @abstractmethod
    def obtenerHorario(self) -> tuple[datetime, datetime]:
        pass