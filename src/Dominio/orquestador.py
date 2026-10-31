import time
from datetime import datetime
from src.entidades.SesionClinica import SesionClinica
from src.Dominio.debug import Debug
from src.entidades.SystemInfo import SystemInfo, NivelError

from src.Adaptadores.scrapingSMILE import ScrapingSMILE
from src.Adaptadores.MockHorarioClinico import MockHorarioClinico
from src.Adaptadores.HorarioOpMongo import HorarioOpMongo
from src.Adaptadores.BitacoraMongo import BitacoraMongo
from src.Dominio.gestorProcesos import GestorProcesos
from src.Dominio.startMediaMTX import MediaMTX

class Orquestador:
    def __init__(self, boxs_controlados: list, adaptador_clinico=None, adaptador_operativo=None, bitacora=None):
        self.__boxs_controlados = boxs_controlados
        self.__inicio_operaciones: datetime = None
        self.__fin_operaciones: datetime = None
        self.__cola_programada: list[tuple[datetime, list[SesionClinica]]] = []
        self.__sesiones_activas: list[SesionClinica] = []

        
        self.__bitacora = bitacora or BitacoraMongo()
        # self.__adaptador_clinico = ScrapingSMILE()
        self.__adaptador_clinico = adaptador_clinico or MockHorarioClinico()
        self.__adaptador_operativo = adaptador_operativo or HorarioOpMongo()
        self.__gestorProcesos = GestorProcesos(registroBitacora=self.__bitacora)

        self.__mediamtx = MediaMTX()
        try:
            self.__mediamtx.iniciarMediaMTX()
        except Exception as e:
            self.__bitacora.registrar(e)
            Debug.info("Orquestador", e.descripcion, Debug.error())
            exit()

    def iniciarProceso(self, nBox: int, supervisor: str):
        Debug.info("Orquestador", f"Iniciando proceso para el BOX {nBox}")
        try: 
            self.__gestorProcesos.iniciar_proceso(nBox, supervisor)
        except Exception as e:
            pass

    def detenerProceso(self, nBox: int):
        Debug.info("Orquestador", f"Deteniendo proceso para el BOX {nBox}")
        self.__gestorProcesos.detener_proceso(nBox)

    def __actualizar_programacion(self, horarios: list[SesionClinica] = None) -> list:
        if horarios is None:
           horarios = self.__adaptador_clinico.obtenerHorarioDiario()

        if horarios is None:
            return None

        sesiones_por_hora: dict[datetime,list[SesionClinica]] = {}
        for sesion in horarios:
            if sesion.horaInicio not in sesiones_por_hora:
                sesiones_por_hora[sesion.horaInicio] = []
            sesiones_por_hora[sesion.horaInicio].append(sesion)

        ahora = datetime.now()
        self.__cola_programada = [
            (hora, sesiones) for hora, sesiones in sorted(sesiones_por_hora.items())
            if hora > ahora
        ]

        return self.__cola_programada

    def __encender_todos_los_boxes(self):
        Debug.info("Orquestador", "Encendiendo todos los boxes...",Debug.warning())
        Debug.info("Orquestador", "Hay que modificar la logica de encender todos los boxes. Recordatorio!!!", Debug.error())
        self.__gestorProcesos.detener_todos()
        self.__sesiones_activas.clear()

        for box in self.__boxs_controlados:
            self.iniciarProceso(box, "emergencia")
            sesion_emergencia = SesionClinica(datetime.now(), self.__fin_operaciones, box, "emergencia")
            self.__sesiones_activas.append(sesion_emergencia)
        
        self.__cola_programada = []

    def parar(self):
        self.__gestorProcesos.detener_todos()
        self.__mediamtx.detener()

    def ejecutar(self):
        try:
            self.__inicio_operaciones, self.__fin_operaciones = self.__adaptador_operativo.obtenerHorario()
            Debug.info("Orquestador", f"Operaciones definidas desde {self.__inicio_operaciones} hasta {self.__fin_operaciones}")
        except Exception as e:
            msg = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
            self.__bitacora.registrar(msg)
            Debug.info("Orquestador", str(e), Debug.error())
            Debug.info("Orquestador", "Configurando el horario de operacion en 9:00 a 22:00", Debug.warning())
            self.__inicio_operaciones = datetime.now().replace(hour=1, minute=0, second=0, microsecond=0)
            self.__fin_operaciones = datetime.now().replace(hour=22, minute=0, second=0, microsecond=0)

        # Obtener Horario de las sesiones
        try:
            self.__actualizar_programacion()
        except Exception as e:
            msg = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
            self.__bitacora.registrar(msg)
            self.__encender_todos_los_boxes()

        while True:
            ahora = datetime.now()

            # Esperar hasta iniciar operacion
            if ahora < self.__inicio_operaciones:
                tiempo_para_inicio = (self.__inicio_operaciones - ahora).total_seconds()
                if tiempo_para_inicio > 0:
                    time.sleep(tiempo_para_inicio)

            # Finalizacion del horario de operacion
            if ahora >= self.__fin_operaciones:
                Debug.info("Orquestador", "Fin de operaciones. Deteniendo procesos activos...")
                self.__gestorProcesos.detener_todos()
                self.__sesiones_activas.clear()
                self.__cola_programada.clear()

                try:
                    self.__inicio_operaciones, self.__fin_operaciones = self.__adaptador_operativo.obtenerHorario()
                    Debug.info("Orquestador", f"Operaciones definidas desde {self.__inicio_operaciones} hasta {self.__fin_operaciones}")
                except Exception as e:
                    msg = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
                    self.__bitacora.registrar(msg)
                    Debug.info("Orquestador", str(e), Debug.error())
                    Debug.info("Orquestador", "Configurando el horario de operacion en 9:00 a 22:00", Debug.warning())
                    self.__inicio_operaciones = datetime.now().replace(hour=1, minute=0, second=0, microsecond=0)
                    self.__fin_operaciones = datetime.now().replace(hour=22, minute=0, second=0, microsecond=0)
                
                tiempo_para_inicio = (self.__inicio_operaciones - datetime.now()).total_seconds()
                if tiempo_para_inicio > 0:
                    time.sleep(tiempo_para_inicio)

                # Obtener Horario de las sesiones
                Debug.info("Orquestador", "Iniciando nuevo dia de operaciones...")
                try:
                    self.__actualizar_programacion()
                except Exception as e:
                    msg = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
                    self.__bitacora.registrar(msg)
                    self.__encender_todos_los_boxes()

            # Detener sesiones que ya terminaro
            for sesion in list(self.__sesiones_activas):
                if ahora >= sesion.horaTermino:
                    self.detenerProceso(sesion.nBox)
                    self.__sesiones_activas.remove(sesion)

            # Iniciar una sesion
            if self.__cola_programada and (self.__cola_programada[0][0] - datetime.now()).total_seconds() <= 0:
                proxima_hora, sesiones_proximas = self.__cola_programada[0]
                Debug.info("Orquestador", f"Llego la hora programada ({proxima_hora}). Verificando estado...")

                try:
                    sesiones_a_iniciar = [
                        sesion_programada for sesion_programada in sesiones_proximas
                        if self.__adaptador_clinico.confirmarSesion(sesion_programada)
                    ]
                except Exception as e:
                    msg = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
                    self.__bitacora.registrar(msg)
                    self.__encender_todos_los_boxes()
                    continue

                if sesiones_a_iniciar:
                    Debug.info("Orquestador", f"Confirmadas {len(sesiones_a_iniciar)} sesion(es) vigente(s).")
                    for sesion in sesiones_a_iniciar:
                        self.iniciarProceso(sesion.nBox, sesion.supervisorEmail)
                        self.__sesiones_activas.append(sesion)
                else:
                    Debug.info("Orquestador", "La(s) sesion(es) fueron cancelada(s).")

                try:
                    self.__actualizar_programacion()
                except Exception as e:
                    msg = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
                    self.__bitacora.registrar(msg)
                    self.__encender_todos_los_boxes()
                
                continue

            ahora = datetime.now()

            # Obtener el tiempo faltante para la proxima sesion
            tiempo_para_inicio = float('inf')
            if self.__cola_programada:
                proxima_hora, sesiones_proximas = self.__cola_programada[0]
                tiempo_para_inicio = (proxima_hora - ahora).total_seconds()

            # Obtener el tiempo faltante para terminar la proxima sesion acctiva
            tiempo_para_termino = float('inf')
            if self.__sesiones_activas:
                proximo_termino = min(s.horaTermino for s in self.__sesiones_activas)
                tiempo_para_termino = (proximo_termino - ahora).total_seconds()

            tiempo_restante = min(tiempo_para_inicio, tiempo_para_termino)

            # Caso; no se encontro una hora para programar o terminar
            if tiempo_restante == float('inf'):
                tiempo_a_fin = (self.__fin_operaciones - datetime.now()).total_seconds()
                if tiempo_a_fin > 0:
                    time.sleep(tiempo_a_fin) 
                continue

            if tiempo_restante > 0:
                tiempo_a_dormir = min(tiempo_restante, (self.__fin_operaciones - datetime.now()).total_seconds())
                if tiempo_a_dormir > 0:
                    time.sleep(tiempo_a_dormir)
                continue
