import os

from entidades.ConfiguracionBoxOBS import ConfiguracionBoxOBS

CANTIDAD_BOXES = 5
PUERTO_OBS_POR_DEFECTO = 4455


def cargarConfiguracionesOBS(cantidadBoxes: int = CANTIDAD_BOXES) -> dict:
    """Arma la configuracion de OBS de cada box a partir de variables de entorno.

    Lee OBS_BOX<n>_HOST, OBS_BOX<n>_PUERTO y OBS_BOX<n>_PASSWORD.
    Devuelve solo los boxes que tienen host configurado.
    """
    configuraciones = {}
    for nBox in range(1, cantidadBoxes + 1):
        host = _texto(f"OBS_BOX{nBox}_HOST")
        if not host:
            continue
        puerto = _entero(f"OBS_BOX{nBox}_PUERTO", PUERTO_OBS_POR_DEFECTO)
        password = _texto(f"OBS_BOX{nBox}_PASSWORD")
        configuraciones[nBox] = ConfiguracionBoxOBS(
            nBox=nBox, host=host, puerto=puerto, password=password)
    return configuraciones


def _texto(nombre: str) -> str:
    valor = os.getenv(nombre)
    if valor is None:
        return None
    valor = valor.strip().strip('"').strip("'")
    return valor or None


def _entero(nombre: str, porDefecto: int) -> int:
    valor = _texto(nombre)
    if valor is None:
        return porDefecto
    try:
        return int(valor)
    except ValueError:
        return porDefecto
