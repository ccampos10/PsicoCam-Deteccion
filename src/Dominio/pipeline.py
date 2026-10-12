"""Pipeline de recepcion e inicio de streaming (SCRUM-281).

El pipeline usa ``crearConexionStreaming`` y no construye ni conoce los
adaptadores de OBS/MediaMTX: ese detalle queda encapsulado en el filtro.
"""

from Dominio.Filtros.ConexionStreaming import crearConexionStreaming
from Dominio.Filtros.ObtenerAudio import ObtenerAudio


def construirPipelineBox(configuracionesObs=None, configuracionesMediaMTX=None,
                         opcionesMediaMTX=None, registroBitacora=None):
    """Arma el pipeline inicial: ConexionStreaming -> ObtenerAudio.

    Devuelve ``(conexion, audio)`` listos para ``conexion.process(nBox)``.
    """
    conexion = crearConexionStreaming(
        configuracionesObs=configuracionesObs,
        configuracionesMediaMTX=configuracionesMediaMTX,
        opcionesMediaMTX=opcionesMediaMTX,
        registroBitacora=registroBitacora)
    return conexion, ObtenerAudio()


def procesarBox(nBox, configuracionesObs=None, configuracionesMediaMTX=None,
                opcionesMediaMTX=None, registroBitacora=None):
    """Ejecuta el pipeline para un box: conecta y expone su audio en vivo."""
    conexion, audio = construirPipelineBox(
        configuracionesObs, configuracionesMediaMTX,
        opcionesMediaMTX, registroBitacora)
    transporte = conexion.process(nBox)
    if transporte is None:
        return None
    return audio.process(transporte)
