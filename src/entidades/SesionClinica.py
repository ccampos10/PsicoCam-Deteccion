from datetime import datetime

class SesionClinica:
    def __init__(self, horaInicio: datetime, horaTermino: datetime, nBox: int, supervisorEmail: str, nCitra: int = None):
        self.__horaInicio = horaInicio
        self.__horaTermino = horaTermino
        self.__nBox = nBox
        self.__supervisorEmail = supervisorEmail
        self.__nCita = nCitra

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

    @property
    def nCita(self) -> int:
        return self.__nCita

    def __eq__(self, value):
        if not isinstance(value, SesionClinica):
            return NotImplemented

        return (
            self.__horaInicio == value.__horaInicio and
            self.__horaTermino == value.__horaTermino and
            self.__nBox == value.__nBox and
            self.__supervisorEmail == value.__supervisorEmail and
            self.__nCita == value.__nCita
        )