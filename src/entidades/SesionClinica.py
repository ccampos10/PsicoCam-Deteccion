from datetime import datetime

class SesionClinica:
    def __init__(self, horaInicio: datetime, horaTermino: datetime, nBox: int, supervisorEmail: str):
        self.__horaInicio = horaInicio
        self.__horaTermino = horaTermino
        self.__nBox = nBox
        self.__supervisorEmail = supervisorEmail

    @property
    def horaInicio(self) -> datetime:
        return self.__horaInicio

    @property
    def horaTermino(self) -> datetime:
        return self.__horaTermino

    @property
    def nBox(self) -> int:
        return self.__nBox

    @property
    def supervisorEmail(self) -> str:
        return self.__supervisorEmail