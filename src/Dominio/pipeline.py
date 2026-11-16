from datetime import datetime
import os
import atexit
from src.Dominio.debug import Debug

from src.Adaptadores.BitacoraAPI import BitacoraAPI
from src.entidades.SystemInfo import SystemInfo, NivelError
from src.Adaptadores.AlertasAPI import AlertasAPI

# Remplazar por los scripts en donde se implementa cada filtro
from src.Dominio.Filtros.ConexionStreaming import ConexionStreaming
from src.Dominio.Filtros.ObtenerAudio import ObtenerAudio
from src.Dominio.Filtros.PrepararAudio import PrepararAudio
from src.Dominio.Filtros.TranscribirAudio import TranscribirAudio
from src.Dominio.Filtros.parametrosAcusticos import ParametrosAcusticos
from src.Dominio.Filtros.alertaContexto import AlertaContexto
from src.Dominio.Filtros.contextoLlama import ContextoLlama, ErrorContextoLlama
from src.Dominio.Filtros.clasificacion import Clasificacion
from src.Dominio.Filtros.FiltroNotificacion import FiltroNotificacion
from src.Dominio.Filtros.combinacion import Combinacion

class Pipeline:
    def __init__(self, nBox: int, supervisor: str, stop_event,
                 fuente=None, bitacora=None, alertas=None, notificador=None, observador=None):
        self.__nBox = nBox
        self.__supervisor = supervisor
        self.__stop_event = stop_event
        self.__bitacora = bitacora or BitacoraAPI()
        self.__alertas = alertas or AlertasAPI()
        self.__fuente = fuente            # objeto con .tramas() o generador; si es None se usa ConexionStreaming
        self.__notificador = notificador  # si es None, FiltroNotificacion usa el correo real
        self.__observador = observador    # callable(etapa: str, dato) para trazar el flujo

    def __observar(self, etapa: str, dato):
        if self.__observador is not None:
            self.__observador(etapa, dato)

    def __continuar(self) -> bool:
        """Verifica si el orquestador indico que ya se debe de terminar el procedimiento"""
        return self.__stop_event is None or not self.__stop_event.is_set()

    @staticmethod
    def init(nBox: int, supervisor: str, stop_event):
        pl = Pipeline(nBox, supervisor, stop_event)
        atexit.register(pl.stop)
        pl.start()

    def stop(self):
        Debug.info(f"Pipeline-{self.__nBox}", "Deteniendo proceso...")
        if hasattr(self, "grabar") and self.grabar is not None:
            self.grabar.cerrar()

    def start(self):
        """
        Indagar en como obtener el flujo de audio y video, hay que crear fragmentos de x segundos, o se puede trabajar con ellos en streaming.
        Es necesario generar una cola de procesamiento??
        """

        # Iniciar filtros
        prepararAudio = PrepararAudio()
        from src.Adaptadores.FasterWhisperAdaptador import FasterWhisperAdaptador
        transcripcion = TranscribirAudio(
            nombreModelo=os.getenv("WHISPER_MODEL", "large-v3"),
            registroBitacora=self.__bitacora,
            creadorTranscriptor=FasterWhisperAdaptador,
        )
        modeloLLM = ContextoLlama()
        combinacion = Combinacion()
        generadorAlertaContexto = AlertaContexto(
            supervisor=self.__supervisor,
            nBox=self.__nBox,
        )
        audio = ObtenerAudio()
        transmision = None
        # self.grabar = GrabadorAudio("captura_prepararAudio.wav", minimo_segundos=60) # SOLO PARA PRUEBAS

        if self.__fuente is None:
            transmision = ConexionStreaming(
                registroBitacora=self.__bitacora,
                stop_event=self.__stop_event,
            ) # cargar este como el ultimo filtro, para que no se descarten tramas
            res = transmision.process(self.__nBox)
            if not res:
                if not self.__continuar():
                    return
                try:
                    self.__bitacora.registrar(usuario=f"Box-{self.__nBox}", error=SystemInfo("No se pudo iniciar la transmision", NivelError.GRAVE, datetime.now()))
                except Exception as e:
                    Debug.info(f"Pipeline-{self.__nBox}", f"No se pudo registrar en bitacora: {str(e)}", Debug.warning())
                Debug.info(f"Pipeline-{self.__nBox}", "No se pudo iniciar la transmision", Debug.error())
                return
            Debug.info(f"Pipeline-{self.__nBox}", "Transmision iniciada")
            audio.process(transmision.data)
        else:
            audio.process(self.__fuente)
        descartes = 0

        while self.__continuar():
            if audio.data is None or transmision.data is None or transmision.data.metricas().get("leyendoAudio", False) is False or transmision.data.estaActivo() is False:
                if transmision is None:
                    break
                # Segundo intento
                transmision.process(self.__nBox)
                audio.process(transmision.data)
                if audio.data is None:
                    try:
                        self.__bitacora.registrar(usuario=f"Box-{self.__nBox}", error=SystemInfo("Ocurrio un error al intentar obtener el audio", NivelError.GRAVE, datetime.now()))
                    except Exception as e:
                        Debug.info(f"Pipeline-{self.__nBox}", f"No se pudo registrar en bitacora: {str(e)}", Debug.warning())
                    Debug.info(f"Pipeline-{self.__nBox}", "Ocurrio un error al intentar obtener el audio", Debug.error())
                    break

            if transmision is not None and transmision.data is not None:
                try:
                    descartes_n = transmision.data.metricas().get("descartadas", 0)
                    if descartes_n > descartes:
                        segundos = round((descartes_n - descartes) * 0.1, 1)
                        try:
                            self.__bitacora.registrar(usuario=f"Box-{self.__nBox}", error=SystemInfo(f"Se descartaron {segundos} segundos de audio aproximadamente", NivelError.ADVERTENCIA, datetime.now()))
                        except Exception as e:
                            Debug.info(f"Pipeline-{self.__nBox}", f"No se pudo registrar en bitacora: {str(e)}", Debug.warning())
                        Debug.info(f"Pipeline-{self.__nBox}", f"Se descartaron {segundos} segundos de audio", Debug.warning())
                        descartes = descartes_n
                except Exception as e:
                    Debug.info(f"Pipeline-{self.__nBox}", "Ocurrio un error con la conexion de streaming")
                    continue

            # Preparar el audio para el modelo de transcripcion (ventana dinamica con corte en pausas)
            try:
                prepararAudio.process(audio.data)
            except Exception as e:
                Debug.info(f"Pipeline-{self.__nBox}", "Ocurio un error inesperado al intentar obtener la ventana de audio.", Debug.error())
                try:
                    self.__bitacora.registrar(usuario=f"Box-{self.__nBox}", error=SystemInfo("Ocurio un error inesperado al intentar obtener la ventana de audio.", NivelError.GRAVE, datetime.now()))
                except Exception as e:
                    Debug.info(f"Pipeline-{self.__nBox}", f"No se pudo registrar en bitacora: {str(e)}", Debug.warning())
                continue
            self.__observar("PrepararAudio", prepararAudio.data)
            # prepararAudio.data queda listo para transcripcion y analisis acustico.

            # Si el bloque completo es silencio, se evita ejecutar transcripcion y LLM.
            if prepararAudio.data is None or prepararAudio.data.esSilencio:
                continue
            # self.grabar.agregar(prepararAudio.data) # SOLO PARA PRUEBAS
            # self.grabar.agregarPitido() # Agregar pitido entre ventanas

            # Realizar la transcripción
            transcripcion.process(prepararAudio.data)
            self.__observar("TranscribirAudio", transcripcion.data)
            if not transcripcion.data:
                Debug.info(
                    f"Pipeline-{self.__nBox}",
                    "Whisper no produjo texto para esta ventana; se continua con la siguiente.",
                    Debug.warning(),
                )
                continue
            # transcripcion.data # Obtiene el objeto que hace referencia a la transcripción

            # La diarizacion no forma parte del despliegue institucional actual.
            # El LLM recibe las frases como intervenciones del paciente y aplica
            # el prompt de contexto configurado para este flujo.
            fragmento = ""
            dic = []
            for s in transcripcion.data:
                texto = s.texto
                if not isinstance(texto, str) or not texto.strip():
                    continue
                dic.append({"Paciente": texto})
                fragmento = f"{fragmento} {texto}"
            if not dic:
                Debug.info(
                    f"Pipeline-{self.__nBox}",
                    "Whisper solo produjo texto vacio; se continua con la siguiente ventana.",
                    Debug.warning(),
                )
                continue
            Debug.info(f"Pipeline-{self.__nBox}", fragmento, Debug.success())

            # Obtener parametros acusticos
            parametrosAcusticos = ParametrosAcusticos()
            parametrosAcusticos.process(prepararAudio.data)
            self.__observar("ParametrosAcusticos", parametrosAcusticos.data)
            Debug.info(f"Pipeline-{self.__nBox}", parametrosAcusticos.data)
            # parametrosAcusticos.data # Obtiene el objeto que hace referencia a los parametros acusticos

            # Obtener el contexto de la conversacion
            testLLM = os.getenv("MODELOLLM_TEST", "false").lower() == "true"
            try:
                modeloLLM.process(dic, test=testLLM, sinDiarizacion=True)
            except ErrorContextoLlama as error:
                Debug.info(
                    f"Pipeline-{self.__nBox}",
                    f"No se pudo analizar el contexto con Ollama: {error}",
                    Debug.error(),
                )
                try:
                    self.__bitacora.registrar(
                        usuario=f"Box-{self.__nBox}",
                        error=SystemInfo(
                            f"No se pudo analizar el contexto con Ollama: {error}",
                            NivelError.GRAVE,
                            datetime.now(),
                        ),
                    )
                except Exception as bitacora_error:
                    Debug.info(
                        f"Pipeline-{self.__nBox}",
                        f"No se pudo registrar en bitacora: {str(bitacora_error)}",
                        Debug.warning(),
                    )
                self.__observar("ContextoLlama", None)
                continue
            self.__observar("ContextoLlama", modeloLLM.data)
            Debug.info(f"Pipeline-{self.__nBox}", modeloLLM.data)

            # Juntar parametros acusticos con el contexto detectado por el LLM
            combinacion.process(modeloLLM.data, parametrosAcusticos.data)
            self.__observar("Combinacion", combinacion.data)
            # combinacion.data sigue el formato {"parametros": {...}, "clasificacionLLM": {...}}

            # Generar la alerta exclusivamente desde el contexto entregado por
            # el LLM. No se carga ni ejecuta un clasificador supervisado.
            generadorAlertaContexto.process({
                **combinacion.data,
                "fragmentoConversacion": fragmento,
            })
            self.__observar("AlertaContexto", generadorAlertaContexto.data)
            Debug.info(f"Pipeline-{self.__nBox}", generadorAlertaContexto.data)

            # Notificar al supervisor usando el filtro correspondiente (SCRUM-417)
            if generadorAlertaContexto.data is not None:
                try:
                    filtroNotificacion = FiltroNotificacion(registroBitacora=self.__bitacora, registroAlerta=self.__alertas, notificador=self.__notificador)
                except Exception as e:
                    Debug.info(f"Pipeline-{self.__nBox}", str(e), Debug.error())
                    error = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
                    try:
                        self.__bitacora.registrar(error)
                    except Exception as bitacora_error:
                        Debug.info(f"Pipeline-{self.__nBox}", f"No se pudo registrar en bitacora: {str(bitacora_error)}", Debug.warning())
                    return

                filtroNotificacion.process(generadorAlertaContexto.data)
                self.__observar("FiltroNotificacion", generadorAlertaContexto.data)
