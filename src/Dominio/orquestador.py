import time
from datetime import datetime
from Interfaces.IHorarioClinico import IHorarioClinico
from Interfaces.IHorarioOperacion import IHorarioOperacion
from entidades.SesionClinica import SesionClinica
from .gestorProcesos import GestorProcesos

class Orquestador:
    def __init__(self, adaptador_clinico: IHorarioClinico, adaptador_operativo: IHorarioOperacion, cantidad_boxes: int = 5):
        self.__adaptador_clinico = adaptador_clinico
        self.__adaptador_operativo = adaptador_operativo
        self.__cantidad_boxes = cantidad_boxes
        self.__inicio_operaciones: datetime = None
        self.__fin_operaciones: datetime = None
        self.__cola_programada: list[tuple[datetime, list[SesionClinica]]] = []
        self.__sesiones_activas: list[SesionClinica] = []
        self.__gestorProcesos = GestorProcesos()

    def iniciarProceso(self, nBox: int, supervisor: str):
        print(f"[Orquestador] Iniciando proceso para el BOX {nBox}")
        self.__gestorProcesos.iniciar_proceso(nBox, supervisor)

    def detenerProceso(self, nBox: int):
        print(f"[Orquestador] Deteniendo proceso para el BOX {nBox}")
        self.__gestorProcesos.detener_proceso(nBox)

    def __actualizar_programacion(self, horarios: list[SesionClinica] = None) -> list:
        if horarios is None:
            horarios = self.__adaptador_clinico.obtenerHorarioDiario()

        if horarios is None:
            return None

        sesiones_por_hora = {}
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
        print("[Orquestador] Fallo de la API. Activando todos los boxes por seguridad.")
        for sesion in list(self.__sesiones_activas):
             self.detenerProceso(sesion.nBox)
        self.__sesiones_activas.clear()

        for box in range(1, self.__cantidad_boxes + 1):
            self.iniciarProceso(box, "emergencia")
            sesion_emergencia = SesionClinica(datetime.now(), self.__fin_operaciones, box, "emergencia")
            self.__sesiones_activas.append(sesion_emergencia)
        
        self.__cola_programada = []

    def ejecutar(self):
        self.__inicio_operaciones, self.__fin_operaciones = self.__adaptador_operativo.obtenerHorario()
        print(f"[Orquestador] Operaciones definidas desde {self.__inicio_operaciones} hasta {self.__fin_operaciones}")

        estado_horarios = self.__actualizar_programacion()
        
        if estado_horarios is None:
            self.__encender_todos_los_boxes()

        while True:
            ahora = datetime.now()

            if ahora >= self.__fin_operaciones:
                print("[Orquestador] Fin de operaciones. Deteniendo procesos activos...")
                for sesion in self.__sesiones_activas:
                    self.detenerProceso(sesion.nBox)
                self.__sesiones_activas.clear()
                self.__cola_programada.clear()

                self.__inicio_operaciones, self.__fin_operaciones = self.__adaptador_operativo.obtenerHorario()
                print(f"[Orquestador] Nuevas operaciones: {self.__inicio_operaciones} a {self.__fin_operaciones}")
                
                tiempo_para_inicio = (self.__inicio_operaciones - datetime.now()).total_seconds()
                if tiempo_para_inicio > 0:
                    time.sleep(tiempo_para_inicio)
                
                print("[Orquestador] Iniciando nuevo dia de operaciones...")
                estado_nuevo_dia = self.__actualizar_programacion()
                if estado_nuevo_dia is None:
                    self.__encender_todos_los_boxes()
                continue

            for sesion in list(self.__sesiones_activas):
                if ahora >= sesion.horaTermino:
                    self.detenerProceso(sesion.nBox)
                    self.__sesiones_activas.remove(sesion)

            ahora_actualizado = datetime.now()
            
            tiempo_para_inicio = float('inf')
            if self.__cola_programada:
                proxima_hora, sesiones_proximas = self.__cola_programada[0]
                tiempo_para_inicio = (proxima_hora - ahora_actualizado).total_seconds()

            tiempo_para_termino = float('inf')
            if self.__sesiones_activas:
                proximo_termino = min(s.horaTermino for s in self.__sesiones_activas)
                tiempo_para_termino = (proximo_termino - ahora_actualizado).total_seconds()

            tiempo_restante = min(tiempo_para_inicio, tiempo_para_termino)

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

            if self.__cola_programada and (self.__cola_programada[0][0] - datetime.now()).total_seconds() <= 0:
                proxima_hora, sesiones_proximas = self.__cola_programada[0]
                print(f"\n[Orquestador] Llego la hora programada ({proxima_hora}). Verificando estado...")
                
                horarios_actualizados = self.__adaptador_clinico.obtenerHorarioDiario()

                if horarios_actualizados is None:
                    self.__encender_todos_los_boxes()
                else:
                    sesiones_a_iniciar = [
                        sesion_programada for sesion_programada in sesiones_proximas
                        if any(h_act.nBox == sesion_programada.nBox and h_act.horaInicio == proxima_hora for h_act in horarios_actualizados)
                    ]

                    if sesiones_a_iniciar:
                        print(f"[Orquestador] Confirmadas {len(sesiones_a_iniciar)} sesion(es) vigente(s).")
                        for sesion in sesiones_a_iniciar:
                            self.iniciarProceso(sesion.nBox, sesion.supervisorEmail)
                            self.__sesiones_activas.append(sesion)
                    else:
                        print("[Orquestador] La(s) sesion(es) fueron cancelada(s).")

                    self.__actualizar_programacion(horarios_actualizados)
