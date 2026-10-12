from datetime import datetime
from Interfaces.IHorarioClinico import IHorarioClinico
from entidades.SesionClinica import SesionClinica

class MockHorarioClinico(IHorarioClinico):
    def __init__(self):
        hoy = datetime.now()
        
        self.__datos_de_prueba: list[SesionClinica] = [
            SesionClinica(
                horaInicio=hoy.replace(hour=9, minute=0, second=0, microsecond=0),
                horaTermino=hoy.replace(hour=10, minute=0, second=0, microsecond=0),
                nBox=1,
                supervisorEmail="supervisor1@clinica.cl"
            ),
            SesionClinica(
                horaInicio=hoy.replace(hour=10, minute=30, second=0, microsecond=0),
                horaTermino=hoy.replace(hour=11, minute=30, second=0, microsecond=0),
                nBox=2,
                supervisorEmail="supervisor2@clinica.cl"
            ),
            SesionClinica(
                horaInicio=hoy.replace(hour=14, minute=0, second=0, microsecond=0),
                horaTermino=hoy.replace(hour=15, minute=0, second=0, microsecond=0),
                nBox=1,
                supervisorEmail="supervisor1@clinica.cl"
            )
        ]

    def obtenerHorarioDiario(self) -> list[SesionClinica]:
        return self.__datos_de_prueba

    def confirmarSesion(self, sesion: SesionClinica) -> bool:
        for s in self.__datos_de_prueba:
            if (s.horaInicio == sesion.horaInicio and
                s.horaTermino == sesion.horaTermino and
                s.nBox == sesion.nBox and
                s.supervisorEmail == sesion.supervisorEmail):
                return True
        return False