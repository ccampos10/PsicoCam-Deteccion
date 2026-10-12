class ConfiguracionCorreo:
    def __init__(self, host: str, puerto: int, usuario: str, password: str, remitente: str):
        self.__host = host
        self.__puerto = puerto
        self.__usuario = usuario
        self.__password = password
        self.__remitente = remitente

    @property
    def host(self) -> str:
        return self.__host

    @property
    def puerto(self) -> int:
        return self.__puerto

    @property
    def usuario(self) -> str:
        return self.__usuario

    @property
    def password(self) -> str:
        return self.__password

    @property
    def remitente(self) -> str:
        return self.__remitente