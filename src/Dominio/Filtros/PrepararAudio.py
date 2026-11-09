import os
from datetime import datetime
from collections.abc import Iterable, Iterator
import numpy as np

from src.Dominio.Filtros.filtro import Filtro
from src.entidades.TramaAudiovisual import TramaAudiovisual
from src.entidades.AudioPreparado import AudioPreparado


def crearPrepararAudio(duracionVentanaSegundos: float = None,
                       muestreoObjetivo: int = AudioPreparado.MUESTREO_WHISPER,
                       duracionMinimaSegundos: float = None,
                       duracionMaximaSegundos: float = None,
                       duracionPausaCorteSegundos: float = None,
                       umbralSilencioRms: float = None):
    return PrepararAudio(
        duracionVentanaSegundos=duracionVentanaSegundos,
        muestreoObjetivo=muestreoObjetivo,
        duracionMinimaSegundos=duracionMinimaSegundos,
        duracionMaximaSegundos=duracionMaximaSegundos,
        duracionPausaCorteSegundos=duracionPausaCorteSegundos,
        umbralSilencioRms=umbralSilencioRms,
    )


class PrepararAudio(Filtro):
    """Filtro que transforma el flujo de TramaAudiovisual en un bloque AudioPreparado
    listo para el modelo de transcripcion Whisper.
    Consume del generador vivo expuesto por ``ObtenerAudio.data`` hasta completar
    una ventana temporal dinamica guiada por pausas de voz (por defecto objetivo de
    6.0s, minimo 4.0s y maximo 10.0s) sin cerrar el flujo de streaming ni cortar
    palabras a la mitad. Convierte los bytes PCM s16le (int16 little-endian) a un
    arreglo numpy float32 normalizado en [-1.0, 1.0], mezcla a mono si hubiera mas
    de un canal y remuestrea a 16000 Hz si fuese necesario.
    """

    DURACION_MINIMA_POR_DEFECTO = 4.0
    DURACION_VENTANA_POR_DEFECTO = 6.0
    DURACION_MAXIMA_POR_DEFECTO = 10.0
    DURACION_PAUSA_CORTE_POR_DEFECTO = 0.40
    DURACION_PAUSA_TEMPRANA_POR_DEFECTO = 0.55
    VENTANA_BUSQUEDA_VALLE_SEGUNDOS = 1.2
    UMBRAL_SILENCIO_RMS_POR_DEFECTO = 0.010
    MINIMO_TRAMAS_VOZ_ACTIVA = 4
    TRAMAS_PRE_ROLL_VOZ = 3
    MAX_SALTO_TEMPORAL_SEGUNDOS = 0.75
    MUESTREO_OBJETIVO = 16000
    FACTOR_NORMALIZACION_S16LE = 32768.0

    def __init__(self, duracionVentanaSegundos: float = None,
                 muestreoObjetivo: int = MUESTREO_OBJETIVO,
                 duracionMinimaSegundos: float = None,
                 duracionMaximaSegundos: float = None,
                 duracionPausaCorteSegundos: float = None,
                 umbralSilencioRms: float = None):
        if duracionVentanaSegundos is None:
            duracionVentanaSegundos = self.__leerDecimalEntorno(
                "AUDIO_VENTANA_SEGUNDOS", self.DURACION_VENTANA_POR_DEFECTO
            )
        if duracionMinimaSegundos is None:
            duracionMinimaSegundos = self.__leerDecimalEntorno(
                "AUDIO_VENTANA_MIN_SEGUNDOS", min(self.DURACION_MINIMA_POR_DEFECTO, float(duracionVentanaSegundos))
            )
        if duracionMaximaSegundos is None:
            duracionMaximaSegundos = self.__leerDecimalEntorno(
                "AUDIO_VENTANA_MAX_SEGUNDOS", max(self.DURACION_MAXIMA_POR_DEFECTO, float(duracionVentanaSegundos))
            )
        if duracionPausaCorteSegundos is None:
            duracionPausaCorteSegundos = self.__leerDecimalEntorno(
                "AUDIO_PAUSA_CORTE_SEGUNDOS", self.DURACION_PAUSA_CORTE_POR_DEFECTO
            )
        if umbralSilencioRms is None:
            umbralSilencioRms = self.__leerDecimalEntorno(
                "AUDIO_UMBRAL_SILENCIO_RMS", self.UMBRAL_SILENCIO_RMS_POR_DEFECTO
            )

        self.__duracionVentana = max(0.1, float(duracionVentanaSegundos))
        self.__duracionMinima = max(0.1, min(float(duracionMinimaSegundos), self.__duracionVentana))
        self.__duracionMaxima = max(self.__duracionVentana, float(duracionMaximaSegundos))
        self.__duracionPausaCorte = max(0.1, float(duracionPausaCorteSegundos))
        self.__umbralSilencioRms = max(0.0005, float(umbralSilencioRms))
        self.__muestreoObjetivo = max(8000, int(muestreoObjetivo))
        self.__bufferTramas: list[TramaAudiovisual] = []
        self.__data: AudioPreparado = None

    @property
    def data(self) -> AudioPreparado:
        return self.__data

    @data.setter
    def data(self, valor: AudioPreparado):
        self.__data = valor

    @property
    def duracionVentana(self) -> float:
        return self.__duracionVentana

    @property
    def duracionMinima(self) -> float:
        return self.__duracionMinima

    @property
    def duracionMaxima(self) -> float:
        return self.__duracionMaxima

    @property
    def umbralSilencioRms(self) -> float:
        return self.__umbralSilencioRms

    def limpiarBuffer(self):
        """Limpia las tramas remanentes almacenadas entre ventanas."""
        self.__bufferTramas.clear()

    def process(self, data) -> AudioPreparado:
        if data is None and not self.__bufferTramas:
            self.__data = None
            return None

        # Si se pasa un objeto con .tramas() directamente, obtenemos su iterador
        if hasattr(data, "tramas") and callable(data.tramas):
            data = data.tramas()

        tramas, tieneVozActiva = self.__recolectarVentana(data)
        if not tramas:
            self.__data = None
            return None

        primeraTrama = tramas[0]
        ultimaTrama = tramas[-1]

        nBox = primeraTrama.nBox
        muestreoOrigen = primeraTrama.muestreo or self.__muestreoObjetivo
        canalesOrigen = max(1, primeraTrama.canales or 1)
        tiempoInicio = primeraTrama.tiempo
        tiempoFin = ultimaTrama.tiempo + ultimaTrama.duracionAudio
        fechaInicio = datetime.now()

        bufferBytes = b"".join(t.audio for t in tramas if t.hayAudio)
        if not bufferBytes:
            self.__data = None
            return None

        audioFloat32 = self.__convertirPcmS16leAFloat32(
            bufferBytes=bufferBytes,
            canales=canalesOrigen,
            muestreoOrigen=muestreoOrigen,
            muestreoDestino=self.__muestreoObjetivo,
        )

        self.__data = AudioPreparado(
            nBox=nBox,
            audio=audioFloat32,
            muestreo=self.__muestreoObjetivo,
            tiempoInicio=tiempoInicio,
            tiempoFin=tiempoFin,
            fechaInicio=fechaInicio,
            indiceInicial=primeraTrama.indice,
            indiceFinal=ultimaTrama.indice,
            cantidadTramas=len(tramas),
            umbralSilencioRms=self.__umbralSilencioRms,
            tieneVozActiva=tieneVozActiva,
            tramas=tramas,
        )
        return self.__data

    def __recolectarVentana(self, fuente) -> tuple[list[TramaAudiovisual], bool]:
        # Extrae tramas buscando una pausa natural entre duracionMinima y duracionMaxima
        # sin cerrar el iterador y evitando mezclar tramas discontinuas o con exceso de silencio inicial.
        if isinstance(fuente, TramaAudiovisual):
            if not fuente.hayAudio:
                return [], False
            esVoz = self.__calcularRmsTrama(fuente) >= self.__umbralSilencioRms
            return [fuente], esVoz

        esSecuenciaFinita = isinstance(fuente, (list, tuple))
        iterador = iter(fuente) if isinstance(fuente, (Iterator, Iterable)) else iter(())

        tramas: list[TramaAudiovisual] = []
        energiasRms: list[float] = []
        duracionAcumulada = 0.0
        duracionSilencioInicial = 0.0
        silencioConsecutivo = 0.0
        tramasConVoz = 0
        tramasVozConsecutivas = 0

        # 1. Consumir primero las tramas remanentes del corte anterior (si existen)
        while self.__bufferTramas:
            tramaBuffered = self.__bufferTramas.pop(0)
            if tramaBuffered is None or not getattr(tramaBuffered, "hayAudio", False):
                continue
            rms = self.__calcularRmsTrama(tramaBuffered)
            tramas.append(tramaBuffered)
            energiasRms.append(rms)
            duracionAcumulada += tramaBuffered.duracionAudio
            if rms >= self.__umbralSilencioRms:
                tramasConVoz += 1
                tramasVozConsecutivas += 1
                silencioConsecutivo = 0.0
            else:
                tramasVozConsecutivas = 0
                silencioConsecutivo += tramaBuffered.duracionAudio

        # 2. Consumir del flujo en vivo hasta hallar una pausa natural o alcanzar el tope
        for trama in iterador:
            if trama is None or not getattr(trama, "hayAudio", False):
                continue

            # Verificar continuidad temporal para no mezclar audio viejo con audio nuevo
            # si la cola de captura descarto tramas por saturacion.
            if tramas and not esSecuenciaFinita:
                ultima = tramas[-1]
                tiempoEsperado = ultima.tiempo + ultima.duracionAudio
                saltoTemporal = trama.tiempo - tiempoEsperado
                if saltoTemporal > self.MAX_SALTO_TEMPORAL_SEGUNDOS:
                    if tramasConVoz >= self.MINIMO_TRAMAS_VOZ_ACTIVA and duracionAcumulada >= 1.0:
                        self.__bufferTramas.insert(0, trama)
                        break
                    # Si solo habia silencio o ruido aislado antes del salto,
                    # descartamos lo viejo y empezamos limpio desde la trama actual.
                    tramas.clear()
                    energiasRms.clear()
                    duracionAcumulada = 0.0
                    duracionSilencioInicial = 0.0
                    silencioConsecutivo = 0.0
                    tramasConVoz = 0
                    tramasVozConsecutivas = 0

            rms = self.__calcularRmsTrama(trama)
            tramas.append(trama)
            energiasRms.append(rms)
            duracionAcumulada += trama.duracionAudio

            if rms >= self.__umbralSilencioRms:
                tramasVozConsecutivas += 1
                # Si recien empieza a hablar tras un silencio largo en streaming,
                # recortamos el silencio muerto inicial dejando solo un pre-roll de 0.3s.
                if (not esSecuenciaFinita
                        and tramasConVoz == 0
                        and len(tramas) > self.TRAMAS_PRE_ROLL_VOZ + 1):
                    tramas = tramas[-(self.TRAMAS_PRE_ROLL_VOZ + 1):]
                    energiasRms = energiasRms[-(self.TRAMAS_PRE_ROLL_VOZ + 1):]
                    duracionAcumulada = sum(t.duracionAudio for t in tramas)

                tramasConVoz += 1
                # Solo reiniciamos el contador de silencio si hay voz sostenida (>= 2 tramas)
                # o un nivel de energia claramente superior a un chasquido aislado.
                if tramasVozConsecutivas >= 2 or rms >= self.__umbralSilencioRms * 1.8:
                    silencioConsecutivo = 0.0
            else:
                tramasVozConsecutivas = 0
                silencioConsecutivo += trama.duracionAudio
                if tramasConVoz == 0:
                    duracionSilencioInicial += trama.duracionAudio

            # Si se pasa una lista fija en un test unitario sin pausas y su duracion
            # es menor o igual a la ventana objetivo, se respeta su longitud.
            if esSecuenciaFinita and tramasConVoz == 0 and duracionAcumulada >= self.__duracionVentana:
                break

            # Caso A: Nadie esta hablando (solo silencio/ruido de fondo) y ya cumplimos la ventana base.
            if tramasConVoz < self.MINIMO_TRAMAS_VOZ_ACTIVA and (
                duracionAcumulada >= self.__duracionVentana
                or duracionSilencioInicial >= self.__duracionVentana
            ):
                break

            # Caso B: Hubo voz y luego una pausa clara despues de alcanzar duracionMinima.
            pausaTemprana = max(self.DURACION_PAUSA_TEMPRANA_POR_DEFECTO, self.__duracionPausaCorte)
            if (duracionAcumulada >= self.__duracionMinima
                    and tramasConVoz >= self.MINIMO_TRAMAS_VOZ_ACTIVA
                    and silencioConsecutivo >= pausaTemprana):
                break

            # Caso C: Ya superamos la ventana objetivo (ej. 6.0s) y detectamos una micro-pausa entre palabras/frases.
            if duracionAcumulada >= self.__duracionVentana and silencioConsecutivo >= self.__duracionPausaCorte:
                break

            # Caso D: La persona hablo de corrido hasta duracionMaxima (ej. 10.0s) sin pausas largas.
            # Cortamos en el punto de menor energia (valle acustico) de los ultimos 1.2s
            # y guardamos el resto en __bufferTramas para no cortar silabas ni perder audio.
            if duracionAcumulada >= self.__duracionMaxima:
                tramas = self.__dividirEnValleAcustico(tramas, energiasRms)
                break

        tieneVozActiva = tramasConVoz >= self.MINIMO_TRAMAS_VOZ_ACTIVA
        return tramas, tieneVozActiva

    def __dividirEnValleAcustico(self, tramas: list[TramaAudiovisual],
                                 energiasRms: list[float]) -> list[TramaAudiovisual]:
        """Busca la trama de menor energia en el tramo final para cortar sin partir palabras
        y envia las tramas posteriores al buffer de la siguiente ventana.
        """
        if len(tramas) <= 4:
            return tramas

        duracionCola = 0.0
        indiceInicioBusqueda = len(tramas) - 1
        for i in range(len(tramas) - 1, 0, -1):
            duracionCola += tramas[i].duracionAudio
            indiceInicioBusqueda = i
            if duracionCola >= self.VENTANA_BUSQUEDA_VALLE_SEGUNDOS:
                break

        if indiceInicioBusqueda >= len(tramas) - 1:
            return tramas

        # Encontrar el indice con menor energia RMS dentro de la cola de busqueda
        indiceValle = min(
            range(indiceInicioBusqueda, len(tramas)),
            key=lambda idx: energiasRms[idx]
        )

        # Cortar incluyendo la trama valle y guardar las posteriores para el siguiente bloque
        if indiceValle < len(tramas) - 1:
            sobrantes = tramas[indiceValle + 1:]
            self.__bufferTramas = sobrantes + self.__bufferTramas
            return tramas[:indiceValle + 1]

        return tramas

    def __calcularRmsTrama(self, trama: TramaAudiovisual) -> float:
        """Calcula la energia RMS rapida de una trama PCM s16le en el rango [0.0, 1.0]."""
        if trama is None or not trama.hayAudio:
            return 0.0
        bufferBytes = trama.audio
        longitudValida = (len(bufferBytes) // 2) * 2
        if longitudValida == 0:
            return 0.0
        muestras = np.frombuffer(bufferBytes[:longitudValida], dtype="<i2").astype(np.float32)
        muestras /= self.FACTOR_NORMALIZACION_S16LE
        return float(np.sqrt(np.mean(np.square(muestras, dtype=np.float64))))

    def __convertirPcmS16leAFloat32(self, bufferBytes: bytes,
                                    canales: int,
                                    muestreoOrigen: int,
                                    muestreoDestino: int) -> np.ndarray:
        """Convierte bytes PCM s16le a un arreglo 1D float32 normalizado en [-1.0, 1.0]."""
        # Asegurar alineacion de 2 bytes por muestra (int16 little-endian)
        longitudValida = (len(bufferBytes) // 2) * 2
        if longitudValida == 0:
            return np.empty(0, dtype=np.float32)

        muestrasInt16 = np.frombuffer(bufferBytes[:longitudValida], dtype="<i2")
        audio = muestrasInt16.astype(np.float32) / self.FACTOR_NORMALIZACION_S16LE

        # Si viene en estereo o multicanal, promediar a mono (1 canal)
        if canales > 1:
            totalFrames = len(audio) // canales
            if totalFrames == 0:
                return np.empty(0, dtype=np.float32)
            audio = audio[:totalFrames * canales].reshape(totalFrames, canales).mean(axis=1)

        # Si el muestreo de entrada difiere de 16000 Hz, remuestrear linealmente
        if muestreoOrigen != muestreoDestino and len(audio) > 1:
            duracion = len(audio) / float(muestreoOrigen)
            muestrasObjetivo = int(round(duracion * muestreoDestino))
            if muestrasObjetivo > 0:
                xOrigen = np.linspace(0.0, 1.0, num=len(audio), endpoint=False)
                xDestino = np.linspace(0.0, 1.0, num=muestrasObjetivo, endpoint=False)
                audio = np.interp(xDestino, xOrigen, audio).astype(np.float32)

        return np.clip(audio, -1.0, 1.0).astype(np.float32, copy=False)

    @staticmethod
    def __leerDecimalEntorno(nombre: str, porDefecto: float) -> float:
        valor = os.getenv(nombre)
        if valor is None:
            return porDefecto
        try:
            return float(valor.strip())
        except ValueError:
            return porDefecto