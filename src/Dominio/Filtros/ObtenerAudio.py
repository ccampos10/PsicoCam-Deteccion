from .filtro import Filtro


class ObtenerAudio(Filtro):
    """Expone la pista de audio del transporte activo."""

    def __init__(self):
        self.__data = None

    @property
    def data(self):
        """Streaming de audio vivo (generador de tramas) o None."""
        return self.__data

    @data.setter
    def data(self, valor):
        self.__data = valor

    def process(self, data):
        """Separa el audio y guarda su streaming en ``data``.

        ``data`` (parametro) es el mismo tipo que guarda
        ``ConexionStreaming.data``: el transporte activo con ``.tramas()``.
        Devuelve el iterador vivo de tramas de audio o ``None`` si no hay
        conexion. No materializa la secuencia: la referencia sigue siendo
        una fuente de lectura constante en memoria.
        """
        if data is None:
            return None

        tramas = data.tramas() if hasattr(data, "tramas") else data
        if tramas is None:
            return None

        self.__data = tramas
        return self.__data
