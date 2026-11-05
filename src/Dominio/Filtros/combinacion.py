"""SCRUM-412: junta los parámetros acústicos con la clasificación del LLM.

Entrada: ContextoLlama.data (dict de booleanos) y ParametrosAcusticos.data (dict de números).
Salida: {"parametros": {...}, "clasificacionLLM": {...}}, que usará el filtro de calificación.
"""

from copy import deepcopy

from .filtro import Filtro


class Combinacion(Filtro):
    """Fusiona la salida del filtro LLM y la del filtro acústico en una sola estructura."""

    def __init__(self):
        self.__data = None

    def process(self, clasificacionLLM, parametros):
        """Combina ambos resultados y guarda la estructura en self.__data.

        clasificacionLLM: ContextoLlama.data (obligatorio; si el LLM falló no hay nada que combinar).
        parametros: ParametrosAcusticos.data; puede ser None si no hubo audio utilizable.
        """
        self.__data = None
        if not isinstance(clasificacionLLM, dict):
            raise TypeError("clasificacionLLM debe ser el diccionario que devuelve el filtro LLM.")
        if parametros is not None and not isinstance(parametros, dict):
            raise TypeError("parametros debe ser el diccionario del filtro de parámetros acústicos o None.")

        # Copias profundas: el resultado no queda ligado a los objetos de los otros filtros.
        self.__data = {
            "parametros": deepcopy(parametros),
            "clasificacionLLM": deepcopy(clasificacionLLM),
        }
        return self.data

    @property
    def data(self):
        """Copia de la estructura combinada, o None si todavía no hay resultado válido."""
        return deepcopy(self.__data) if self.__data is not None else None