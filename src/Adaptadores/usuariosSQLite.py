import os
import requests

from src.Interfaces.IUsuarios import IUsuarios
from src.Dominio.debug import Debug

class UsuariosSQLite(IUsuarios):
    def __init__(self):
        self.__correo = os.getenv("API_CORREO")
        self.__password = os.getenv("API_PASSWORD")
        self.__urlBase = os.getenv("API_URL")
        self.__sesion = requests.Session()
        self.__autenticado = False

    def __consulta(self, metodo: str, url: str, data = None, toLogin: bool = False, segundaIteracion: bool = False):

        if not self.__autenticado and not toLogin:
            self.__obtenerSesion()

        try:
            res = self.__sesion.request(method=metodo, url=self.__urlBase + url, json=data, allow_redirects=False, timeout=10)
        except requests.exceptions.Timeout:
            res = None

        if res is None:
            msg = "El servidor no respondio a tiempo"
            Debug.info("Usuarios-SQLite", msg, Debug.error())
            raise Exception(msg)

        try:
            res.raise_for_status()
            return res
        except:
            if not segundaIteracion and not toLogin:
                Debug.info("Usuarios-SQLite", "Segundo intento...", Debug.warning())
                self.__autenticado = False
                self.__sesion.close()
                self.__sesion = requests.Session()
                return self.__consulta(metodo, url, data, False, True)
            else:
                # esto se ejecuta en un self.__consulta anidado en otro self.__consulta
                msg = "Las credenciales son rechazadas"
                Debug.info("Usuarios-SQLite", msg, Debug.error())
                raise Exception(msg)

    def __obtenerSesion(self):
        Debug.info("Usuarios-SQLite", "Realizando login...")
        res = self.__consulta(
            "POST",
            "/api/login",
            data={"correo": self.__correo, "password": self.__password},
            toLogin=True
        )
        try:
            res.raise_for_status()
            Debug.info("Usuarios-SQLite", "Login correcto", Debug.success())
            self.__autenticado = True
        except:
            msg = "Login del backend incorrecto"
            Debug.info("Usuarios-SQLite", msg, Debug.error())
            raise Exception(msg)

    def obtenerCorreo(self, nombre: str) -> str:
        res = self.__consulta("GET", '/api/usuarios')
        try:
            for u in res.json():
                if u["nombre"] == nombre:
                    return u["correo"]
        except:
            msg = "Formato de respuesta incorrecto"
            Debug.info("Usuarios-SQLite", msg, Debug.error())
            raise Exception(msg)