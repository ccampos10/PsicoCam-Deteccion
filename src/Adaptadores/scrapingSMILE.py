import requests
import os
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
from src.Adaptadores.usuariosSQLite import UsuariosSQLite
from src.Dominio.debug import Debug

class ScrapingSMILE(IHorarioClinico):
    def __init__(self, user: str = None, password: str = None, urlBase: str = None, rutaClavePrivada: str = None, proxy: bool = False):
        self.__proxy = proxy or os.getenv("SMILE_USE_PROXY", "false").lower() == "true"
        self.__user = user or os.getenv("SMILE_USER")
        self.__password = password or os.getenv("SMILE_PASSWORD")
        self.__cookie = ""
        self.__urlBase = urlBase or os.getenv("SMILE_URL_BASE")
        self.__usrSQL = UsuariosSQLite()

        if self.__proxy:
            try:
                if not os.getenv("SMILE_CLAVE_PRIVADA") and not rutaClavePrivada:
                    msg = "No se encontro la ruta de la clave privada"
                    Debug.info("ScrapingSMILE", msg, Debug.error())
                    raise Exception(msg)
                self.__rutaClavePrivada = rutaClavePrivada or os.getenv("SMILE_CLAVE_PRIVADA")
                self.__cargarClavePrivada()
            except:
                msg = "No se definio la ruta de la clave privada para el proxy"
                Debug.info("ScrapingSMILE", msg, Debug.error())
                raise Exception(msg)

    def __cargarClavePrivada(self):
        try:
            with open(self.__rutaClavePrivada, "rb") as f:
                self.__privateKey = serialization.load_pem_private_key(
                    f.read(),
                    password=None
                )
        except:
            msg = "No se pudo cargar la clave privada"
            Debug.info("ScrapingSMILE", msg, Debug.error())
            raise Exception(msg)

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

        Debug.info("ScrapingSMILE",f"""{"="*51}
                Url {self.__urlBase + url}
                metodo {metodo}
                data {data}
                {"="*51}""")

        try:
            res = requests.request(method=metodo, url=self.__urlBase + url, headers=headers_b, data=data, allow_redirects=False, timeout=10)
        except requests.exceptions.Timeout:
            res = None

        if res is None:
            msg = "El servidor no respondio a tiempo"
            Debug.info("ScrapingSMILE", msg, Debug.error())
            raise Exception(msg)
        if res.status_code == 307 and not segundaIteracion and not toLogin:
            Debug.info("ScrapingSMILE", "Segundo intento...", Debug.warning())
            self.__cookie = ""
            res = self.__consulta(metodo, url, headers, data, False, True)
        elif res.status_code == 307:
            # esto se ejecuta en un self.__consulta anidado en otro self.__consulta
            msg = "Las credenciales son rechazadas"
            Debug.info("ScrapingSMILE", msg, Debug.error())
            raise Exception(msg)

        return res

    def __obtenerCookie(self):
        Debug.info("ScrapingSMILE", "Realizando login...")
        res = self.__consulta(
            "POST",
            "/providencia/usmile/index.php/autentificacion/login",
            data={"login": self.__user, "password": self.__password},
            toLogin=True
        )

        if res.status_code == 303:
            Debug.info("ScrapingSMILE", "Login correcto", Debug.success())
            try:
                name, value = res.cookies.items()[0]
                self.__cookie = f"{name}={value}"
            except:
                msg = "Ocurrio un error inesperado durante el login"
                Debug.info("ScrapingSMILE", msg, Debug.error())
                raise Exception(msg)
        else:
            msg = "Login de Smile incorrecto"
            Debug.info("ScrapingSMILE", msg, Debug.error())
            raise Exception(msg)

    def __obtenerMail(self, nombreDocente: str):
        correo = None
        try:
            nombreLimpio = ' '.join(nombreDocente.strip().split())
            correo = self.__usrSQL.obtenerCorreo(nombreLimpio)
        except:
            Debug.info("ScrapingSMILE", f"No se puedo obtener el correo de '{nombreDocente}'", Debug.warning())
        return correo

    def obtenerHorarioDiario(self, segundoIntento: bool = False) -> list[SesionClinica]:
        # res = self.__consulta("POST", "/providencia/usmile/index.php/agenda/index/dashboard", data={"excel": 0, "imprimir": 0, "recargar": 1, "clinica": 1, "fecha1": "2026-10-19", "fecha2": "2026-10-19", "codigomedico": 0})
        fechaActual = datetime.now().strftime("%Y-%m-%d")
        res = self.__consulta("POST", "/providencia/usmile/index.php/agenda/index/dashboard", data={"excel": 0, "imprimir": 0, "recargar": 1, "fecha1": fechaActual, "fecha2": fechaActual, "codigomedico": 0})

        if res.status_code != 200 and not segundoIntento:
            Debug.info("ScrapingSMILE", "Realizando segundo intento...", Debug.warning())
            self.__cookie = ""
            res = self.obtenerHorarioDiario(True)
            return res
        elif res.status_code != 200:
            msg = "Ocurrio un error inesperado durante la consulta a SMILE"
            Debug.info("ScrapingSMILE", msg, Debug.error())
            raise Exception(msg)


        agenda = []
        try:
            soup = BeautifulSoup(res.text, "html.parser")
            cuerpoTabla = soup.select_one("#citas")
            if not cuerpoTabla:
                return agenda
            for tr in cuerpoTabla.select("tr"):
                list_td = tr.select("td")
                if len(list_td) < 7:
                    Debug.info("ScrapingSMILE", "La tabla tiene menos de 7 columnas, se omitió un registro.", Debug.warning())
                    continue

                tiempoSesion = datetime.strptime(f"{list_td[0].get_text(strip=True)} {list_td[1].get_text(strip=True)}", "%d/%m/%Y %H:%M")
                duracion_hora = datetime.strptime(list_td[2].get_text(strip=True), "%H:%M")
                duracion = timedelta(hours=duracion_hora.hour, minutes=duracion_hora.minute)

                try:
                    nBox = int((list_td[6].find(string=True, recursive=False).strip())[-2:].strip())
                except:
                    Debug.info("ScrapingSMILE", f"No se pudo obtener el numero de box de: {list_td[6].find(string=True, recursive=False).strip()}\n\tSe configuro el numero de box como: -1",Debug.warning())
                    nBox = -1

                supervisor = self.__obtenerMail(list_td[6].select_one(".docente").get("value"))

                nCita = list_td[6].select_one(".n_cita").get("value")

                sesion = SesionClinica(tiempoSesion, tiempoSesion+duracion, nBox, supervisor, nCita)
                agenda.append(sesion)

                # Debug.print(f"Fecha: {list_td[0].get_text(strip=True)}")
                # Debug.print(f"Hora: {list_td[1].get_text(strip=True)}")
                # Debug.print(f"Duracion: {list_td[2].get_text(strip=True)}")
                # Debug.print(f"Documento: {list_td[3].get_text(strip=True)}")
                # Debug.print(f"Paciente: {list_td[4].get_text(strip=True)}")
                # Debug.print(f"Alumno: {list_td[5].get_text(strip=True)}")
                # Debug.print(f"Box: {list_td[6].find(string=True, recursive=False).strip()}")
                # Debug.print(f"Docente: {list_td[6].select_one(".docente").get("value")}")
                # Debug.print("")
            agenda.sort(key=lambda x: x.horaInicio.time())
            return agenda
        except:
            msg = "Ocurrio un error inesperado al inentar leer los datos"
            Debug.info("ScrapingSMILE", msg, Debug.error())
            raise Exception(msg)

    def confirmarSesion(self, sesion):
        agenda = self.obtenerHorarioDiario()
        return sesion in agenda