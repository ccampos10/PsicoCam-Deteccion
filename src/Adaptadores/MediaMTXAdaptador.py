import random
import socket
import threading
from datetime import datetime

from src.Interfaces.IStreaming import IStreaming
from src.Interfaces.ITransporteAudiovisual import ErrorTransporte
from src.Interfaces.IRegistroBitacora import IRegistroBitacora
from src.Interfaces.IConsumidorAudiovisual import IConsumidorAudiovisual
from src.Adaptadores.Transporte.TransporteFFmpeg import TransporteFFmpeg
from src.entidades.SystemInfo import SystemInfo, NivelError
from src.entidades.TramaAudiovisual import TramaAudiovisual
from src.entidades.ConfiguracionBoxMediaMTX import ProtocoloMediaMTX
from src.entidades.EstadoConexionMediaMTX import EstadoBoxMediaMTX, EstadoConexion
from src.entidades.OpcionesMediaMTX import OpcionesMediaMTX
from src.Dominio.debug import Debug

MAXIMO_ERRORES_CONSUMIDOR = 5


class MediaMTXAdaptador(IStreaming):
    """Adaptador que recibe en vivo el audio de los boxes desde MediaMTX.

    El audio viaja incrustado como pista dentro del video que envian las
    camaras, pero este proyecto solo trata esa pista de audio (el video se
    descarta en ffmpeg): la senal entregada esta lista para los modelos de
    transcripcion de voz y analisis acustico.

    SCRUM-506: cada box se suscribe con los parametros de red de su
        ``ConfiguracionBoxMediaMTX`` (IP, puerto, canal, protocolo y credenciales).
        Si el protocolo primario falla de forma sostenida, se prueba el de respaldo
        del mismo servidor (SRT <-> RTSP) sin intervencion del operador.
    SCRUM-507: por cada box mantiene abierto un hilo de suscripcion que lee el
        audio de forma continua y entrega bloques PCM a los
        consumidores registrados (motores ASR y analisis acustico).
    SCRUM-508: ante la perdida de senal reabre la suscripcion automaticamente con
        retardo progresivo y aleatorio, registrando cada interrupcion en bitacora.
    """

    def __init__(self, configuraciones: dict, registroBitacora: IRegistroBitacora = None,
                 opciones: OpcionesMediaMTX = None,
                 creadorTransporte=None,
                 consumidores: list = None,
                 fabrica=None):
        self.__configuraciones = dict(configuraciones or {})
        self.__registroBitacora = registroBitacora
        self.__opciones = opciones or OpcionesMediaMTX()
        # Compatibilidad: antes se inyectaba FabricaTransporte; ahora el unico
        # transporte es ffmpeg (solo audio). Se acepta un objeto con .crear(),
        # un callable (config, opciones) o None (creacion directa).
        self.__creadorTransporte = creadorTransporte if creadorTransporte is not None else fabrica
        self.__estados = {nBox: EstadoBoxMediaMTX(nBox) for nBox in self.__configuraciones}
        self.__hilos = {}
        self.__senales = {}
        self.__transportes = {}
        self.__alternativa = {}
        self.__consumidoresPorBox = {nBox: [] for nBox in self.__configuraciones}
        self.__consumidoresGlobales = list(consumidores or [])
        self.__bloqueo = threading.RLock()

    @property
    def opciones(self) -> OpcionesMediaMTX:
        return self.__opciones

    @property
    def boxes(self) -> list:
        return list(self.__configuraciones.keys())

    def boxesOperativos(self) -> list:
        return [nBox for nBox in self.boxes
                if self.estado(nBox).estado == EstadoConexion.CONECTADO]

    # --- IStreaming ---------------------------------------------------------

    def conectar(self, nBox: int):
        """Abre el canal de red del box y devuelve el transporte ya establecido."""
        config = self.__configuracion(nBox)
        if config is None:
            return None
        transporte = self.__transportes.get(nBox)
        if transporte is not None and transporte.estaActivo():
            return transporte
        return self.__abrirTransporte(nBox, config)

    def iniciar(self, nBox: int = None):
        """Inicia la suscripcion continua del box indicado o de todos los boxes."""
        boxes = list(self.__configuraciones.keys()) if nBox is None else [nBox]
        resultados = [self.__iniciarBox(caja) for caja in boxes]
        return all(resultados) if resultados else False

    def detener(self, nBox: int = None):
        """Detiene la suscripcion del box indicado o de todos los boxes."""
        if nBox is None:
            return self.detenerTodos()
        with self.__bloqueo:
            senal = self.__senales.get(nBox)
            if senal is not None:
                senal.set()
            transporte = self.__transportes.pop(nBox, None)
            self.__hilos.pop(nBox, None)
            estado = self.__estados.get(nBox)
        if transporte is not None:
            transporte.cerrar()
        if senal is not None:
            senal.wait(3.0)
        if estado is not None:
            estado.marcar(EstadoConexion.DETENIDO, "suscripcion detenida por el operador")
        return True

    def detenerTodos(self):
        for nBox in list(self.__configuraciones.keys()):
            self.detener(nBox)
        return True

    # --- consumo de la senal -------------------------------------------------

    def suscribir(self, consumidor: IConsumidorAudiovisual, nBox: int = None):
        """Registra un consumidor de la senal. Sin ``nBox`` recibe todos los boxes."""
        if consumidor is None:
            return False
        with self.__bloqueo:
            if nBox is None:
                if not any(c is consumidor for c in self.__consumidoresGlobales):
                    self.__consumidoresGlobales.append(consumidor)
            else:
                if nBox not in self.__consumidoresPorBox:
                    self.__consumidoresPorBox[nBox] = []
                if not any(c is consumidor for c in self.__consumidoresPorBox[nBox]):
                    self.__consumidoresPorBox[nBox].append(consumidor)
        return True

    def desuscribir(self, consumidor: IConsumidorAudiovisual, nBox: int = None):
        with self.__bloqueo:
            if nBox is None:
                self.__consumidoresGlobales = [c for c in self.__consumidoresGlobales
                                               if c is not consumidor]
                for lista in self.__consumidoresPorBox.values():
                    lista[:] = [c for c in lista if c is not consumidor]
                return True
            lista = self.__consumidoresPorBox.get(nBox)
            if lista is not None:
                lista[:] = [c for c in lista if c is not consumidor]
        return True

    def estado(self, nBox: int) -> EstadoBoxMediaMTX:
        return self.__estados.setdefault(nBox, EstadoBoxMediaMTX(nBox))

    def estados(self) -> dict:
        return dict(self.__estados)

    def transporte(self, nBox: int):
        return self.__transportes.get(nBox)

    def urlActiva(self, nBox: int) -> str:
        transporte = self.__transportes.get(nBox)
        if transporte is not None:
            return transporte.url
        config = self.__configuraciones.get(nBox)
        return config.url if config else None

    # --- logica interna ------------------------------------------------------

    def __configuracion(self, nBox: int):
        config = self.__configuraciones.get(nBox)
        if config is None:
            self.__registrar(f"No existe configuracion de MediaMTX para el Box {nBox}",
                             NivelError.GRAVE)
            return None
        if not config.esValida:
            self.__registrar(f"Configuracion invalida de MediaMTX para el Box {nBox}: "
                             f"{config.errorValidacion}", NivelError.GRAVE)
            return None
        return config

    def __iniciarBox(self, nBox: int) -> bool:
        if self.__configuracion(nBox) is None:
            return False
        with self.__bloqueo:
            senal = self.__senales.get(nBox)
            if senal is not None and not senal.is_set():
                hilo = self.__hilos.get(nBox)
                if hilo is not None and hilo.is_alive():
                    return True
            senal = threading.Event()
            self.__senales[nBox] = senal
            self.estado(nBox).marcar(EstadoConexion.CONECTANDO, "iniciando suscripcion")
            hilo = threading.Thread(target=self.__bucleSuscripcion,
                                    args=(nBox, senal),
                                    name=f"mediamtx-box{nBox}", daemon=True)
            self.__hilos[nBox] = hilo
        hilo.start()
        self.__registrar(f"Box {nBox}: iniciando suscripcion de MediaMTX", NivelError.INFORMACION)
        return True

    def __bucleSuscripcion(self, nBox: int, senal: threading.Event):
        estado = self.estado(nBox)
        espera = self.__opciones.delayInicialReconexion
        while not senal.is_set():
            transporte = self.conectar(nBox)
            if transporte is None:
                if self.__opciones.maxIntentos and estado.intentos >= self.__opciones.maxIntentos:
                    estado.marcar(EstadoConexion.ERROR,
                                  f"se agotaron los {self.__opciones.maxIntentos} intentos de conexion")
                    self.__registrar(
                        f"Box {nBox}: se agotaron los intentos de conexion con MediaMTX",
                        NivelError.GRAVE)
                    break
                if not self.__esperar(senal, espera):
                    break
                espera = self.__siguienteEspera(espera)
                continue

            if estado.caidas > 0:
                estado.marcarReconexion()
                self.__registrar(
                    f"Box {nBox}: senal de MediaMTX restablecida en {transporte.url} "
                    f"via {transporte.nombre}", NivelError.INFORMACION)
            else:
                self.__registrar(
                    f"Box {nBox}: suscripcion activa en {transporte.url} "
                    f"via {transporte.nombre}", NivelError.INFORMACION)
            estado.marcarConexion(transporte.url, transporte.nombre,
                                  alternativa=self.__alternativa.get(nBox, False))
            espera = self.__opciones.delayInicialReconexion

            terminoSinError = True
            try:
                for trama in transporte.tramas():
                    if senal.is_set():
                        break
                    self.__entregar(nBox, trama)
            except ErrorTransporte as error:
                terminoSinError = False
                estado.marcarCaida(error.mensaje)
                self.__registrar(f"Box {nBox}: se perdio la senal de MediaMTX ({error.mensaje})",
                                 NivelError.ADVERTENCIA)
            except Exception as error:
                terminoSinError = False
                estado.marcarCaida(f"falla inesperada leyendo el flujo: {error}")
                self.__registrar(f"Box {nBox}: falla inesperada leyendo MediaMTX: {error}",
                                 NivelError.GRAVE)
            finally:
                with self.__bloqueo:
                    if self.__transportes.get(nBox) is transporte:
                        del self.__transportes[nBox]
                transporte.cerrar()

            if senal.is_set():
                break
            if terminoSinError:
                estado.marcarCaida("MediaMTX cerro el flujo del box de forma inesperada")
                self.__registrar(f"Box {nBox}: MediaMTX cerro el flujo del box",
                                 NivelError.ADVERTENCIA)
            if not self.__esperar(senal, espera):
                break
            espera = self.__siguienteEspera(espera)

        estado.marcar(EstadoConexion.DETENIDO, "suscripcion finalizada")

    def __abrirTransporte(self, nBox: int, config):
        estado = self.estado(nBox)
        usandoAlternativa = self.__alternativa.get(nBox, False)
        if not usandoAlternativa and config.urlAlternativa and \
                estado.intentos >= self.__opciones.intentosAntesDeAlternativa:
            configAlternativa = config.conProtocolo(config.protocoloAlternativo)
            self.__alternativa[nBox] = True
            estado.marcarIntento(EstadoConexion.RECONECTANDO,
                                 f"protocolo {config.protocolo.upper()} sin respuesta; "
                                 f"se intenta el de respaldo {config.protocoloAlternativo.upper()}")
            self.__registrar(
                f"Box {nBox}: {config.protocolo.upper()} no entrega señal; se cambia a "
                f"{config.protocoloAlternativo.upper()} ({config.urlAlternativa})",
                NivelError.ADVERTENCIA)
            config = configAlternativa
        elif not usandoAlternativa:
            self.__alternativa[nBox] = False

        if estado.intentos == 0 and estado.caidas == 0:
            estado.marcar(EstadoConexion.CONECTANDO, f"conectando a {config.url}")
        else:
            estado.marcarIntento(EstadoConexion.RECONECTANDO, f"reconectando a {config.url}")

        if self.__opciones.probeTcp:
            self.__sondaTcp(config)

        try:
            transporte = self.__crearTransporte(config, self.__opciones)
            transporte.abrir()
        except ErrorTransporte as error:
            estado.marcarIntento(EstadoConexion.RECONECTANDO, error.mensaje)
            self.__registrar(f"Box {nBox}: no se pudo abrir {config.url} ({error.mensaje})",
                             NivelError.ADVERTENCIA)
            raise Exception()
            # return None
        except Exception as error:
            estado.marcarIntento(EstadoConexion.RECONECTANDO, f"falla inesperada: {error}")
            self.__registrar(f"Box {nBox}: falla inesperada al abrir {config.url}: {error}",
                             NivelError.GRAVE)
            return None

        with self.__bloqueo:
            anterior = self.__transportes.get(nBox)
            self.__transportes[nBox] = transporte
        if anterior is not None and anterior is not transporte:
            anterior.cerrar()
        return transporte

    def __crearTransporte(self, config, opciones):
        """Crea el transporte ffmpeg (solo audio) para el box.

        Acepta la inyeccion legacy de FabricaTransporte (objeto con .crear) o
        un callable (config, opciones); por defecto instancia TransporteFFmpeg.
        """
        creador = self.__creadorTransporte
        if creador is None:
            return TransporteFFmpeg(config, opciones)
        if hasattr(creador, "crear"):
            return creador.crear(config, opciones)
        return creador(config, opciones)

    def __sondaTcp(self, config):
        """Comprueba que el puerto del servidor MediaMTX responda antes de lanzar ffmpeg.

        Solo tiene sentido en RTSP: SRT viaja sobre UDP, donde no existe forma
        de comprobar la recepcion de un saludo sin abrir la sesion completa.
        """
        if config.protocolo != ProtocoloMediaMTX.RTSP:
            return True
        try:
            with socket.create_connection((config.host, config.puertoDe(config.protocolo)),
                                          timeout=self.__opciones.timeoutConexion):
                return True
        except OSError as error:
            self.__registrar(
                f"Box {config.nBox}: sin respuesta de {config.host}:"
                f"{config.puertoDe(config.protocolo)} ({error})", NivelError.ADVERTENCIA)
            return False

    def __entregar(self, nBox: int, trama: TramaAudiovisual):
        estado = self.estado(nBox)
        estado.marcarRecepcion(trama)
        with self.__bloqueo:
            consumidores = list(self.__consumidoresPorBox.get(nBox, ())) + \
                list(self.__consumidoresGlobales)
        if not consumidores:
            return
        errores = 0
        for consumidor in consumidores:
            try:
                consumidor.recibir(trama)
            except Exception as error:
                errores += 1
                if errores <= MAXIMO_ERRORES_CONSUMIDOR:
                    self.__registrar(
                        f"Box {nBox}: el consumidor {type(consumidor).__name__} fallo "
                        f"procesando la trama: {error}", NivelError.GRAVE)
                elif errores == MAXIMO_ERRORES_CONSUMIDOR + 1:
                    self.__registrar(
                        f"Box {nBox}: se silencian los errores del consumidor "
                        f"{type(consumidor).__name__}", NivelError.ADVERTENCIA)

    def __esperar(self, senal: threading.Event, segundos: float) -> bool:
        """Espera interrumpible. Devuelve False si el bucle debe abandonarse."""
        if segundos <= 0:
            return not senal.is_set()
        return not senal.wait(segundos)

    def __siguienteEspera(self, espera: float) -> float:
        siguiente = min(self.__opciones.delayMaximoReconexion,
                        max(espera, 0.1) * self.__opciones.factorReconexion)
        if self.__opciones.jitter > 0:
            siguiente += random.uniform(-self.__opciones.jitter,
                                        self.__opciones.jitter) * siguiente
        return max(0.0, siguiente)

    def __registrar(self, descripcion: str, nivel: NivelError):
        info = SystemInfo(descripcion, nivel, datetime.now())
        if self.__registroBitacora is not None:
            try:
                self.__registroBitacora.registrar(info)
            except Exception:
                pass
        
        nivel_debug = None
        if nivel == NivelError.GRAVE:
            nivel_debug = Debug.error()
        elif nivel == NivelError.ADVERTENCIA:
            nivel_debug = Debug.warning()
        elif nivel == NivelError.INFORMACION:
            nivel_debug = Debug.information()
        Debug.info("MediaMTX", descripcion, nivel_debug)