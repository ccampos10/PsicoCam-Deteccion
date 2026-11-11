import os
import requests
from dotenv import load_dotenv
from src.Interfaces.IConfiguracion import IConfiguracion
from src.Dominio.debug import Debug
load_dotenv()

class ConfiguracionesAPI(IConfiguracion):


    def __init__(self, correo: str = None, password: str = None, urlBase: str = None, sesion: requests.Session = None):
        self.__correo = correo or os.getenv("API_CORREO")
        self.__password = password or os.getenv("API_PASSWORD")
        self.__urlBase = urlBase or os.getenv("API_URL", "http://localhost:3000")
        self.__sesion = sesion or requests.Session()
        self.__autenticado = False

    def __consulta(self, metodo: str, url: str, data=None, toLogin: bool = False, segundaIteracion: bool = False):
        if not self.__autenticado and not toLogin:
            self.__obtenerSesion()

        try:
            res = self.__sesion.request(
                method=metodo,
                url=self.__urlBase + url,
                json=data,
                allow_redirects=False,
                timeout=10,
            )
        except requests.exceptions.Timeout:
            res = None

        if res is None:
            msg = "El servidor no respondio a tiempo"
            Debug.info("Configuraciones-API", msg, Debug.error())
            raise Exception(msg)

        try:
            res.raise_for_status()
            return res
        except Exception:
            if not segundaIteracion and not toLogin:
                Debug.info("Configuraciones-API", "Segundo intento...", Debug.warning())
                self.__autenticado = False
                self.__sesion.close()
                self.__sesion = requests.Session()
                return self.__consulta(metodo, url, data, False, True)
            else:
                msg = "Las credenciales son rechazadas o el backend rechazo la solicitud"
                Debug.info("Configuraciones-API", msg, Debug.error())
                raise Exception(msg)

    def __obtenerSesion(self):
        Debug.info("Configuraciones-API", "Realizando login...")
        res = self.__consulta(
            "POST",
            "/api/login",
            data={"correo": self.__correo, "password": self.__password},
            toLogin=True,
        )
        try:
            res.raise_for_status()
            Debug.info("Configuraciones-API", "Login correcto", Debug.success())
            self.__autenticado = True
        except Exception:
            msg = "Login del backend incorrecto"
            Debug.info("Configuraciones-API", msg, Debug.error())
            raise Exception(msg)

    def __obtenerConfiguracion(self) -> dict:
        res = self.__consulta("GET", "/api/configuracion")
        try:
            return res.json()
        except Exception:
            msg = "Formato de respuesta incorrecto"
            Debug.info("Configuraciones-API", msg, Debug.error())
            raise Exception(msg)

    def obtenerModo(self) -> str:
        datos = self.__obtenerConfiguracion()
        notificaciones = datos.get("notificacionesCorreo") or datos.get("notificaciones_correo")
        if notificaciones is None:
            raise LookupError("No existe configuración de notificaciones por correo.")
        modo = notificaciones.get("modo")
        if modo is None:
            raise ValueError("La configuración debe contener el campo 'modo'.")
        return str(modo)

    def incluirAdministradores(self) -> bool:
        datos = self.__obtenerConfiguracion()
        notificaciones = datos.get("notificacionesCorreo") or datos.get("notificaciones_correo")
        if notificaciones is None:
            raise LookupError("No existe configuración de notificaciones por correo.")
        incluir = notificaciones.get("incluirAdministradores")
        if incluir is None:
            raise ValueError("La configuración debe contener el campo 'incluirAdministradores'.")
        return bool(incluir)

    def obtenerCorreoRespaldo(self) -> str:
        datos = self.__obtenerConfiguracion()
        contacto = datos.get("contactoRespaldo") or datos.get("contacto_respaldo")
        if contacto is None:
            raise LookupError("No existe configuración de contacto de respaldo.")
        
        # Si viene como objeto/diccionario {"correo": "..."}, extraemos el valor
        if isinstance(contacto, dict):
            correo = contacto.get("correo")
            if correo is None:
                raise ValueError("El contacto de respaldo no contiene el campo 'correo'.")
            return str(correo)
        
        return str(contacto)