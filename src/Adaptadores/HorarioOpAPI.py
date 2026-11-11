import re
from datetime import datetime, timedelta

from src.Adaptadores.ClienteAPI import ClienteAPI
from src.Interfaces.IHorarioOperacion import IHorarioOperacion


class HorarioOpAPI(IHorarioOperacion):
    def __init__(self, cliente=None, reloj=None):
        self.cliente = cliente if cliente is not None else ClienteAPI()
        self.reloj = reloj or datetime.now

    def obtenerHorario(self) -> tuple[datetime, datetime]:
        respuesta = self.cliente.consultar("GET", "/api/configuracion")
        horario = respuesta.get("horaOperacion") if isinstance(respuesta, dict) else None
        if not isinstance(horario, dict):
            raise ValueError("La API no devolvio horaOperacion.")
        hoy = self.reloj()
        horas = []
        for campo in ("hora_inicio", "hora_termino"):
            valor = horario.get(campo)
            if not isinstance(valor, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", valor):
                raise ValueError(f"{campo} debe tener formato HH:MM valido.")
            hora, minuto = map(int, valor.split(":"))
            horas.append(hoy.replace(hour=hora, minute=minuto, second=0, microsecond=0))
        inicio, fin = horas
        if inicio == fin:
            raise ValueError("La hora de inicio y termino no pueden ser iguales.")
        if fin < inicio:
            fin += timedelta(days=1)
            if hoy < fin - timedelta(days=1):
                inicio -= timedelta(days=1)
                fin -= timedelta(days=1)
        return inicio, fin

    def cerrar(self):
        self.cliente.cerrar()
