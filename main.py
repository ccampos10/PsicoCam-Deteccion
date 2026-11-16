import atexit
import ipaddress
import math
import os
import shutil
from urllib.parse import urlsplit

from dotenv import load_dotenv
from src.Dominio.orquestador import Orquestador
from src.Adaptadores.scrapingSMILE import ScrapingSMILE
from src.Dominio.debug import Debug

# Box -1 corresponde a la sala espejo.
BOXS_CONTROLADOS = [-1, 1, 2, 3, 4, 5]
VERBOSE = True


def cargarBoxesControlados(valor: str = None) -> list[int]:
    """Obtiene los espacios habilitados por el instalador.

    ``PSICOCAM_BOXES`` acepta identificadores separados por coma. Se conserva el
    orden y se eliminan duplicados para evitar iniciar dos procesos para un mismo
    box.
    """
    texto = valor if valor is not None else os.getenv("PSICOCAM_BOXES")
    if texto is None or not texto.strip():
        return list(BOXS_CONTROLADOS)

    boxes = []
    for elemento in texto.split(","):
        elemento = elemento.strip()
        if not elemento:
            continue
        try:
            n_box = int(elemento)
        except ValueError as error:
            raise ValueError(
                f"PSICOCAM_BOXES contiene un identificador invalido: '{elemento}'."
            ) from error
        if n_box not in boxes:
            boxes.append(n_box)

    if not boxes:
        raise ValueError("PSICOCAM_BOXES no contiene ningun box valido.")
    return boxes

