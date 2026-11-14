import multiprocessing as mp
from datetime import datetime
from src.Interfaces.IRegistroBitacora import IRegistroBitacora
from src.entidades.SystemInfo import SystemInfo, NivelError
from src.Dominio.pipeline import Pipeline
from src.Dominio.debug import Debug


class GestorProcesos:
    def __init__(self, registroBitacora: IRegistroBitacora = None):
        self.__procesos: dict[int, tuple] = {}
        self.__registroBitacora = registroBitacora

    def __limpiar_lista(self):
        for nBox, (proceso, se) in list(self.__procesos.items()):
            if not proceso.is_alive():
                proceso.join(timeout=10)
                del self.__procesos[nBox]

    def iniciar_proceso(self, nBox: int, supervisor: str):
        self.__limpiar_lista()
        if nBox in self.__procesos:
            self.__registrarError(f"Ya existe un proceso para el BOX-{nBox}", NivelError.ADVERTENCIA)
            raise Exception(f"Ya existe un proceso para el BOX-{nBox}")

        try:
            stop_event = mp.Event()
            proceso = mp.Process(
                target=Pipeline.init,
                args=(nBox, supervisor, stop_event),
                name=f"BOX-{nBox}",
            )
            proceso.start()
            self.__procesos[nBox] = (proceso, stop_event)
        except Exception:
            self.__registrarError(
                f"Ocurrio un error inesperado al intentar iniciar el proceso para el box {nBox}",
                NivelError.GRAVE,
            )
            raise Exception(f"Ocurrio un error inesperado al intentar iniciar el proceso para el box {nBox}")

        Debug.info("Gestor-Procesos", f"Proceso iniciado: PID = {proceso.pid}, name = {proceso.name}")

    def detener_proceso(self, nBox: int):
        dato_preLimpieza = self.__procesos.get(nBox)
        self.__limpiar_lista()
        dato = self.__procesos.get(nBox)
        if dato_preLimpieza is not None and dato is None:
            return
        elif dato is None:
            Debug.info("Gestor-Procesos", f"No se encontro el proceso BOX-{nBox}", Debug.warning())
            return

        proceso, stop_event = dato
        nombre = proceso.name
        stop_event.set()
        proceso.join(timeout=6)
        if proceso.is_alive():
            proceso.terminate()
            proceso.join(timeout=2)
        self.__procesos.pop(nBox, None)
        Debug.info("Gestor-Procesos", f"Proceso '{nombre}' notificado y detenido")

    def listar_streamings(self):
        self.__limpiar_lista()
        return {
            nBox: {
                "pid": p.pid,
                "name": p.name,
                "activo": p.is_alive(),
            }
            for nBox, (p, se) in list(self.__procesos.items())
        }

    def detener_todos(self):
        self.__limpiar_lista()
        for nBox in list(self.__procesos):
            self.detener_proceso(nBox)

    def __registrarError(self, descripcion: str, nivel: NivelError):
        error = SystemInfo(descripcion, nivel, datetime.now())
        if self.__registroBitacora:
            try:
                self.__registroBitacora.registrar(error)
            except Exception as e:
                Debug.info("Gestor-Procesos", f"No se pudo registrar en bitacora: {str(e)}", Debug.warning())
        nivel_debug = None
        if nivel == NivelError.GRAVE:
            nivel_debug = Debug.error()
        elif nivel == NivelError.ADVERTENCIA:
            nivel_debug = Debug.warning()
        elif nivel == NivelError.INFORMACION:
            nivel_debug = Debug.information()
        Debug.info("Gestor-Procesos", descripcion, nivel_debug)