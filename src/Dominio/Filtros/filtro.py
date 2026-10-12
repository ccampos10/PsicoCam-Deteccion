from abc import ABC, abstractmethod

class Filtro(ABC):
    @abstractmethod
    def process(self, data):
        """Función que inicia el proceso del filtro"""
        raise NotImplementedError("Este método todavía no está implementado")

    @property
    @abstractmethod
    def data(self):
        """Retorna el dato que se espera de este filtro, puede ser un objeto, un int, un string, etc.
        Se accede con instancia.data
        """
        raise NotImplementedError("Este método todavía no está implementado")