def validarDotEnv():
    def texto(nombre, obligatorio=False):
        valor = os.getenv(nombre)
        if valor is None or not valor.strip():
            if obligatorio:
                raise ValueError(f"{nombre}: debe tener un valor configurado")
            return None
        return valor.strip()

    def booleano(nombre, defecto=False, flexible=False):
        valor = texto(nombre)
        if valor is None:
            return defecto
        if not flexible and os.environ[nombre] != valor:
            raise ValueError(f"{nombre}: debe ser un valor booleano válido")
        valor = valor.lower()
        verdaderos = ("true", "1", "t", "yes", "y", "si", "sí") if flexible else ("true",)
        falsos = ("false", "0", "f", "no", "n") if flexible else ("false",)
        if valor not in verdaderos + falsos:
            raise ValueError(f"{nombre}: debe ser un valor booleano válido")
        return valor in verdaderos

    def numero(nombre, defecto, minimo, maximo=None, entero=False):
        valor = texto(nombre)
        if valor is None:
            return defecto
        try:
            convertido = int(valor) if entero else float(valor)
        except ValueError as error:
            raise ValueError(f"{nombre}: debe ser un número válido") from error
        if not math.isfinite(convertido) or convertido < minimo or (maximo is not None and convertido > maximo):
            raise ValueError(f"{nombre}: está fuera del rango permitido")
        return convertido

    def url(nombre, obligatorio=False, esquemas=("http", "https")):
        valor = texto(nombre, obligatorio)
        if valor is None:
            return
        try:
            partes = urlsplit(valor)
            valido = partes.scheme in esquemas and partes.hostname and partes.port != 0
        except ValueError as error:
            raise ValueError(f"{nombre}: debe ser una URL válida") from error
        if not valido:
            raise ValueError(f"{nombre}: debe ser una URL válida")

    def archivo(nombre, obligatorio=False):
        valor = texto(nombre, obligatorio)
        if valor and not os.path.isfile(valor):
            raise ValueError(f"{nombre}: el archivo configurado no existe")

    booleano("VERBOSE")
    booleano("INICIAR_MEDIAMTX", flexible=True)
    booleano("MODELOLLM_TEST")
    smileTest = booleano("SMILE_TEST")
    proxy = booleano("SMILE_USE_PROXY")
    booleano("MEDIAMTX_PROBE_TCP", defecto=True, flexible=True)

    archivo("MEDIAMTX_PATH", obligatorio=True)
    ffmpeg = texto("MEDIAMTX_FFMPEG_PATH")
    if ffmpeg and not (os.path.isfile(ffmpeg) or shutil.which(ffmpeg)):
        raise ValueError("MEDIAMTX_FFMPEG_PATH: no se encontró el ejecutable configurado")
    if texto("MODELO_CLASIFICACION_RUTA"):
        archivo("MODELO_CLASIFICACION_RUTA")
    elif texto("CLASIFICACION_MODELO_RUTA"):
        archivo("CLASIFICACION_MODELO_RUTA")

    for nombre in ("API_CORREO", "API_PASSWORD", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):
        texto(nombre, obligatorio=True)
    url("API_URL", obligatorio=True)
    url("SMILE_URL_BASE", obligatorio=not smileTest)
    url("OLLAMA_URL")
    if not smileTest:
        texto("SMILE_USER", obligatorio=True)
        texto("SMILE_PASSWORD", obligatorio=True)
        if proxy:
            archivo("SMILE_CLAVE_PRIVADA", obligatorio=True)

    mongo = texto("MONGODB_URI")
    if mongo and (not mongo.startswith(("mongodb://", "mongodb+srv://"))
                  or not mongo.split("://", 1)[1].split("/", 1)[0]):
        raise ValueError("MONGODB_URI: debe ser una URI de MongoDB válida")
    for nombre in ("MONGODB_DATABASE", "MONGODB_ALERTAS_COLLECTION",
                   "MONGODB_HORA_OPERACION_COLLECTION", "MONGODB_BITACORA_COLLECTION",
                   "OLLAMA_MODELO"):
        if os.getenv(nombre) is not None:
            texto(nombre, obligatorio=True)

    protocolo = texto("MEDIAMTX_PROTOCOLO")
    if protocolo and protocolo.lower() not in ("srt", "rtsp"):
        raise ValueError("MEDIAMTX_PROTOCOLO: debe ser srt o rtsp")
    if os.getenv("SMTP_PORT") is not None:
        texto("SMTP_PORT", obligatorio=True)
    for nombre in ("MEDIAMTX_SRT_PUERTO", "MEDIAMTX_RTSP_PUERTO", "MEDIAMTX_PUERTO",
                   "OBS_PUERTO", "SMTP_PORT"):
        numero(nombre, None, 1, 65535, entero=True)
    host = texto("MEDIAMTX_HOST")
    boxes = 0
    boxesControlados = cargarBoxesControlados() if texto("PSICOCAM_BOXES") else range(1, 6)
    for nBox in boxesControlados:
        sufijo = "SALA_ESPEJO" if nBox == -1 else f"BOX{nBox}"
        hostBox = texto(f"MEDIAMTX_HOST_{sufijo}") or host
        canal = texto(f"MEDIAMTX_CANAL_{sufijo}")
        numero(f"MEDIAMTX_PUERTO_{sufijo}", None, 1, 65535, entero=True)
        if hostBox and canal:
            boxes += 1
    if not boxes:
        raise ValueError("MEDIAMTX_HOST y MEDIAMTX_CANAL: configure al menos un box habilitado con host y canal")
    if bool(texto("MEDIAMTX_USUARIO")) != bool(texto("MEDIAMTX_CLAVE")):
        raise ValueError("MEDIAMTX_USUARIO y MEDIAMTX_CLAVE: configure ambas credenciales o ninguna")
    passphrase = texto("MEDIAMTX_PASSPHRASE")
    if passphrase and not 10 <= len(passphrase) <= 79:
        raise ValueError("MEDIAMTX_PASSPHRASE: debe tener entre 10 y 79 caracteres")

    red = texto("OBS_RED_ESCANEO")
    if red:
        try:
            redIp = ipaddress.ip_network(red, strict=False)
        except ValueError as error:
            raise ValueError("OBS_RED_ESCANEO: debe ser una red IP válida") from error
        if redIp.num_addresses > 1024:
            raise ValueError("OBS_RED_ESCANEO: la red no puede superar 1024 direcciones")

    for nombre, minimo in (
        ("MEDIAMTX_LATENCIA_MS", 1), ("MEDIAMTX_MUESTREO_AUDIO", 8000),
        ("MEDIAMTX_CANALES_AUDIO", 1), ("MEDIAMTX_MS_AUDIO", 20),
        ("MEDIAMTX_COLA_MAXIMA", 1), ("MEDIAMTX_RECONEXION_MAX_INTENTOS", 0),
        ("MEDIAMTX_INTENTOS_ANTES_DE_ALTERNATIVA", 0),
    ):
        numero(nombre, None, minimo, entero=True)
    for nombre in ("MEDIAMTX_TIMEOUT_CONEXION", "MEDIAMTX_TIMEOUT_ESTABLECIMIENTO",
                   "MEDIAMTX_TIMEOUT_SIN_DATOS", "OLLAMA_TIMEOUT"):
        if nombre == "OLLAMA_TIMEOUT" and os.getenv(nombre) is not None:
            texto(nombre, obligatorio=True)
        valor = numero(nombre, None, 0)
        if valor is not None and valor == 0:
            raise ValueError(f"{nombre}: debe ser mayor que cero")
    inicial = numero("MEDIAMTX_RECONEXION_DELAY_INICIAL", 2.0, 0)
    maximo = numero("MEDIAMTX_RECONEXION_DELAY_MAXIMO", 30.0, 0)
    if maximo < inicial:
        raise ValueError("MEDIAMTX_RECONEXION_DELAY_MAXIMO: debe ser mayor o igual que MEDIAMTX_RECONEXION_DELAY_INICIAL")
    numero("MEDIAMTX_RECONEXION_FACTOR", None, 1)
    numero("MEDIAMTX_RECONEXION_JITTER", None, 0, 1)
    numero("MEDIAMTX_DURACION_SEGUNDOS", None, 0)

    ventana = numero("AUDIO_VENTANA_SEGUNDOS", 6.0, 0.1)
    minima = numero("AUDIO_VENTANA_MIN_SEGUNDOS", min(4.0, ventana), 0.1)
    maxima = numero("AUDIO_VENTANA_MAX_SEGUNDOS", max(10.0, ventana), 0.1)
    if minima > ventana:
        raise ValueError("AUDIO_VENTANA_MIN_SEGUNDOS: debe ser menor o igual que AUDIO_VENTANA_SEGUNDOS")
    if maxima < ventana:
        raise ValueError("AUDIO_VENTANA_MAX_SEGUNDOS: debe ser mayor o igual que AUDIO_VENTANA_SEGUNDOS")

    print("El entorno está correctamente configurado.")

def main():
    try:
        load_dotenv()
        validarDotEnv()
        erpTest = os.getenv("SMILE_TEST", "false").lower() == "true"
        orq = Orquestador(
            cargarBoxesControlados(),
            adaptador_clinico=ScrapingSMILE() if not erpTest else None,
        )
        atexit.register(orq.parar)
        orq.ejecutar()
    except Exception as e:
        Debug.info(
            "Main",
            f"No se pudo iniciar o ejecutar el servicio: {str(e)}",
            Debug.error(),
            onlyOnVerbose=False,
        )
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
