from datetime import datetime
import time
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
from src.Dominio.Filtros.diarizacion import Diarizacion
from src.Dominio.Filtros.sincronizacion import Sincronizacion
from src.Dominio.Filtros.TranscribirAudio import TranscribirAudio
from src.Dominio.Filtros.parametrosAcusticos import ParametrosAcusticos
from src.Dominio.Filtros.contextoLlama import ContextoLlama
from src.Dominio.Filtros.clasificacion import Clasificacion
from src.Dominio.Filtros.FiltroNotificacion import FiltroNotificacion
from src.Dominio.Filtros.combinacion import Combinacion

from src.entidades.GrabarAudio import GrabadorAudio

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

    def __sincronizarHablantes(self, ventana, diarizacion, sincronizacion, segmentos):
        """Integra la diarizacion con la transcripcion (SCRUM-790).

        Devuelve (turnos, sinDiarizacion): turnos es una lista [{hablante: frase}]
        ordenada por tiempo y sinDiarizacion indica si hubo que recurrir al
        fallback, en el que el LLM atribuye cada frase por el contexto del prompt.
        """
        try:
            diarizacion.process(ventana)
            sincronizacion.process(segmentos, diarizacion.data)
            if sincronizacion.data:
                return list(sincronizacion.data), False
            Debug.info(f"Pipeline-{self.__nBox}", "La diarizacion no marco hablantes en este bloque", Debug.warning())
        except Exception as error:
            Debug.info(f"Pipeline-{self.__nBox}", f"Diarizacion no disponible: {error}", Debug.warning())
            diarizacion.reiniciar()

        # Fallback (SCRUM-790): sin etiquetas de hablante confiables. El prompt
        # del LLM indica que en la transcripcion hablan dos personas, el
        # profesional y el paciente, y que debe atribuir cada frase por contexto.
        turnos = [{"Sin identificar": s.texto} for s in segmentos]
        return turnos, True

    def start(self):
        """
        Indagar en como obtener el flujo de audio y video, hay que crear fragmentos de x segundos, o se puede trabajar con ellos en streaming.
        Es necesario generar una cola de procesamiento??
        """

        # Iniciar filtros
        prepararAudio = PrepararAudio()
        # diarizacion = Diarizacion()
        sincronizacion = Sincronizacion()
        from src.Adaptadores.FasterWhisperAdaptador import FasterWhisperAdaptador
        transcripcion = TranscribirAudio(nombreModelo="base", registroBitacora=self.__bitacora, creadorTranscriptor=FasterWhisperAdaptador)
        modeloLLM = ContextoLlama()
        combinacion = Combinacion()
        modeloClasificacion = Clasificacion(supervisor=self.__supervisor, nBox=self.__nBox, sinModelo=True)
        audio = ObtenerAudio()
        transmision = None
        # self.grabar = GrabadorAudio("captura_prepararAudio.wav", minimo_segundos=60) # SOLO PARA PRUEBAS

        if self.__fuente is None:
            transmision = ConexionStreaming(registroBitacora=self.__bitacora) # cargar este como el ultimo filtro, para que no se descarten tramas
            res = transmision.process(self.__nBox)
            if not res:
                self.__bitacora.registrar(usuario=f"Box-{self.__nBox}", error=SystemInfo("No se pudo iniciar la transmision", NivelError.GRAVE, datetime.now()))
                Debug.info(f"Pipeline-{self.__nBox}", "No se pudo iniciar la transmision", Debug.error())
                return
            Debug.info(f"Pipeline-{self.__nBox}", "Transmision iniciada")
            audio.process(transmision.data)
        else:
            audio.process(self.__fuente)
        descartes = 0

        while self.__continuar():
            if audio.data is None:
                if transmision is None:
                    break
                # Segundo intento
                transmision.process(self.__nBox)
                audio.process(transmision.data)
                if audio.data is None:
                    self.__bitacora.registrar(usuario=f"Box-{self.__nBox}", error=SystemInfo("Ocurrio un error al intentar obtener el audio", NivelError.GRAVE, datetime.now()))
                    Debug.info(f"Pipeline-{self.__nBox}", "Ocurrio un error al intentar obtener el audio", Debug.error())
                    break

            if transmision is not None:
                descartes_n = transmision.data.metricas().get("descartadas", 0)
                if descartes_n > descartes:
                    segundos = round((descartes_n - descartes) * 0.1, 1)
                    self.__bitacora.registrar(usuario=f"Box-{self.__nBox}", error=SystemInfo(f"Se descartaron {segundos} segundos de audio aproximadamente", NivelError.ADVERTENCIA, datetime.now()))
                    Debug.info(f"Pipeline-{self.__nBox}", f"Se descartaron {segundos} segundos de audio", Debug.warning())
                    descartes = descartes_n

            # Preparar el audio para el modelo de transcripcion (ventana dinamica con corte en pausas)
            prepararAudio.process(audio.data)
            self.__observar("PrepararAudio", prepararAudio.data)
            # prepararAudio.data # Obtiene el AudioPreparado listo para transcripcion, diarizacion y acustica

            # Si el bloque completo es silencio, se evita ejecutar diarizacion, transcripcion y LLM
            if prepararAudio.data is None or prepararAudio.data.esSilencio:
                continue
            # self.grabar.agregar(prepararAudio.data) # SOLO PARA PRUEBAS
            # self.grabar.agregarPitido() # Agregar pitido entre ventanas

            # Realizar la transcripción
            transcripcion.process(prepararAudio.data)
            self.__observar("TranscribirAudio", transcripcion.data)
            # transcripcion.data # Obtiene el objeto que hace referencia a la transcripción

            # Realizar la diarizacion y sincronizarla con la transcripcion (SCRUM-790).
            # Devuelve [{hablante: frase}] ordenado; si la diarizacion no esta
            # disponible, las frases van "Sin identificar" y el LLM las atribuye
            # por contexto (sinDiarizacion=True activa el prompt de fallback).
            # dic, sinDiarizacion = self.__sincronizarHablantes(
            #    prepararAudio.data, diarizacion, sincronizacion, transcripcion.data)
            fragmento = ""
            dic = []
            # s = segmento de audio
            #fragmento = " ".join(
            #    f"{hablante}: {frase}"
            #    for turno in dic
            #    for hablante, frase in turno.items())
            for s in transcripcion.data:
                # Por el momento nos saltamos la diarizacion
                dic.append({"Persona 2": s.texto})
                fragmento = f"{fragmento} {s.texto}"
            Debug.info(f"Pipeline-{self.__nBox}", fragmento, Debug.success())

            # Obtener parametros acusticos
            parametrosAcusticos = ParametrosAcusticos()
            parametrosAcusticos.process(prepararAudio.data)
            self.__observar("ParametrosAcusticos", parametrosAcusticos.data)
            Debug.info(f"Pipeline-{self.__nBox}", parametrosAcusticos.data)
            # parametrosAcusticos.data # Obtiene el objeto que hace referencia a los parametros acusticos

            # Obtener el contexto de la conversacion
            testLLM = os.getenv("MODELOLLM_TEST", "false").lower() == "true"
            modeloLLM.process(dic, test=testLLM, sinDiarizacion=True)
            self.__observar("ContextoLlama", modeloLLM.data)
            Debug.info(f"Pipeline-{self.__nBox}", modeloLLM.data)

            # Juntar parametros acusticos con el contexto detectado por el LLM
            combinacion.process(modeloLLM.data, parametrosAcusticos.data)
            self.__observar("Combinacion", combinacion.data)
            # combinacion.data sigue el formato {"parametros": {...}, "clasificacionLLM": {...}}

            # Aplicar el modelo de clasificacion
            modeloClasificacion.process({
                **combinacion.data,
                "fragmentoConversacion": fragmento,
            })
            self.__observar("Clasificacion", modeloClasificacion.data)
            Debug.info(f"Pipeline-{self.__nBox}", modeloClasificacion.data)

            # Notificar al supervisor usando el filtro correspondiente (SCRUM-417)
            if modeloClasificacion.data is not None:
                try:
                    filtroNotificacion = FiltroNotificacion(registroBitacora=self.__bitacora, registroAlerta=self.__alertas, notificador=self.__notificador)
                except Exception as e:
                    Debug.info(f"Pipeline-{self.__nBox}", str(e), Debug.error())
                    error = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
                    self.__bitacora.registrar(error)
                    return

                filtroNotificacion.process(modeloClasificacion.data)
                self.__observar("FiltroNotificacion", modeloClasificacion.data)