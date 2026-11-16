"""Genera alertas a partir del analisis contextual entregado por el LLM.

Este filtro corresponde al flujo institucional vigente. No carga modelos
supervisados ni depende de archivos ``.joblib``.
"""

from datetime import datetime

from src.Dominio.Filtros.filtro import Filtro
from src.entidades.Alerta import Alerta, CategoriaAlerta, NivelAlerta


class AlertaContexto(Filtro):
    """Convierte indicadores contextuales confirmados en una alerta clinica."""

    def __init__(self, supervisor: str, nBox: int):
        self.__supervisor = supervisor
        self.__nBox = nBox
        self.__data = None

    @property
    def data(self):
        return self.__data

    def process(self, data):
        self.__data = None
        if not isinstance(data, dict):
            raise TypeError("La entrada debe ser un diccionario.")

        llm = data.get("clasificacionLLM")
        if not isinstance(llm, dict):
            raise ValueError("clasificacionLLM debe ser un diccionario.")

        fragmento = data.get("fragmentoConversacion", "")
        if not isinstance(fragmento, str):
            raise ValueError("fragmentoConversacion debe ser texto.")

        if llm.get("esVD") is True:
            categoria = CategoriaAlerta.VD
        elif llm.get("estaPlanificado") is True:
            categoria = CategoriaAlerta.RS
        else:
            return None

        self.__data = Alerta(
            datetime.now(),
            self.__nBox,
            categoria,
            NivelAlerta.ALTO,
            self.__supervisor,
            fragmento,
        )
        return self.__data
