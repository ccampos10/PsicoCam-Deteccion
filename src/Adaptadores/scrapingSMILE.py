import requests
from bs4 import BeautifulSoup
import time
from datetime import datetime, timedelta
import uuid
import json
import hashlib
import base64
from cryptography.hazmat.primitives import serialization

from src.Interfaces.IHorarioClinico import IHorarioClinico
from src.entidades.SesionClinica import SesionClinica

class ScrapingSMILE(IHorarioClinico):
    def __init__(self, user: str, password: str, urlBase: str, rutaClavePrivada: str = None, proxy: bool = False, prints: bool = False):
        self.__proxy = proxy
        self.__user = user
        self.__password = password
        self.__cookie = ""
        self.__urlBase = urlBase
        self.__pruebas = prints

        if self.__proxy:
            try:
                self.__rutaClavePrivada = rutaClavePrivada
                self.__cargarClavePrivada()
            except:
                raise Exception("No se definio la ruta de la clave privada para el proxy")

    def __cargarClavePrivada(self):
        try:
            with open(self.__rutaClavePrivada, "rb") as f:
                self.__privateKey = serialization.load_pem_private_key(
                    f.read(),
                    password=None
                )
        except:
            raise Exception("No se pudo cargar la clave privada")

    def __consulta(self, metodo: str, url: str, headers: dict = None, data: str = None, toLogin: bool = False, segundaIteracion: bool = False):

        if not headers:
            headers = {}

        browserHeaders = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/155.0.0.0 Safari/537.36"
            ),
            "Accept": (
                "text/html,application/xhtml+xml,"
                "application/xml;q=0.9,image/avif,"
                "image/webp,*/*;q=0.8"
            ),
            "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
        }

        headers_b = {**headers, **browserHeaders}

        if not self.__cookie and not toLogin:
            self.__obtenerCookie()

        if not toLogin:
            headers_b["Cookie"] = self.__cookie

        if self.__proxy:
            timestamp = str(int(time.time()))
            nonce = str(uuid.uuid4())

            # Calculo de hash a los datos
            body_bytes = json.dumps(data).encode("utf-8")
            body_hash = hashlib.sha256(body_bytes).hexdigest()

            message = (
                f"{metodo}\n"
                f"{url}\n" # Solo la ruta, sin el dominio
                f"{timestamp}\n"
                f"{nonce}\n"
                f"{body_hash}"
            ).encode("utf-8")

            # Calculo del signature
            signature = self.__privateKey.sign(message)
            signature_b64 = base64.b64encode(signature).decode("utf-8")

            headers_b["X-Timestamp"] = timestamp
            headers_b["X-Nonce"] = nonce
            headers_b["X-Body-SHA256"] = body_hash
            headers_b["X-Signature"] = signature_b64

        self.print("\n===================================================")
        self.print(f"Url {self.__urlBase + url}")
        self.print(f"metodo {metodo}")
        self.print(f"data {data}")
        self.print("===================================================\n")

        res = requests.request(method=metodo, url=self.__urlBase + url, headers=headers_b, data=data, allow_redirects=False)

        if res.status_code == 307 and not segundaIteracion and not toLogin:
            self.print("Segundo intento...")
            self.__cookie = ""
            res = self.__consulta(metodo, url, headers, data, False, True)
        elif res.status_code == 307:
            # esto se ejecuta en un self.__consulta anidado en otro self.__consulta
            raise Exception("Las credenciales son rechasadas")

        return res

    def __obtenerCookie(self):
        self.print("Realizando login...")
        res = self.__consulta(
            "POST",
            "/providencia/usmile/index.php/autentificacion/login",
            data={"login": self.__user, "password": self.__password},
            toLogin=True
        )

        if res.status_code == 303:
            self.print("Login correcto")
            try:
                name, value = res.cookies.items()[0]
                self.__cookie = f"{name}={value}"
            except:
                raise Exception("Ocurrio un error inesperado durante el login")
        else:
            raise Exception("Login de Smile incorrecto")

    def __obtenerMail(self, nombreDocente: str):
        return nombreDocente.replace(' ', '.') + "@gmail.com"

    def obtenerHorarioDiario(self, segundoIntento: bool = False):
        # res = self.__consulta("POST", "/providencia/usmile/index.php/agenda/index/dashboard", data={"excel": 0, "imprimir": 0, "recargar": 1, "clinica": 1, "fecha1": "2026-10-19", "fecha2": "2026-10-19", "codigomedico": 0})
        fechaActual = f"{time.localtime().tm_year}-{time.localtime().tm_mon}-{time.localtime().tm_mday}"
        res = self.__consulta("POST", "/providencia/usmile/index.php/agenda/index/dashboard", data={"excel": 0, "imprimir": 0, "recargar": 1, "fecha1": fechaActual, "fecha2": fechaActual, "codigomedico": 0})

        if res.status_code != 200 and not segundoIntento:
            self.print("Realizando segundo intento...")
            self.__cookie = ""
            res = self.obtenerHorarioDiario(True)
            return res
        elif res.status_code != 200:
            raise Exception("Ocurrio un error inesperado durante la consulta a SMILE")


        agenda = []
        try:
            soup = BeautifulSoup(res.text, "html.parser")
            cuerpoTabla = soup.select_one("#citas")
            if not cuerpoTabla:
                return agenda
            for tr in cuerpoTabla.select("tr"):
                list_td = tr.select("td")

                tiempoSesion = datetime.strptime(f"{list_td[0].get_text(strip=True)} {list_td[1].get_text(strip=True)}", "%d/%m/%Y %H:%M")
                duracion_hora = datetime.strptime(list_td[2].get_text(strip=True), "%H:%M")
                duracion = timedelta(hours=duracion_hora.hour, minutes=duracion_hora.minute)

                try:
                    nBox = int((list_td[6].find(string=True, recursive=False).strip())[-2:].strip())
                except:
                    self.print(f"No se pudo obtener el numero de box de: {list_td[6].find(string=True, recursive=False).strip()}")
                    self.print("Se configuro el numero de box como: -1")
                    nBox = -1

                supervisor = self.__obtenerMail(list_td[6].select_one(".docente").get("value"))

                nCita = list_td[6].select_one(".n_cita").get("value")

                sesion = SesionClinica(tiempoSesion, tiempoSesion+duracion, nBox, supervisor, nCita)
                agenda.append(sesion)

                # self.print(f"Fecha: {list_td[0].get_text(strip=True)}")
                # self.print(f"Hora: {list_td[1].get_text(strip=True)}")
                # self.print(f"Duracion: {list_td[2].get_text(strip=True)}")
                # self.print(f"Documento: {list_td[3].get_text(strip=True)}")
                # self.print(f"Paciente: {list_td[4].get_text(strip=True)}")
                # self.print(f"Alumno: {list_td[5].get_text(strip=True)}")
                # self.print(f"Box: {list_td[6].find(string=True, recursive=False).strip()}")
                # self.print(f"Docente: {list_td[6].select_one(".docente").get("value")}")
                # self.print("")
            agenda.sort(key=lambda x: x.horaInicio.time())
            return agenda
        except:
            raise Exception("Ocurrio un error inesperado al inentar leer los datos")

    def confirmarSesion(self, sesion):
        agenda = self.obtenerHorarioDiario()
        return sesion in agenda

    def print(self, mess):
        if self.__pruebas:
            print(mess)