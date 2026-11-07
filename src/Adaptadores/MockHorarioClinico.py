from datetime import datetime, timedelta
from src.Interfaces.IHorarioClinico import IHorarioClinico
from src.entidades.SesionClinica import SesionClinica

class MockHorarioClinico(IHorarioClinico):
    def __init__(self):
        hoy = datetime.now()
        
        self.__datos_de_prueba: list[SesionClinica] = [
            SesionClinica(
                horaInicio=hoy + timedelta(seconds=10,),
                horaTermino=hoy + timedelta(seconds=35),
                nBox=1,
                supervisorEmail="supervisor1@clinica.cl"
            ),
            # SesionClinica(
            #     horaInicio=hoy + timedelta(seconds=20),
            #     horaTermino=hoy + timedelta(seconds=25),
            #     nBox=2,
            #     supervisorEmail="supervisor2@clinica.cl"
            # ),
            # SesionClinica(
            #     horaInicio=hoy + timedelta(seconds=30),
            #     horaTermino=hoy + timedelta(seconds=35),
            #     nBox=1,
            #     supervisorEmail="supervisor1@clinica.cl"
            # )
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