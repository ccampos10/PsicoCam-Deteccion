from datetime import datetime
import time
import os
import atexit
from src.Dominio.debug import Debug

from src.Adaptadores.BitacoraMongo import BitacoraMongo
from src.entidades.SystemInfo import SystemInfo, NivelError
from src.Adaptadores.AlertasMongo import AlertasMongo

# Remplazar por los scripts en donde se implementa cada filtro
from src.Dominio.Filtros.ConexionStreaming import ConexionStreaming
from src.Dominio.Filtros.ObtenerAudio import ObtenerAudio
from src.Dominio.Filtros.PrepararAudio import PrepararAudio
from src.Dominio.Filtros.diarizacion import Diarizacion, DiarizadorStreaming
from src.Dominio.Filtros.TranscribirAudio import TranscribirAudio
from src.Dominio.Filtros.parametrosAcusticos import ParametrosAcusticos
from src.Dominio.Filtros.contextoLlama import ContextoLlama
from src.Dominio.Filtros.clasificacion import Clasificacion
from src.Dominio.Filtros.FiltroNotificacion import FiltroNotificacion
from src.Dominio.Filtros.combinacion import Combinacion

from src.entidades.GrabarAudio import GrabadorAudio
from src.Interfaces.ITransporteAudiovisual import ErrorTransporte

