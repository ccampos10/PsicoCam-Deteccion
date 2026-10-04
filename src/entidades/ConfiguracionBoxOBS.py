class ConfiguracionBoxOBS:
    def __init__(self, nBox: int, host: str, puerto: int, password: str):
        self.__nBox = nBox
        self.__host = host
        self.__puerto = puerto
        self.__password = password

    @property
    def nBox(self) -> int:
        return self.__nBox

    @property
    def host(self) -> str:
        return self.__host

    @property
    def puerto(self) -> int:
        return self.__puerto

    @property
    def password(self) -> str:
        return self.__password