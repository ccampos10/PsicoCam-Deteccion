from datetime import datetime

from src.Adaptadores.ClienteAPI import ClienteAPI
from src.Interfaces.IRegistroBitacora import IRegistroBitacora


class BitacoraAPI(IRegistroBitacora):
    def __init__(self, cliente=None):
        self.cliente = cliente if cliente is not None else ClienteAPI()

    def registrar(self, error, usuario="Sistema", accion="registrar_error", alerta=None):
        if error is None:
            raise ValueError("El registro requiere un evento.")
        fecha = error.tiempo
        if isinstance(fecha, datetime):
            fecha = fecha.isoformat()
        datos = dict(fecha_hora=fecha, usuario=usuario,
                     clasificacion=getattr(error.nivel, "value", error.nivel),
                     accion=accion, detalle=error.descripcion,
                     alerta=str(alerta) if alerta is not None else None)
        for campo in ("fecha_hora", "usuario", "clasificacion", "accion", "detalle"):
            if not isinstance(datos[campo], str) or not datos[campo].strip():
                raise ValueError(f"El campo {campo} debe ser un texto no vacio.")
        resultado = self.cliente.consultar("POST", "/api/bitacora", datos)
        return resultado["id"]

    def cerrar(self):
        self.cliente.cerrar()
