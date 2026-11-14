import inspect
import os
import re
import threading
import unicodedata
import warnings
from datetime import datetime
import numpy as np

from src.Interfaces.ITranscriptorAudio import ITranscriptorAudio
from src.Interfaces.IRegistroBitacora import IRegistroBitacora
from src.entidades.AudioPreparado import AudioPreparado
from src.entidades.SegmentoTranscripcion import SegmentoTranscripcion
from src.entidades.SystemInfo import SystemInfo, NivelError
from src.Dominio.debug import Debug

# Silenciar advertencias de Triton en Windows cuando se usan funciones de timing de Whisper
warnings.filterwarnings("ignore", message=".*Failed to launch Triton kernels.*")

RUTA_PROYECTO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUTA_MODELOS_PROYECTO = os.path.join(RUTA_PROYECTO, "modelos_whisper")


class WhisperAdaptador(ITranscriptorAudio):
    MODELO_POR_DEFECTO = "large"
    IDIOMA_POR_DEFECTO = "es"
    MAX_CARACTERES_CONTEXTO = 180
    UMBRAL_NO_VOZ_POR_DEFECTO = 0.60
    UMBRAL_LOGPROB_POR_DEFECTO = -1.0
    UMBRAL_COMPRESION_POR_DEFECTO = 2.4

    # Marcas de agua de subtitulos de entrenamiento (100% alucinaciones, nunca dichas en consulta).
    FRASES_MARCA_AGUA_SUBTITULOS = {
        "subtitulos realizados por la comunidad de amara org",
        "subtitulos por la comunidad de amara org",
        "subtitulos en espanol de amara org",
        "subtitulado por la comunidad de amara org",
        "suscribete al canal",
        "gracias por ver el video",
        "nos vemos en el proximo video",
    }

    # Palabras reales que Whisper a veces inventa en silencio absoluto;
    # SOLO se descartan si no_speech_prob es muy alto y la confianza acustica es muy baja.
    PALABRAS_ALUCINACION_EN_SILENCIO = {
        "gracias",
        "muchas gracias",
        "muchisimas gracias",
        "y",
    }

    __modelosCache = {}
    __bloqueoCache = threading.Lock()

    def __init__(self, nombreModelo: str = None,
                 idioma: str = None,
                 dispositivo: str = None,
                 rutaDescargaModelo: str = None,
                 registroBitacora: IRegistroBitacora = None,
                 modeloInyectado=None,
                 precargar: bool = False,
                 usarContextoPrevio: bool = False,
                 marcasPorPalabra: bool = False,
                 umbralNoVoz: float = UMBRAL_NO_VOZ_POR_DEFECTO):
        self.__nombreModelo = (
            nombreModelo or os.getenv("WHISPER_MODEL", self.MODELO_POR_DEFECTO)
        ).strip()
        self.__idioma = (
            idioma or os.getenv("WHISPER_LANGUAGE", self.IDIOMA_POR_DEFECTO)
        ).strip()
        self.__dispositivo = dispositivo or os.getenv("WHISPER_DEVICE") or None
        self.__rutaDescarga = os.path.abspath(
            rutaDescargaModelo or os.getenv("WHISPER_MODEL_DIR") or RUTA_MODELOS_PROYECTO
        )
        self.__registroBitacora = registroBitacora
        self.__modelo = modeloInyectado
        self.__usarFp16 = False
        self.__usarContextoPrevio = bool(usarContextoPrevio)
        self.__marcasPorPalabra = bool(marcasPorPalabra)
        self.__umbralNoVoz = float(umbralNoVoz)
        self.__contextoPorBox: dict = {}

        if precargar and self.__modelo is None:
            self.cargarModelo()

    @property
    def nombreModelo(self) -> str:
        return self.__nombreModelo

    @property
    def idioma(self) -> str:
        return self.__idioma

    @property
    def rutaDescarga(self) -> str:
        return self.__rutaDescarga

    def limpiarContexto(self, nBox: int = None):
        """Reinicia el contexto textual acumulado de un box o de todos los boxes."""
        if nBox is None:
            self.__contextoPorBox.clear()
        else:
            self.__contextoPorBox.pop(nBox, None)

    def cargarModelo(self) -> bool:
        # Carga el modelo en memoria/VRAM
        return self.__obtenerModelo() is not None

    def transcribir(self, audio: AudioPreparado) -> list[SegmentoTranscripcion]:
        # Ejecuta Whisper sobre el audio preparado y retorna los segmentos con marcas horarias.
        if audio is None:
            return []

        if isinstance(audio, AudioPreparado):
            if not audio.hayAudio or audio.esSilencio:
                return []
            arregloAudio = audio.audio
            nBox = audio.nBox
            tiempoBase = audio.tiempoInicio
            fechaBase = audio.fechaInicio
            energiaRms = audio.energiaRms
        elif isinstance(audio, np.ndarray):
            if audio.size == 0:
                return []
            arregloAudio = audio.astype(np.float32, copy=False)
            energiaRms = float(np.sqrt(np.mean(np.square(arregloAudio, dtype=np.float64))))
            if energiaRms < AudioPreparado.UMBRAL_SILENCIO_RMS_POR_DEFECTO:
                return []
            nBox = None
            tiempoBase = 0.0
            fechaBase = datetime.now()
        else:
            self.__registrar(
                f"Tipo de dato no soportado en WhisperAdaptador: {type(audio).__name__}",
                NivelError.ADVERTENCIA
            )
            return []

        modelo = self.__obtenerModelo()
        if modelo is None:
            return []

        claveBox = nBox if nBox is not None else "default"
        promptPrevio = self.__contextoPorBox.get(claveBox) if self.__usarContextoPrevio else None

        try:
            import torch
            opcionesTranscripcion = self.__construirOpcionesTranscribe(
                modelo=modelo,
                promptPrevio=promptPrevio,
            )
            with torch.inference_mode():
                resultado = modelo.transcribe(
                    arregloAudio,
                    **opcionesTranscripcion,
                )
        except Exception as error:
            self.__registrar(
                f"Error al transcribir audio con Whisper ({self.__nombreModelo}): {error}",
                NivelError.GRAVE
            )
            return []

        segmentosRaw = resultado.get("segments") or []
        segmentos: list[SegmentoTranscripcion] = []

        for seg in segmentosRaw:
            texto = (seg.get("text") or "").strip()
            if not texto:
                continue

            probNoVoz = float(seg.get("no_speech_prob", 0.0) or 0.0)
            avgLogProb = float(seg.get("avg_logprob", 0.0) or 0.0)
            ratioCompresion = float(seg.get("compression_ratio", 1.0) or 1.0)

            if self.__esSegmentoAlucinadoOSilencio(
                texto=texto,
                probNoVoz=probNoVoz,
                avgLogProb=avgLogProb,
                ratioCompresion=ratioCompresion,
                energiaRms=energiaRms,
            ):
                continue

            inicio = float(seg.get("start", 0.0))
            fin = float(seg.get("end", inicio))
            palabrasRaw = seg.get("words") or []

            segmentos.append(
                SegmentoTranscripcion(
                    texto=texto,
                    inicio=inicio,
                    fin=fin,
                    nBox=nBox,
                    tiempoBaseMonotono=tiempoBase,
                    fechaBase=fechaBase,
                    palabras=palabrasRaw,
                    probabilidadNoVoz=probNoVoz,
                    logProbPromedio=avgLogProb,
                )
            )

        if not segmentos and not segmentosRaw:
            textoGlobal = (resultado.get("text") or "").strip()
            if textoGlobal and not self.__esSegmentoAlucinadoOSilencio(
                texto=textoGlobal,
                probNoVoz=0.0,
                avgLogProb=0.0,
                ratioCompresion=1.0,
                energiaRms=energiaRms,
            ):
                duracion = float(len(arregloAudio)) / float(AudioPreparado.MUESTREO_WHISPER)
                segmentos.append(
                    SegmentoTranscripcion(
                        texto=textoGlobal,
                        inicio=0.0,
                        fin=duracion,
                        nBox=nBox,
                        tiempoBaseMonotono=tiempoBase,
                        fechaBase=fechaBase,
                    )
                )

        if segmentos and self.__usarContextoPrevio:
            textoBloque = " ".join(s.texto for s in segmentos).strip()
            self.__actualizarContextoBox(claveBox, textoBloque)

        return segmentos

    def __construirOpcionesTranscribe(self, modelo, promptPrevio: str) -> dict:
        """Arma los argumentos de modelo.transcribe compatibles con el modelo inyectado o real.
        Se fija temperature=0.0 para evitar el bucle de 6 reintentos de Whisper ante risas
        o ruido y se desactiva word_timestamps por defecto para no invocar Triton en Windows.
        """
        opcionesBase = {
            "language": self.__idioma,
            "task": "transcribe",
            "fp16": self.__usarFp16,
            "verbose": None,
            "condition_on_previous_text": False,
        }
        opcionesExtendidas = {
            "temperature": 0.0,
            "initial_prompt": promptPrevio,
            "word_timestamps": self.__marcasPorPalabra if self.__marcasPorPalabra else None,
            "no_speech_threshold": self.__umbralNoVoz,
            "logprob_threshold": self.UMBRAL_LOGPROB_POR_DEFECTO,
            "compression_ratio_threshold": self.UMBRAL_COMPRESION_POR_DEFECTO,
        }
        try:
            firma = inspect.signature(modelo.transcribe)
            aceptaKwargs = any(
                p.kind == inspect.Parameter.VAR_KEYWORD
                for p in firma.parameters.values()
            )
            for clave, valor in opcionesExtendidas.items():
                if valor is not None and (aceptaKwargs or clave in firma.parameters):
                    opcionesBase[clave] = valor
        except (TypeError, ValueError):
            opcionesBase.update({k: v for k, v in opcionesExtendidas.items() if v is not None})
        return opcionesBase

    def __esSegmentoAlucinadoOSilencio(self, texto: str,
                                       probNoVoz: float,
                                       avgLogProb: float,
                                       ratioCompresion: float,
                                       energiaRms: float) -> bool:
        """Detecta y filtra alucinaciones de Whisper sin bloquear palabras reales dichas en consulta."""
        textoNormalizado = self.__normalizarTexto(texto)
        if not textoNormalizado:
            return True

        # 1. Marcas de agua de subtitulos de YouTube/Amara (nunca son voz real en un box clinico)
        if textoNormalizado in self.FRASES_MARCA_AGUA_SUBTITULOS:
            return True

        # 2. Si Whisper reporta alta probabilidad de no-voz y muy baja confianza acustica
        if probNoVoz >= self.__umbralNoVoz and avgLogProb < -0.60:
            return True

        # 3. Repeticiones ciclicas extremas tipicas de alucinacion del decodificador
        if ratioCompresion > 2.8:
            return True

        # 4. Palabras como "gracias" o "muchas gracias": SI alguien las dice de verdad,
        # se conservan siempre. SOLO se descartan cuando Whisper indica alta probabilidad
        # de silencio (probNoVoz >= 0.70) o confianza acustica muy negativa con energia casi nula.
        if textoNormalizado in self.PALABRAS_ALUCINACION_EN_SILENCIO:
            esAlucinacionEnSilencio = (
                probNoVoz >= 0.70
                or (probNoVoz >= 0.45 and avgLogProb < -0.80)
                or (energiaRms < AudioPreparado.UMBRAL_SILENCIO_RMS_POR_DEFECTO * 1.4 and avgLogProb < -0.70)
            )
            if esAlucinacionEnSilencio:
                return True

        return False

    def __actualizarContextoBox(self, claveBox, nuevoTexto: str):
        if not nuevoTexto:
            return
        previo = self.__contextoPorBox.get(claveBox, "")
        combinado = f"{previo} {nuevoTexto}".strip() if previo else nuevoTexto
        if len(combinado) > self.MAX_CARACTERES_CONTEXTO:
            combinado = combinado[-self.MAX_CARACTERES_CONTEXTO:]
            espacio = combinado.find(" ")
            if 0 < espacio < 30:
                combinado = combinado[espacio + 1:]
        self.__contextoPorBox[claveBox] = combinado

    @staticmethod
    def __normalizarTexto(texto: str) -> str:
        sinAcentos = "".join(
            c for c in unicodedata.normalize("NFD", texto.lower())
            if unicodedata.category(c) != "Mn"
        )
        limpio = re.sub(r"[^a-z0-9\s]", " ", sinAcentos)
        return re.sub(r"\s+", " ", limpio).strip()

    def __obtenerModelo(self):
        if self.__modelo is not None:
            return self.__modelo

        with self.__bloqueoCache:
            os.makedirs(self.__rutaDescarga, exist_ok=True)
            dispositivo = self.__resolverDispositivo()
            self.__usarFp16 = (dispositivo == "cuda")
            claveCache = (self.__nombreModelo, dispositivo, self.__rutaDescarga)

            if claveCache in self.__modelosCache:
                self.__modelo = self.__modelosCache[claveCache]
                return self.__modelo

            try:
                import torch
                import whisper

                if dispositivo == "cuda":
                    try:
                        # Habilitar aceleracion TF32 y cuDNN benchmark en GPUs NVIDIA Ampere.
                        torch.backends.cuda.matmul.allow_tf32 = True
                        torch.backends.cudnn.allow_tf32 = True
                        torch.backends.cudnn.benchmark = True
                        self.__modelo = whisper.load_model(
                            self.__nombreModelo,
                            device=dispositivo,
                            download_root=self.__rutaDescarga,
                        )
                    except Exception as error_cuda:
                        self.__registrar(
                            f"No se pudo cargar Whisper en CUDA: {error_cuda}. "
                            "Se reintentara en CPU.",
                            NivelError.ADVERTENCIA,
                        )
                        dispositivo = "cpu"
                        self.__dispositivo = dispositivo
                        self.__usarFp16 = False
                        claveCache = (self.__nombreModelo, dispositivo, self.__rutaDescarga)
                        self.__modelo = self.__modelosCache.get(claveCache)
                        if self.__modelo is None:
                            self.__modelo = whisper.load_model(
                                self.__nombreModelo,
                                device=dispositivo,
                                download_root=self.__rutaDescarga,
                            )
                else:
                    self.__modelo = whisper.load_model(
                        self.__nombreModelo,
                        device=dispositivo,
                        download_root=self.__rutaDescarga,
                    )

                self.__modelosCache[claveCache] = self.__modelo
                self.__registrar(
                    f"Modelo Whisper '{self.__nombreModelo}' cargado en '{dispositivo}' "
                    f"(fp16={self.__usarFp16}) desde '{self.__rutaDescarga}'",
                    NivelError.INFORMACION
                )
                return self.__modelo
            except Exception as error:
                self.__registrar(
                    f"No se pudo cargar el modelo Whisper '{self.__nombreModelo}': {error}",
                    NivelError.GRAVE
                )
                return None

    def __resolverDispositivo(self) -> str:
        if self.__dispositivo:
            return self.__dispositivo
        try:
            import torch
            if torch.cuda.is_available():
                return "cuda"
            self.__registrar(
                "CUDA no detectado en PyTorch. Ejecutando en CPU (para usar GPU NVIDIA "
                "instala torch con soporte CUDA).",
                NivelError.ADVERTENCIA
            )
            return "cpu"
        except Exception:
            return "cpu"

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
        Debug.info("Whisper", descripcion, nivel_debug)