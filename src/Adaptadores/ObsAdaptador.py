import obsws_python as obs
import os
from datetime import datetime
import ipaddress
import re
import socket
from concurrent.futures import ThreadPoolExecutor

from src.Dominio.debug import Debug

from src.Interfaces.IStreaming import IStreaming
from src.Interfaces.IRegistroBitacora import IRegistroBitacora
from src.entidades.SystemInfo import SystemInfo, NivelError
from src.entidades.ConfiguracionBoxOBS import ConfiguracionBoxOBS


class ObsAdaptador(IStreaming):
    """Adaptador que implementa IStreaming usando el WebSocket de OBS Studio
    para controlar remotamente la transmisión de cada box clínico."""

    def __init__(self, registroBitacora: IRegistroBitacora = None):
        self.__registroBitacora = registroBitacora
        self.__configuraciones = self.__descubrirBoxes()
        self.__clientes = {}

    def conectar(self, nBox: int):
        config = self.__configuraciones.get(nBox)
        if not config:
            Debug.info("Obs", "Conectar: Realizando segundo intento...")
            self.__configuraciones = self.__descubrirBoxes()
            if self.__configuraciones.get(nBox):
                return self.conectar(nBox)
            else:
                self.__registrarError(f"No existe configuración de OBS para el Box {nBox}", NivelError.GRAVE)
                return None

        try:
            cliente = obs.ReqClient(
                host=config.host,
                port=config.puerto,
                password=config.password,
                timeout=3,
            )
            self.__clientes[nBox] = cliente
            return cliente
        except Exception as error:
            self.__registrarError(f"No se pudo conectar a OBS en el Box {nBox}: {error}", NivelError.GRAVE)
            return None

    def iniciar(self, nBox: int):
        cliente = self.__clientes.get(nBox) or self.conectar(nBox)
        if not cliente:
            return False
        try:
            if cliente.get_stream_status().output_active:
                Debug.info("Obs", f"El Box {nBox} ya está transmitiendo")
                return True
        except Exception as error:
            self.__registrarError(
                f"No se pudo consultar el estado de transmisión del Box {nBox}: {error}",
                NivelError.GRAVE,
            )
            return False

        try:
            cliente.start_stream()
            return True
        except Exception as error:
            try:
                if cliente.get_stream_status().output_active:
                    Debug.info(
                        "Obs",
                        f"El Box {nBox} quedó transmitiendo después de solicitar el inicio",
                        Debug.warning(),
                    )
                    return True
            except Exception as error_estado:
                self.__registrarError(
                    f"No se pudo iniciar la transmisión del Box {nBox}: {error}; "
                    f"tampoco se pudo verificar su estado: {error_estado}",
                    NivelError.GRAVE,
                )
                return False
            self.__registrarError(f"No se pudo iniciar la transmisión del Box {nBox}: {error}", NivelError.GRAVE)
            return False

    def detener(self, nBox: int):
        cliente = self.__clientes.get(nBox)
        if not cliente:
            self.__registrarError(f"No hay conexión activa con el Box {nBox} para detener la transmisión", NivelError.ADVERTENCIA)
            return False
        try:
            cliente.stop_stream()
            return True
        except Exception as error:
            self.__registrarError(f"No se pudo detener la transmisión del Box {nBox}: {error}", NivelError.GRAVE)
            return False

    def __descubrirBoxes(self, red: str = None, puerto: int = 4455, password: str = None) -> dict:
        """Escanea la red en busca de OBS activos y devuelve {numeroBox: ip}."""
        Debug.info("Obs", "Buscando OBSs en la red...")

        red = red or os.getenv("OBS_RED_ESCANEO") or self.__detectarRedLocal()
        puerto = int(os.getenv("OBS_PUERTO") or puerto)

        if password is None:
            password = os.getenv("OBS_PASSWORD") or None
            
        try:
            redIp = ipaddress.ip_network(red, strict=False)
        except (ValueError, TypeError):
            self.__registrarError(f"No se pudo determinar la red a escanear: {red}", NivelError.ADVERTENCIA)
            return {}

        if redIp.num_addresses > 1024:
            self.__registrarError(f"La red {redIp} es demasiado grande para escanear (máximo /22)", NivelError.ADVERTENCIA)
            return {}

        boxes = {}
        for ip in self.__buscarIpsConPuertoAbierto(redIp, puerto):
            nBox = self.__identificarBox(ip, puerto, password)
            if nBox is None:
                continue
            if nBox in boxes:
                self.__registrarError(
                    f"El Box {nBox} aparece en más de una IP ({boxes[nBox]} y {ip}); se conserva la primera",
                    NivelError.ADVERTENCIA)
                continue
            Debug.info("Obs", f"OBS encontrado en: {ip}:{puerto}")
            boxes[nBox] = ConfiguracionBoxOBS(nBox, ip, puerto, password)
        return boxes

    def __buscarIpsConPuertoAbierto(self, redIp, puerto: int) -> list:
        ips = [str(ip) for ip in redIp.hosts()]
        with ThreadPoolExecutor(max_workers=100) as pool:
            abiertos = list(pool.map(lambda ip: self.__puertoAbierto(ip, puerto), ips))
        return [ip for ip, abierto in zip(ips, abiertos) if abierto]

    @staticmethod
    def __puertoAbierto(ip: str, puerto: int, espera: float = 0.5) -> bool:
        try:
            with socket.create_connection((ip, puerto), timeout=espera):
                return True
        except OSError:
            return False

    def __identificarBox(self, ip: str, puerto: int, password: str):
        try:
            cliente = obs.ReqClient(host=ip, port=puerto, password=password, timeout=3)
        except Exception as error:
            self.__registrarError(f"El puerto {puerto} de {ip} está abierto pero no respondió como OBS: {error}", NivelError.ADVERTENCIA)
            return None

        try:
            escenas = [escena["sceneName"] for escena in cliente.get_scene_list().scenes]
        except Exception as error:
            self.__registrarError(f"No se pudieron leer las escenas de OBS en {ip}: {error}", NivelError.ADVERTENCIA)
            return None
        finally:
            cliente.disconnect()

        for nombre in escenas:
            coincidencia = re.fullmatch(r"BOX-(\d+)", nombre.strip(), re.IGNORECASE)
            if coincidencia:
                return int(coincidencia.group(1))

        self.__registrarError(f"El OBS de {ip} no tiene ninguna escena con el formato BOX-X", NivelError.ADVERTENCIA)
        return None

    @staticmethod
    def __detectarRedLocal():
        """Si no se configura una red, asume la /24 de la IP local de este equipo."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("10.255.255.255", 1))
                return f"{s.getsockname()[0]}/24"
        except OSError:
            return None

    def __registrarError(self, descripcion: str, nivel: NivelError):
        error = SystemInfo(descripcion, nivel, datetime.now())
        if self.__registroBitacora:
            try:
                self.__registroBitacora.registrar(error)
            except Exception as e:
                Debug.info("Obs", f"No se pudo registrar en bitacora: {str(e)}", Debug.warning())

        nivel_debug = None
        if nivel == NivelError.GRAVE:
            nivel_debug = Debug.error()
        elif nivel == NivelError.ADVERTENCIA:
            nivel_debug = Debug.warning()
        elif nivel == NivelError.INFORMACION:
            nivel_debug = Debug.information()
        Debug.info("Obs", descripcion, nivel_debug)