class Pipeline:
    def __init__(self, nBox: int, supervisor: str, stop_event):
        self.__nBox = nBox
        self.__supervisor = supervisor
        self.__stop_event = stop_event
        self.__bitacora = BitacoraMongo()
        self.__alertas = AlertasMongo()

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
        # diarizacion = Diarizacion()
        from src.Adaptadores.FasterWhisperAdaptador import FasterWhisperAdaptador
        transcripcion = TranscribirAudio(nombreModelo="small", registroBitacora=self.__bitacora, creadorTranscriptor=FasterWhisperAdaptador)
        modeloLLM = ContextoLlama()
        combinacion = Combinacion()
        modeloClasificacion = Clasificacion(supervisor=self.__supervisor, nBox=self.__nBox, sinModelo=True)
        audio = ObtenerAudio()
        transmision = ConexionStreaming(registroBitacora=self.__bitacora) # cargar este como el ultimo filtro, para que no se descarten tramas
        # self.grabar = GrabadorAudio("captura_prepararAudio.wav", minimo_segundos=60) # SOLO PARA PRUEBAS

        res = None
        while res is None:
            res = transmision.process(self.__nBox)
        if not res:
            self.__bitacora.registrar(usuario=f"Box-{self.__nBox}", error=SystemInfo("No se pudo iniciar la transmision", NivelError.GRAVE, datetime.now()))
            Debug.info(f"Pipeline-{self.__nBox}", "No se pudo iniciar la transmision", Debug.error())
            return
        else:
            Debug.info(f"Pipeline-{self.__nBox}", "Transmision iniciada")

        audio.process(transmision.data)
        descartes = 0

        while self.__continuar():
            if audio.data is None:
                # Segundo intento
                transmision.process(self.__nBox)
                audio.process(transmision.data)
                if audio.data is None:
                    self.__bitacora.registrar(usuario=f"Box-{self.__nBox}", error=SystemInfo("Ocurrio un error al intentar obtener el audio", NivelError.GRAVE, datetime.now()))
                    Debug.info(f"Pipeline-{self.__nBox}", "Ocurrio un error al intentar obtener el audio", Debug.error())
                    continue

            descartes_n = transmision.data.metricas().get("descartadas", 0)
            if descartes_n > descartes:
                self.__bitacora.registrar(usuario=f"Box-{self.__nBox}", error=SystemInfo(f"Se descartaron {(descartes_n- descartes)*0,1} segundos de audio aproximadamente", NivelError.ADVERTENCIA, datetime.now()))
                Debug.info(f"Pipeline-{self.__nBox}", f"Se descartaron {(descartes_n- descartes)*0,1} tramas de audio", Debug.warning())
                descartes = descartes_n

            # Preparar el audio para el modelo de transcripcion (ventana dinamica con corte en pausas)
            try:
                prepararAudio.process(audio.data)
            except ErrorTransporte as error:
                Debug.info(f"Pipeline-{self.__nBox}",
                           f"Audio interrumpido durante la ventana: {error}. Reconectando...",
                           Debug.warning())
                # No mezclar la ventana incompleta con audio de otra conexion.
                prepararAudio.limpiarBuffer()
                transmision.data.cerrar()
                audio.data = None
                descartes = 0
                if self.__stop_event is not None:
                    self.__stop_event.wait(2)
                else:
                    time.sleep(2)
                continue
            # prepararAudio.data # Obtiene el AudioPreparado listo para transcripcion, diarizacion y acustica

            # Si el bloque completo es silencio, se evita ejecutar diarizacion, transcripcion y LLM
            if prepararAudio.data is None or prepararAudio.data.esSilencio:
                continue
            # self.grabar.agregar(prepararAudio.data) # SOLO PARA PRUEBAS
            # self.grabar.agregarPitido() # Agregar pitido entre ventanas

            # Realizar la diarizacion
            # # en process, por cada trama que llega
            # diarizacion.process(prepararAudio.data)
            # Debug.info(f"Pipeline-{self.__nBox}", diarizacion.data)
            # # diarizacion.data # Obtiene el objeto que hace referencia a la diarizacion


            # Realizar la transcripción
            transcripcion.process(prepararAudio.data)
            # transcripcion.data # Obtiene el objeto que hace referencia a la transcripción
            fragmento = ""
            dic = []
            # s = segmento de audio
            for s in transcripcion.data:
                texto = s.texto.strip()
                if not texto:
                    continue
                # Por el momento nos saltamos la diarizacion
                dic.append({"Persona 2": texto})
                fragmento = f"{fragmento} {texto}"
            if not dic:
                Debug.info(f"Pipeline-{self.__nBox}",
                           "Ventana sin texto reconocido; no se analiza y se espera la siguiente.",
                           Debug.warning())
                continue
            Debug.info(f"Pipeline-{self.__nBox}", fragmento, Debug.success())

            # Obtener parametros acusticos
            parametrosAcusticos = ParametrosAcusticos()
            parametrosAcusticos.process(prepararAudio.data)
            Debug.info(f"Pipeline-{self.__nBox}", parametrosAcusticos.data)
            # parametrosAcusticos.data # Obtiene el objeto que hace referencia a los parametros acusticos

            # # Combina la diarizacion con la transcripción
            # diarizacionYTranscripcion = Sincronizacion()
            # diarizacionYTranscripcion = DiarizacionYTranscripcion()
            # diarizacionYTranscripcion.process(diarizacion.data, transcripcion.data)
            # # diarizacionYTranscripcion.data # Obtiene el objeto que hace referencia a los datos combinados

            # # Obtener el contexto de la conversacion
            testLLM = os.getenv("MODELOLLM_TEST", "false").lower() == "true"
            modeloLLM.process(dic, test=testLLM)
            Debug.info(f"Pipeline-{self.__nBox}", modeloLLM.data)

            # Juntar parametros acusticos con el contexto detectado por el LLM
            combinacion.process(modeloLLM.data, parametrosAcusticos.data)
            # combinacion.data sigue el formato {"parametros": {...}, "clasificacionLLM": {...}}

            # # Aplicar el modelo de clasificacion
            # fragmento = " ".join(f"{hablante}: {frase}"
            #                      for turno in sincronizacion.data
            #                      for hablante, frase in turno.items())
            modeloClasificacion.process({
                **combinacion.data,
                "fragmentoConversacion": fragmento,
            })
            Debug.info(f"Pipeline-{self.__nBox}", modeloClasificacion.data)

            # Notificar al supervisor usando el filtro correspondiente (SCRUM-417)
            if modeloClasificacion.data is not None:
                try:
                    filtroNotificacion = FiltroNotificacion(registroBitacora=self.__bitacora, registroAlerta = self.__alertas)
                except Exception as e:
                    Debug.info(f"Pipeline-{self.__nBox}", str(e), Debug.error())
                    error = SystemInfo(str(e), NivelError.GRAVE, datetime.now())
                    self.__bitacora.registrar(error)
                    return

                filtroNotificacion.process(modeloClasificacion.data)
