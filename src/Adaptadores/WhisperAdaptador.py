import os
import threading
from datetime import datetime
import numpy as np

from Interfaces.ITranscriptorAudio import ITranscriptorAudio
from Interfaces.IRegistroBitacora import IRegistroBitacora
from entidades.AudioPreparado import AudioPreparado
from entidades.SegmentoTranscripcion import SegmentoTranscripcion
from entidades.SystemInfo import SystemInfo, NivelError

# Ruta por defecto dentro de la carpeta del proyecto: <raiz_proyecto>/modelos_whisper
RUTA_PROYECTO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUTA_MODELOS_PROYECTO = os.path.join(RUTA_PROYECTO, "modelos_whisper")


class WhisperAdaptador(ITranscriptorAudio):
    MODELO_POR_DEFECTO = "large"
    IDIOMA_POR_DEFECTO = "es"

    __modelosCache = {}
    __bloqueoCache = threading.Lock()

    def __init__(self, nombreModelo: str = None,
                 idioma: str = None,
                 dispositivo: str = None,
                 rutaDescargaModelo: str = None,
                 registroBitacora: IRegistroBitacora = None,
                 modeloInyectado=None,
                 precargar: bool = False):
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

    def cargarModelo(self) -> bool:
        # Carga el modelo en memoria/VRAM
        return self.__obtenerModelo() is not None

    def transcribir(self, audio: AudioPreparado) -> list[SegmentoTranscripcion]:
        # Ejecuta Whisper sobre el audio preparado y retorna los segmentos con marcas horarias.
        if audio is None:
            return []

        if isinstance(audio, AudioPreparado):
            if not audio.hayAudio:
                return []
            arregloAudio = audio.audio
            nBox = audio.nBox
            tiempoBase = audio.tiempoInicio
            fechaBase = audio.fechaInicio
        elif isinstance(audio, np.ndarray):
            if audio.size == 0:
                return []
            arregloAudio = audio.astype(np.float32, copy=False)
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

        try:
            import torch
            with torch.inference_mode():
                resultado = modelo.transcribe(
                    arregloAudio,
                    language=self.__idioma,
                    task="transcribe",
                    fp16=self.__usarFp16,
                    verbose=None,
                    condition_on_previous_text=False,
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
            inicio = float(seg.get("start", 0.0))
            fin = float(seg.get("end", inicio))
            segmentos.append(
                SegmentoTranscripcion(
                    texto=texto,
                    inicio=inicio,
                    fin=fin,
                    nBox=nBox,
                    tiempoBaseMonotono=tiempoBase,
                    fechaBase=fechaBase,
                )
            )

        if not segmentos:
            textoGlobal = (resultado.get("text") or "").strip()
            if textoGlobal:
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

        return segmentos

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
                import whisper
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
                return
            except Exception:
                pass
        print(f"[{info.nivel.value}] {descripcion}")