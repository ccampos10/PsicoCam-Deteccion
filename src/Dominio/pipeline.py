import time
import atexit
from src.Dominio.debug import Debug

from src.Adaptadores.BitacoraMongo import BitacoraMongo

# Remplazar por los scripts en donde se implementa cada filtro
from Dominio.Filtros.ConexionStreaming import ConexionStreaming
from Dominio.Filtros.ObtenerAudio import ObtenerAudio
from Dominio.Filtros.PrepararAudio import PrepararAudio
from Dominio.Filtros.TranscribirAudio import TranscribirAudio
from Dominio.Filtros.filtro import Filtro as Diarizacion
from Dominio.Filtros.parametrosAcusticos import ParametrosAcusticos
from Dominio.Filtros.filtro import Filtro as DiarizacionYTranscripcion
from Dominio.Filtros.filtro import Filtro as Llama
from Dominio.Filtros.filtro import Filtro as Clasificacion
from Dominio.Filtros.FiltroNotificacion import FiltroNotificacion

from Adaptadores.CorreoAdaptador import CorreoAdaptador
from Dominio.configuracionCorreo import cargarConfiguracionCorreo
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
        transcribirAudio = TranscribirAudio()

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
            diarizacion = Diarizacion()
            diarizacion.process(prepararAudio.data)
            # diarizacion.data # Obtiene el objeto que hace referencia a la diarizacion

            # Realizar la transcripcion
            transcribirAudio.process(prepararAudio.data)
            # transcribirAudio.data # Obtiene la lista de SegmentoTranscripcion

            # Obtener parametros acusticos sobre el mismo bloque AudioPreparado
            parametrosAcusticos = ParametrosAcusticos()
            parametrosAcusticos.process(prepararAudio.data)
            # parametrosAcusticos.data # Obtiene el objeto que hace referencia a los parametros acusticos

            # Combina la diarizacion con la transcripcion
            diarizacionYTranscripcion = DiarizacionYTranscripcion()
            diarizacionYTranscripcion.process(diarizacion.data, transcribirAudio.data)
            # diarizacionYTranscripcion.data # Obtiene el objeto que hace referencia a los datos combinados

            # Obtener el contexto de la conversacion
            modeloLLM = Llama(diarizacionYTranscripcion.data)
            modeloLLM.process()
            """
            modeloLLM.data
            Se espera una estructura parecida a:
            {
                identificado: VD o RS o nada
                fragmentoDeInteres: Fragmento de la conversacion en string
                # en caso de RS
                nivelPlanificacion: Alto o Medio o Bajo
            }
            """
            # Aplicar el modelo de clasificacion
            modeloClasificacion = Clasificacion()
            modeloClasificacion.process(modeloLLM.data, parametrosAcusticos.data, self.__supervisor)
            """
            modeloClasificacion.data
            Se espera una estructura parecida a:
            {
                existeAlerta: True o False
                alerta: instancia de Alerta
            }
            """
            alerta_a_notificar = (
                modeloClasificacion.data.alerta
                if getattr(modeloClasificacion.data, "existeAlerta", False)
                else None
            )

            # Notificar al supervisor usando el filtro correspondiente (SCRUM-417)
            filtroNotificacion = FiltroNotificacion(self.__obtenerNotificador())
            filtroNotificacion.process(alerta_a_notificar)
