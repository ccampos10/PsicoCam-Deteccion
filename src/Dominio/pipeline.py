
# Remplazar por los scripts en donde se implementa cada filtro
from Dominio.Filtros.filtro import Filtro as IniTransmision
from Dominio.Filtros.filtro import Filtro as ObtenerAudio
from Dominio.Filtros.filtro import Filtro as Diarizacion
from Dominio.Filtros.filtro import Filtro as Transcripcion
from Dominio.Filtros.filtro import Filtro as ParametrosAcusticos
from Dominio.Filtros.filtro import Filtro as DiarizacionYTranscripcion
from Dominio.Filtros.filtro import Filtro as Llama
from Dominio.Filtros.filtro import Filtro as Clasificacion
# Remplazar por el adaptador de correo
from Interfaces.INotificacion import INotificacion
from Adaptadores.CorreoAdaptador import CorreoAdaptador
from Dominio.configuracionCorreo import cargarConfiguracionCorreo

class Pipeline:
    def __init__(self, nBox: int, supervisor: str, stop_event, notificador: INotificacion = None):
        self.__nBox = nBox
        self.__supervisor = supervisor
        self.__stop_event = stop_event
        self.__notificador = notificador

    def __continuar(self) -> bool:
        """Verifica si el orquestador indico que ya se debe de terminar el procedimiento"""
        return self.__stop_event.is_set()

    def __obtenerNotificador(self) -> INotificacion:
        if self.__notificador is not None:
            return self.__notificador
        configuracion = cargarConfiguracionCorreo()
        if configuracion is None:
            return None
        self.__notificador = CorreoAdaptador(configuracion)
        return self.__notificador

    @staticmethod
    def init(nBox: int, supervisor: str, stop_event, notificador: INotificacion = None):
        pl = Pipeline(nBox, supervisor, stop_event, notificador)
        pl.start()

    def start(self):

        """
        Indagar en como obtener el flujo de audio y video, hay que crear fragmentos de x segundos, o se puede trabajar con ellos en streaming.
        Es necesario generar una cola de procesamiento??
        """

        while not self.__continuar():
            # Iniciar transmision
            transmision = IniTransmision()
            transmision.process(self.__nBox)
            # transmision.data # Obtiene el objeto que hace referencia a la transmicion

            # Obtener canal de audio
            audio = ObtenerAudio()
            audio.process(transmision.data)
            # audio.data # Obtiene el objeto que hace referencia al audio en streaming

            # Realizar la diarizacion
            diarizacion = Diarizacion()
            diarizacion.process(audio.data)
            # diarizacion.data # Obtiene el objeto que hace referencia a la diarizacion

            # Realizar la transcripción
            transcripcion = Transcripcion()
            transcripcion.process(audio.data)
            # transcripcion.data # Obtiene el objeto que hace referencia a la transcripción

            # Obtener parametros acusticos
            parametrosAcusticos = ParametrosAcusticos()
            parametrosAcusticos.process(audio.data)
            # parametrosAcusticos.data # Obtiene el objeto que hace referencia a los parametros acusticos

            # Combina la diarizacion con la transcripción
            diarizacionYTranscripcion = DiarizacionYTranscripcion()
            diarizacionYTranscripcion.process(diarizacion.data, transcripcion.data)
            # parametrosAcusticos.data # Obtiene el objeto que hace referencia a los datos combinados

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
            if modeloClasificacion.data.existeAlerta:
                correo = INotificacion()
                correo.send(modeloClasificacion.data.alerta)


