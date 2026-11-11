"""Sesion HTTP del backend, compartida por los adaptadores de deteccion."""
import os
import requests


class ClienteAPI:
    def __init__(self, sesion=None):
        self.url = (os.getenv("API_URL") or "").rstrip("/")
        self.correo = os.getenv("API_CORREO")
        self.password = os.getenv("API_PASSWORD")
        if not self.url or not self.correo or not self.password:
            raise ValueError("Configure API_URL, API_CORREO y API_PASSWORD.")
        self.sesion = sesion if sesion is not None else requests.Session()
        self.autenticado = False

    def _login(self):
        respuesta = self.sesion.request(
            "POST", self.url + "/api/login",
            json={"correo": self.correo, "password": self.password},
            timeout=10, allow_redirects=False,
        )
        self._comprobar(respuesta)
        # requests.Session conserva la cookie HttpOnly enviada por el backend.
        self.autenticado = True

    @staticmethod
    def _comprobar(respuesta):
        respuesta.raise_for_status()
        if not 200 <= respuesta.status_code < 300:
            raise ValueError("La API devolvio una redireccion o respuesta inesperada.")

    def consultar(self, metodo, ruta, datos=None):
        if not self.autenticado:
            self._login()
        respuesta = self.sesion.request(metodo, self.url + ruta, json=datos,
                                        timeout=10, allow_redirects=False)
        if respuesta.status_code == 401:
            self.autenticado = False
            self._login()
            respuesta = self.sesion.request(metodo, self.url + ruta, json=datos,
                                            timeout=10, allow_redirects=False)
        # No repetir POST ante timeout/500: podria duplicar un registro guardado.
        self._comprobar(respuesta)
        return respuesta.json()

    def cerrar(self):
        self.sesion.close()
        self.autenticado = False
