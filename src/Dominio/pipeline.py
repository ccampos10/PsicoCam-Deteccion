import time
import atexit
from src.Dominio.debug import Debug

from src.Adaptadores.BitacoraMongo import BitacoraMongo

# Remplazar por los scripts en donde se implementa cada filtro
from Dominio.Filtros.ConexionStreaming import ConexionStreaming
from Dominio.Filtros.ObtenerAudio import ObtenerAudio
from Dominio.Filtros.PrepararAudio import PrepararAudio
from Dominio.Filtros.TranscribirAudio import TranscribirAudio
from Dominio.Filtros.diarizacion import Diarizacion
from Dominio.Filtros.parametrosAcusticos import ParametrosAcusticos
from Dominio.Filtros.sincronizacion import Sincronizacion
from Dominio.Filtros.contextoLlama import ContextoLlama
from Dominio.Filtros.clasificacion import Clasificacion

from Dominio.configuracionCorreo import cargarConfiguracionCorreo
from Adaptadores.CorreoAdaptador import CorreoAdaptador
from Interfaces.INotificacion import INotificacion


class Pipeline:
    def __init__(self, nBox: int, supervisor: str, stop_event, notificador: INotificacion = None):
        self.__nBox = nBox
        self.__supervisor = supervisor
        self.__stop_event = stop_event
        self.__bitacora = BitacoraMongo()
        self.__notificador = notificador

    def __continuar(self) -> bool:
        """Verifica si el orquestador indico que ya se debe de terminar el procedimiento"""
        return self.__stop_event is None or not self.__stop_event.is_set()

    @staticmethod
    def init(nBox: int, supervisor: str, stop_event, notificador: INotificacion = None):
        pl = Pipeline(nBox, supervisor, stop_event, notificador)
        atexit.register(pl.stop)
        pl.start()

    def __obtenerNotificador(self) -> INotificacion:
        if self.__notificador is not None:
            return self.__notificador
        configuracion = cargarConfiguracionCorreo()
        if configuracion is None:
            return None
        self.__notificador = CorreoAdaptador(configuracion)
        return self.__notificador

    def stop(self):
        Debug.info(f"Pipeline-{self.__nBox}", "Deteniendo proceso...")
        if self.__obs:
            self.__obs.detener(self.__nBox)
        time.sleep(5)
        if self.__streaming:
            self.__streaming.detener()

    def start(self):
        """
        Indagar en como obtener el flujo de audio y video, hay que crear fragmentos de x segundos, o se puede trabajar con ellos en streaming.
        Es necesario generar una cola de procesamiento??
        """
        # Iniciar transmision y filtros con estado una sola vez por sesion del box
        conexionStreaming = ConexionStreaming()
        obtenerAudio = ObtenerAudio()
        prepararAudio = PrepararAudio()
        diarizacion = Diarizacion()
        transcribirAudio = TranscribirAudio()
        parametrosAcusticos = ParametrosAcusticos()
        sincronizacion = Sincronizacion()
        modeloLLM = ContextoLlama()
        # El modelo de clasificacion (.joblib) se carga una sola vez por sesion.
        clasificacion = Clasificacion(supervisor=self.__supervisor, nBox=self.__nBox)

        conexionStreaming.process(self.__nBox)
        # conexionStreaming.data # Obtiene el objeto que hace referencia a la transmision

        # Obtener canal de audio
        obtenerAudio.process(conexionStreaming.data)
        # obtenerAudio.data # Obtiene el objeto que hace referencia al audio en streaming

        while self.__continuar():
            if obtenerAudio.data is None:
                conexionStreaming.process(self.__nBox)
                obtenerAudio.process(conexionStreaming.data)
                if obtenerAudio.data is None:
                    break

            # Preparar el audio para el modelo de transcripcion (ventana dinamica con corte en pausas)
            prepararAudio.process(obtenerAudio.data)
            # prepararAudio.data # Obtiene el AudioPreparado listo para transcripcion, diarizacion y acustica

            if prepararAudio.data is None:
                continue

            # Si el bloque completo es silencio, se evita ejecutar diarizacion, transcripcion y LLM
            if prepararAudio.data.esSilencio:
                continue

            # Realizar la diarizacion sobre el mismo bloque AudioPreparado
            diarizacion.process(prepararAudio.data.tramas)
            # diarizacion.data # Lista de marcas [{hora: persona}]

            # Realizar la transcripcion
            transcribirAudio.process(prepararAudio.data)
            # transcribirAudio.data # Lista de SegmentoTranscripcion

            # Obtener parametros acusticos sobre el mismo bloque AudioPreparado
            parametrosAcusticos.process(prepararAudio.data.audio)
            # parametrosAcusticos.data # Diccionario de parametros acusticos

            # Combina la diarizacion con la transcripcion
            transcripciones = [{segmento.inicio: segmento.texto}
                               for segmento in transcribirAudio.data]
            sincronizacion.process(transcripciones, diarizacion.data)
            # sincronizacion.data # Lista de turnos [{persona: frase}]

            if not sincronizacion.data:
                continue

            # Obtener el contexto de la conversacion
            modeloLLM.process(sincronizacion.data)
            # modeloLLM.data # Diccionario de indicadores booleanos

            # Texto de la ventana para dejar trazabilidad en la alerta.
            fragmento = " ".join(f"{hablante}: {frase}"
                                 for turno in sincronizacion.data
                                 for hablante, frase in turno.items())

            # Aplicar el modelo de clasificacion: recibe un solo diccionario con
            # el contexto verbal y los parametros acusticos.
            alerta = clasificacion.process({
                "clasificacionLLM": modeloLLM.data,
                "parametros": parametrosAcusticos.data or {},
                "fragmentoConversacion": fragmento,
            })
            # clasificacion.data # Instancia de Alerta o None

            if alerta is not None:
                notificador = self.__obtenerNotificador()
                if notificador is not None:
                    notificador.send(alerta)
