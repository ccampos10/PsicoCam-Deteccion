from abc import ABC, abstractmethod

class Filtro(ABC):
    @abstractmethod
    def process(self, data):
        pass