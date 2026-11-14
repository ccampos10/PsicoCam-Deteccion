import time
from datetime import datetime, timedelta
from src.entidades.SesionClinica import SesionClinica
from src.Dominio.debug import Debug
from src.entidades.SystemInfo import SystemInfo, NivelError
from src.Adaptadores.scrapingSMILE import ScrapingSMILE
from src.Adaptadores.MockHorarioClinico import MockHorarioClinico
from src.Adaptadores.HorarioOpAPI import HorarioOpAPI
from src.Adaptadores.BitacoraAPI import BitacoraAPI
from src.Dominio.gestorProcesos import GestorProcesos
from src.Dominio.startMediaMTX import MediaMTX


class Orquestador:
    INTERVALO_SUPERVISION_PROCESOS = 1.0
    INTERVALO_REINICIO_INICIAL = 1.0
    INTERVALO_REINICIO_MAXIMO = 30.0
    TIEMPO_ESTABLE_PARA_REINICIAR_CONTADOR = 60.0

    def __init__(
        self,
        boxs_controlados: list,
        adaptador_clinico=None,
        adaptador_operativo=None,
        bitacora=None,
        gestor_procesos=None,
        mediamtx=None,
    ):
        self.__boxs_controlados = list(boxs_controlados)
        self.__inicio_operaciones: datetime = None
        self.__fin_operaciones: datetime = None
        self.__cola_programada: list[tuple[datetime, list[SesionClinica]]] = []
        self.__sesiones_activas: list[SesionClinica] = []
        self.__sesiones_evaluadas: set[tuple] = set()
        self.__estadoReinicio: dict[int, dict] = {}

        self.__bitacora = bitacora if bitacora is not None else BitacoraAPI()
        self.__adaptador_clinico = adaptador_clinico or MockHorarioClinico()
        self.__adaptador_operativo = adaptador_operativo if adaptador_operativo is not None else HorarioOpAPI()
        self.__gestorProcesos = gestor_procesos or GestorProcesos(registroBitacora=self.__bitacora)
        self.__mediamtx = mediamtx or MediaMTX()
        try:
            self.__mediamtx.iniciarMediaMTX()
        except Exception as e:
            try:
                self.__bitacora.registrar(e)
            except Exception as bitacora_error:
                Debug.info("Orquestador", f"No se pudo registrar en bitacora: {str(bitacora_error)}", Debug.warning())
            Debug.info("Orquestador", getattr(e, "descripcion", str(e)), Debug.error())
            raise

    @staticmethod
    def __clave_sesion(sesion: SesionClinica) -> tuple:
        return (
            sesion.nBox,
            sesion.horaInicio,
            sesion.horaTermino,
            sesion.supervisorEmail,
            sesion.nCita,
        )

    def iniciarProceso(self, nBox: int, supervisor: str) -> bool:
        Debug.info("Orquestador", f"Iniciando proceso para el BOX {nBox}")
        try:
            self.__gestorProcesos.iniciar_proceso(nBox, supervisor)
            estado = self.__estadoReinicio.setdefault(
                nBox,
                {"fallos": 0, "iniciadoEn": None, "proximoReinicio": None},
            )
            estado["iniciadoEn"] = time.monotonic()
            estado["proximoReinicio"] = None
            return True
        except Exception:
            return False

    def detenerProceso(self, nBox: int):
        Debug.info("Orquestador", f"Deteniendo proceso para el BOX {nBox}")
        self.__gestorProcesos.detener_proceso(nBox)
        self.__estadoReinicio.pop(nBox, None)

    @classmethod
    def __esperaReinicio(cls, fallos: int) -> float:
        potencia = min(max(fallos - 1, 0), 5)
        return min(cls.INTERVALO_REINICIO_MAXIMO, cls.INTERVALO_REINICIO_INICIAL * (2 ** potencia))

    def __registrarProcesoCaido(self, nBox: int, espera: float):
        descripcion = (
            f"El proceso del BOX-{nBox} finalizo inesperadamente; "
            f"se intentara reiniciar en {espera:.0f} segundo(s)."
        )
        try:
            self.__bitacora.registrar(
                SystemInfo(descripcion, NivelError.ADVERTENCIA, datetime.now())
            )
        except Exception as error:
            Debug.info(
                "Orquestador",
                f"No se pudo registrar en bitacora: {str(error)}",
                Debug.warning(),
            )
        Debug.info("Orquestador", descripcion, Debug.warning())

    def __supervisarProcesos(self):
        if not self.__sesiones_activas:
            return

        try:
            procesos_activos = self.__gestorProcesos.listar_streamings()
        except Exception as error:
            Debug.info(
                "Orquestador",
                f"No se pudo consultar el estado de los procesos: {str(error)}",
                Debug.error(),
            )
            return

        ahora = time.monotonic()
        for sesion in self.__sesiones_activas:
            nBox = sesion.nBox
            proceso = procesos_activos.get(nBox)
            estado = self.__estadoReinicio.get(nBox)
            if proceso is not None and proceso.get("activo", False):
                if (
                    estado is not None
                    and estado["fallos"] > 0
                    and estado["iniciadoEn"] is not None
                    and ahora - estado["iniciadoEn"] >= self.TIEMPO_ESTABLE_PARA_REINICIAR_CONTADOR
                ):
                    estado["fallos"] = 0
                continue

            if estado is None:
                estado = {
                    "fallos": 1,
                    "iniciadoEn": None,
                    "proximoReinicio": ahora + self.__esperaReinicio(1),
                }
                self.__estadoReinicio[nBox] = estado
                self.__registrarProcesoCaido(nBox, self.__esperaReinicio(1))
                continue

            if estado["iniciadoEn"] is not None:
                estado["iniciadoEn"] = None
                estado["fallos"] += 1
                espera = self.__esperaReinicio(estado["fallos"])
                estado["proximoReinicio"] = ahora + espera
                self.__registrarProcesoCaido(nBox, espera)
                continue

            if ahora < estado["proximoReinicio"]:
                continue

            if not self.iniciarProceso(nBox, sesion.supervisorEmail):
                estado["fallos"] += 1
                espera = self.__esperaReinicio(estado["fallos"])
                estado["proximoReinicio"] = ahora + espera
                Debug.info(
                    "Orquestador",
                    f"No se pudo reiniciar el BOX-{nBox}; nuevo intento en {espera:.0f} segundo(s).",
                    Debug.error(),
                )

    def __configurar_horario_operacion(self):
        try:
            inicio, fin = self.__adaptador_operativo.obtenerHorario()
            ahora = datetime.now()
            Debug.info("Orquestador", f"Operaciones definidas desde {inicio} hasta {fin}")
        except Exception as e:
            ahora = datetime.now()
            estado_http = getattr(getattr(e, "response", None), "status_code", None)
            if estado_http == 401:
                Debug.info(
                    "Orquestador",
                    "La API rechazo las credenciales (HTTP 401); se omite la bitacora remota.",
                    Debug.error(),
                    onlyOnVerbose=False,
                )
            else:
                msg = SystemInfo(str(e), NivelError.GRAVE, ahora)
                try:
                    self.__bitacora.registrar(msg)
                except Exception as bitacora_error:
                    Debug.info("Orquestador", f"No se pudo registrar en bitacora: {str(bitacora_error)}", Debug.warning())
                Debug.info("Orquestador", str(e), Debug.error())
            Debug.info(
                "Orquestador",
                "Configurando el horario de operacion en 9:00 a 22:00",
                Debug.warning(),
                onlyOnVerbose=False,
            )
            inicio = ahora.replace(hour=9, minute=0, second=0, microsecond=0)
            fin = ahora.replace(hour=22, minute=0, second=0, microsecond=0)

        # Si el horario devuelto o el fallback ya terminó respecto a la hora actual,
        # desplazar al día siguiente para evitar bucles infinitos al cierre de jornada.
        if fin <= inicio:
            fin = inicio + timedelta(hours=13)
        while fin <= ahora:
            inicio += timedelta(days=1)
            fin += timedelta(days=1)

        self.__inicio_operaciones = inicio
        self.__fin_operaciones = fin

    def __actualizar_programacion(self, horarios: list[SesionClinica] = None) -> list:
        if horarios is None:
            horarios = self.__adaptador_clinico.obtenerHorarioDiario()
        if horarios is None:
            return None

        ahora = datetime.now()
        claves_activas = {self.__clave_sesion(s) for s in self.__sesiones_activas}
        sesiones_por_hora: dict[datetime, list[SesionClinica]] = {}

        for sesion in horarios:
            # Filtrar boxes que no están bajo control de este orquestador
            if sesion.nBox not in self.__boxs_controlados:
                continue
            # Filtrar sesiones con duración inválida (<= 0) o que ya terminaron
            if sesion.horaTermino <= sesion.horaInicio or sesion.horaTermino <= ahora:
                continue
            # Filtrar sesiones que inician fuera del horario de operación actual
            if self.__fin_operaciones and sesion.horaInicio >= self.__fin_operaciones:
                continue
            # Evitar reprogramar sesiones que ya están activas o ya fueron evaluadas hoy
            clave = self.__clave_sesion(sesion)
            if clave in claves_activas or clave in self.__sesiones_evaluadas:
                continue

            if sesion.horaInicio not in sesiones_por_hora:
                sesiones_por_hora[sesion.horaInicio] = []
            sesiones_por_hora[sesion.horaInicio].append(sesion)

        self.__cola_programada = [
            (hora, sesiones) for hora, sesiones in sorted(sesiones_por_hora.items())
        ]
        return self.__cola_programada

    def __encender_todos_los_boxes(self):
        Debug.info("Orquestador", "Encendiendo todos los boxes...", Debug.warning())
        Debug.info("Orquestador", "Hay que modificar la logica de encender todos los boxes. Recordatorio!!!", Debug.error())
        self.__gestorProcesos.detener_todos()
        self.__estadoReinicio.clear()
        self.__sesiones_activas.clear()

        ahora = datetime.now()
        for box in self.__boxs_controlados:
            if self.iniciarProceso(box, "emergencia"):
                sesion_emergencia = SesionClinica(ahora, self.__fin_operaciones, box, "emergencia")
                self.__sesiones_activas.append(sesion_emergencia)

        self.__cola_programada = []

    def parar(self):
        self.__gestorProcesos.detener_todos()
        self.__estadoReinicio.clear()
        self.__mediamtx.detener()

    def ejecutar(self):
        self.__configurar_horario_operacion()

        # Si aún no inicia la jornada, esperar antes de consultar la programación del día
        ahora = datetime.now()
        if ahora < self.__inicio_operaciones:
            tiempo_para_inicio = (self.__inicio_operaciones - ahora).total_seconds()
            if tiempo_para_inicio > 0:
                time.sleep(tiempo_para_inicio)

        try:
            self.__actualizar_programacion()
        except Exception as e:
            msg = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
            try:
                self.__bitacora.registrar(msg)
            except Exception as bitacora_error:
                Debug.info("Orquestador", f"No se pudo registrar en bitacora: {str(bitacora_error)}", Debug.warning())
            self.__encender_todos_los_boxes()

        while True:
            ahora = datetime.now()

            # Esperar hasta iniciar operación
            if ahora < self.__inicio_operaciones:
                tiempo_para_inicio = (self.__inicio_operaciones - ahora).total_seconds()
                if tiempo_para_inicio > 0:
                    time.sleep(tiempo_para_inicio)
                continue

            # Finalización del horario de operación
            if ahora >= self.__fin_operaciones:
                Debug.info("Orquestador", "Fin de operaciones. Deteniendo procesos activos...")
                self.__gestorProcesos.detener_todos()
                self.__estadoReinicio.clear()
                self.__sesiones_activas.clear()
                self.__cola_programada.clear()
                self.__sesiones_evaluadas.clear()

                self.__configurar_horario_operacion()

                tiempo_para_inicio = (self.__inicio_operaciones - datetime.now()).total_seconds()
                if tiempo_para_inicio > 0:
                    time.sleep(tiempo_para_inicio)

                Debug.info("Orquestador", "Iniciando nuevo dia de operaciones...")
                try:
                    self.__actualizar_programacion()
                except Exception as e:
                    msg = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
                    try:
                        self.__bitacora.registrar(msg)
                    except Exception as bitacora_error:
                        Debug.info("Orquestador", f"No se pudo registrar en bitacora: {str(bitacora_error)}", Debug.warning())
                    self.__encender_todos_los_boxes()
                continue

            # Detener sesiones que ya terminaron
            for sesion in list(self.__sesiones_activas):
                if ahora >= sesion.horaTermino:
                    self.detenerProceso(sesion.nBox)
                    self.__sesiones_activas.remove(sesion)

            self.__supervisarProcesos()

            # Iniciar sesiones cuya hora programada ya llegó (o sesiones en curso detectadas)
            if self.__cola_programada and (self.__cola_programada[0][0] - datetime.now()).total_seconds() <= 0:
                proxima_hora, sesiones_proximas = self.__cola_programada.pop(0)
                Debug.info("Orquestador", f"Llego la hora programada ({proxima_hora}). Verificando estado...")

                for sesion_prog in sesiones_proximas:
                    self.__sesiones_evaluadas.add(self.__clave_sesion(sesion_prog))

                try:
                    sesiones_a_iniciar = [
                        sesion_programada for sesion_programada in sesiones_proximas
                        if self.__adaptador_clinico.confirmarSesion(sesion_programada)
                    ]
                except Exception as e:
                    msg = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
                    try:
                        self.__bitacora.registrar(msg)
                    except Exception as bitacora_error:
                        Debug.info("Orquestador", f"No se pudo registrar en bitacora: {str(bitacora_error)}", Debug.warning())
                    self.__encender_todos_los_boxes()
                    continue

                if sesiones_a_iniciar:
                    Debug.info("Orquestador", f"Confirmadas {len(sesiones_a_iniciar)} sesion(es) vigente(s).")
                    for sesion in sesiones_a_iniciar:
                        # Si el box ya tiene una sesión activa solapada, detenerla primero
                        # para que el nuevo proceso asigne el supervisor correcto y no colisione.
                        for activa in list(self.__sesiones_activas):
                            if activa.nBox == sesion.nBox:
                                Debug.info(
                                    "Orquestador",
                                    f"Reemplazando sesion activa solapada en BOX {sesion.nBox}",
                                    Debug.warning(),
                                )
                                self.detenerProceso(activa.nBox)
                                self.__sesiones_activas.remove(activa)

                        if self.iniciarProceso(sesion.nBox, sesion.supervisorEmail):
                            self.__sesiones_activas.append(sesion)
                else:
                    Debug.info("Orquestador", "La(s) sesion(es) fueron cancelada(s).")

                try:
                    self.__actualizar_programacion()
                except Exception as e:
                    msg = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
                    try:
                        self.__bitacora.registrar(msg)
                    except Exception as bitacora_error:
                        Debug.info("Orquestador", f"No se pudo registrar en bitacora: {str(bitacora_error)}", Debug.warning())
                    self.__encender_todos_los_boxes()

                continue

            ahora = datetime.now()

            # Obtener el tiempo faltante para la próxima sesión
            tiempo_para_inicio = float("inf")
            if self.__cola_programada:
                proxima_hora, _ = self.__cola_programada[0]
                tiempo_para_inicio = max(0.0, (proxima_hora - ahora).total_seconds())

            # Obtener el tiempo faltante para terminar la próxima sesión activa
            tiempo_para_termino = float("inf")
            if self.__sesiones_activas:
                proximo_termino = min(s.horaTermino for s in self.__sesiones_activas)
                tiempo_para_termino = max(0.0, (proximo_termino - ahora).total_seconds())

            tiempo_para_supervision = (
                self.INTERVALO_SUPERVISION_PROCESOS
                if self.__sesiones_activas
                else float("inf")
            )
            tiempo_restante = min(
                tiempo_para_inicio,
                tiempo_para_termino,
                tiempo_para_supervision,
            )

            # no quedan sesiones programadas ni activas en el día
            if tiempo_restante == float("inf"):
                tiempo_a_fin = (self.__fin_operaciones - datetime.now()).total_seconds()
                if tiempo_a_fin > 0:
                    time.sleep(tiempo_a_fin)
                continue

            if tiempo_restante > 0:
                tiempo_a_dormir = min(tiempo_restante, (self.__fin_operaciones - datetime.now()).total_seconds())
                if tiempo_a_dormir > 0:
                    time.sleep(tiempo_a_dormir)
                continue
