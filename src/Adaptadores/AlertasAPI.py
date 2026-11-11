import os
import requests
from dotenv import load_dotenv

from src.Interfaces.IRegistroAlertas import IRegistroAlertas
from src.entidades.Alerta import Alerta, NivelAlerta
from src.Dominio.debug import Debug

# Carga variables de entorno desde el archivo .env si existe
load_dotenv()

# Mapeo del nivel clínico (Alto, Medio, Bajo) al valor de semáforo que espera el backend
MAPA_NIVEL_A_BACKEND = {
    NivelAlerta.ALTO: "Rojo",
    NivelAlerta.MEDIO: "Amarillo",
    NivelAlerta.BAJO: "Verde",
}


class AlertasAPI(IRegistroAlertas):
    """Adaptador HTTP para registrar alertas en la API del Backend (SCRUM-748)."""

    def __init__(self, correo: str = None, password: str = None, urlBase: str = None, sesion: requests.Session = None):
        self.__correo = correo or os.getenv("API_CORREO")
        self.__password = password or os.getenv("API_PASSWORD")
        self.__urlBase = (urlBase or os.getenv("API_URL", "http://localhost:3000")).rstrip("/")
        self.__sesion = sesion or requests.Session()
        self.__autenticado = False

    def __consulta(self, metodo: str, url: str, data: dict = None, toLogin: bool = False, segundaIteracion: bool = False):
        if not self.__autenticado and not toLogin:
            self.__obtenerSesion()

        url_completa = self.__urlBase + url

        try:
            res = self.__sesion.request(
                method=metodo,
                url=url_completa,
                json=data,
                allow_redirects=False,
                timeout=10,
            )
        except requests.exceptions.Timeout:
            res = None

        if res is None:
            msg = "El servidor no respondio a tiempo"
            Debug.info("Alertas-API", msg, Debug.error())
            raise Exception(msg)

        try:
            res.raise_for_status()
            return res
        except Exception:
            if not segundaIteracion and not toLogin:
                Debug.info("Alertas-API", "Segundo intento tras error de sesion...", Debug.warning())
                self.__autenticado = False
                self.__sesion.close()
                self.__sesion = requests.Session()
                return self.__consulta(metodo, url, data, toLogin=False, segundaIteracion=True)
            else:
                msg = "Las credenciales son rechazadas o el backend rechazo la solicitud"
                Debug.info("Alertas-API", msg, Debug.error())
                raise Exception(msg)

    def __obtenerSesion(self):
        Debug.info("Alertas-API", "Realizando login...")
        res = self.__consulta(
            "POST",
            "/api/login",
            data={"correo": self.__correo, "password": self.__password},
            toLogin=True,
        )
        try:
            res.raise_for_status()
            Debug.info("Alertas-API", "Login correcto", Debug.success())
            self.__autenticado = True
        except Exception:
            msg = "Login del backend incorrecto"
            Debug.info("Alertas-API", msg, Debug.error())
            raise Exception(msg)

    def __payload_desde_alerta(self, alerta: Alerta) -> dict:
        fecha = alerta.fecha
        fecha_hora_gen = fecha.isoformat() if hasattr(fecha, "isoformat") else str(fecha)
        fragmento = alerta.fragmentoConversacion or ""

        # Mapea nivel si es Enum, o usa su valor directo si ya viene como string
        nivel_urgencia = (
            MAPA_NIVEL_A_BACKEND.get(alerta.nivel, alerta.nivel.value if hasattr(alerta.nivel, "value") else str(alerta.nivel))
        )

        return {
            "numero_BOX": alerta.nBox,
            "tipo_alerta": alerta.categoria.value if hasattr(alerta.categoria, "value") else str(alerta.categoria),
            "nivel_urgencia": nivel_urgencia,
            "fecha_hora_gen": fecha_hora_gen,
            "clasificacion": "",
            "correo_destino": alerta.supervisor,
            "fecha_hora_clas": "",
            "conversacion": (
                [{"persona": "desconocido", "frase": fragmento, "detectado": True}]
                if fragmento
                else []
            ),
        }

    def registrar(self, alerta: Alerta):
        """Registra la alerta en la API mediante POST a /api/alertas (SCRUM-753)."""
        payload = self.__payload_desde_alerta(alerta)
        res = self.__consulta("POST", "/api/alertas", data=payload)
        Debug.info("Alertas-API", f"Alerta registrada correctamente para el BOX {alerta.nBox}", Debug.success())
        return res