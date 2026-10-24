import multiprocessing as mp

from src.Dominio.pipeline import Pipeline

class GestorProcesos():
    def __init__(self):
        self.__procesos: dict[int, tuple] = {}

    def __limpiar_lista(self):
        for nBox, (proceso, se) in list(self.__procesos.items()):
            if not proceso.is_alive():
                proceso.join(timeout=10)
                del self.__procesos[nBox]



    def iniciar_proceso(self, nBox: int, supervisor: str):
        self.__limpiar_lista()
        if nBox in self.__procesos:
            raise Exception(f"Ya existe un proceso para el BOX-{nBox}")

        stop_event = mp.Event()

        proceso = mp.Process(target=Pipeline.init, args=(nBox, supervisor, stop_event), name=f"BOX-{nBox}")
        proceso.start()
        self.__procesos[nBox] = (proceso, stop_event)

        print(f"Proceso iniciado:\n\tPID = {proceso.pid}\n\tname = {proceso.name}")

    def detener_proceso(self, nBox: int):
        self.__limpiar_lista()
        dato = self.__procesos.get(nBox)
        if dato is None:
            return

        proceso, stop_event = dato
        
        nombre = proceso.name
        stop_event.set()

        print(f"Proceso {nombre} notificado para su detencion")

    def listar_streamings(self):
        self.__limpiar_lista()
        return {
            nBox: {
                "pid": p.pid,
                "name": p.name,
                "activo": p.is_alive()
            }
            for nBox, (p, se) in list(self.__procesos.items())
        }
    
    def detener_todos(self):
        self.__limpiar_lista()
        for nBox in list(self.__procesos):
            self.detener_proceso(nBox)
