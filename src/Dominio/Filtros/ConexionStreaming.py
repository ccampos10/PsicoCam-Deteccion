from Dominio.Filtros.filtro import Filtro
from Interfaces.IStreaming import IStreaming


class ConexionStreaming(Filtro):
    """Filtro que gestiona la conexion de transmision de un box.

    SCRUM-570: establece una conexion en tiempo real con el streaming del
    box indicado a traves de MediaMTX y conserva la referencia viva en
    ``data`` para que el filtro posterior (ObtenerAudio) la consuma como
    fuente de lectura constante en memoria, sin fragmentarla.
    """

    def __init__(self, obs: IStreaming, streaming: IStreaming):
        self.__obs = obs
        self.__streaming = streaming
        self.data = None

    def process(self, data):
        """Conecta el box indicado y guarda la referencia activa en ``data``.

        ``data`` (parametro) es el numero de box. Devuelve el transporte
        activo (``ITransporteAudiovisual``) o ``None`` si no se pudo conectar.
        """
        nBox = data
        # SCRUM-572: iniciar la transmision en el OBS del box correspondiente.
        self.__obs.iniciar(nBox)
        # SCRUM-570: conexion en tiempo real via MediaMTX.
        conexion = self.__streaming.conectar(nBox)
        if conexion is None:
            return None
        # SCRUM-599: guardar la referencia de la conexion activa en data.
        # Se guarda el objeto vivo (con su generador .tramas()), sin
        # copiarlo, cerrarlo ni fragmentarlo.
        self.data = conexion
        return self.data
