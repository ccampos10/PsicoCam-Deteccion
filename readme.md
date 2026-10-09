# PsicoCam - Detección
Sistema desarrollado en python para el proyecto **PsicoCam: Sistema de Monitoreo y Alerta Temprana para Boxes Clínicos.**

## Estructura del proyecto
```
PsicoCam-deteccion/
├── entorno/
│   └── ...
├── MediaMTX/
│   └── MediaMTX.exe
├── src/
│   ├── Adaptadores/
│   ├── Dominio/
|   │   ├── Filtros/
│   ├── entidades/
│   └── Interfaces/
├── .env
├── .gitignore
├── LICENSE
├── main.py
└── readme.md
```

## Descripción de las carpetas
- **src/Adaptadores/**: Contiene los adaptadores que se comunican directamente con los sistemas externos al programa. Cada adaptador corresponde a una implementación concreta de una de las interfaces definidas en src/Interfaces/.
- **src/entidades/**: Contiene las entidades y estructuras de datos generales utilizadas por el proyecto. Estas representan los elementos principales que son manejados por la lógica del sistema.
- **src/Interfaces/**: Contiene la definición de las interfaces de conexión con medios y servicios externos. Define qué operaciones puede realizar cada componente, pero no especifica cómo serán implementadas.
- **src/Dominio/**: Contiene la lógica principal del programa. Aquí se encuentran los procesos y reglas de negocio que permiten realizar el procesamiento de los datos y coordinar las diferentes partes del sistema.
- **src/Dominio/Filtros/**: Contiene la lógica correspondiente a los filtros utilizados por el sistema para procesar, clasificar o descartar información de acuerdo con las reglas definidas para el proyecto.

## Archivos principales
- **main.py**: Punto de entrada del programa. Se encarga de cargar las variables de entorno, inicializar los componentes necesarios y comenzar los procesos requeridos para la correcta ejecución del sistema.
- **.env**: Contiene las variables de entorno utilizadas por el sistema, como configuraciones, direcciones de servicios y otros parámetros que pueden variar dependiendo del entorno de ejecución.
- **.gitignore**: Define los archivos y carpetas que Git debe ignorar y que, por lo tanto, no deben ser incluidos en el repositorio. Entre ellos pueden encontrarse el entorno virtual, archivos temporales, archivos generados durante la ejecución y variables de entorno sensibles.
- **readme.md**: Documento principal de documentación del proyecto. Contiene información sobre su estructura, componentes y funcionamiento general.
- **requirements.txt**: Documento que contiene las librerías utilizadas en este proyecto.


## Formato de las variables de entorno
- **VARIABLES_CONFIGURADAS**: Valor booleano que indica si las variables de entornos esta configuradas o no
- **MEDIAMTX_PATH**: String que indica la ruta en la que se encuentra el ejecutable MediaMTX

Ejemplo
```txt
VARIABLES_CONFIGURADAS = "True"
MEDIAMTX_PATH = "./MediaMTX/MediaMTX.exe"
```

## Iniciar y ejecutar el proyecto
Se recomienda generar un entorno de python para manejar las librerías requeridas pare este proyecto
```cmd
python -m venv entorno
```
Una ves generado el entorno de python, se puede activar ejecutando uno de los siguientes archivos dependiendo del sistema operativo.
### Windows PowerShell
```bash
.\entorno\Scripts\Activate.ps1
```
### Windows CMD
```bash
.\entorno\Scripts\activate.bat
```
### Linux
```bash
.\entorno\Scripts\activate
```
Una ves activado el entorno de python, instala las dependencias requeridas con el comando
```bash
pip install -r requirements.txt
```
Con todos los pasos anteriores realizados, el proyecto puede ser iniciado ejecutando el archivo main.py desde la raíz del proyecto:
```bash
python main.py
```
El archivo main.py se encargará de inicializar los componentes necesarios para la ejecución del sistema.

## Versiones instaladas

| Dependencia | Versión | Uso |
| --- | --- | --- |
| python-dotenv | 1.2.4 | Leer las variables de entorno desde el archivo .env |

## Horario de operación en MongoDB

`src/Adaptadores/HorarioOpMongo.py` implementa `IHorarioOperacion` y consulta el primer documento de la colección `hora_operacion` (configurable mediante `MONGODB_HORA_OPERACION_COLLECTION`).

Configura en `.env`:

```txt
MONGODB_URI = "mongodb://localhost:27017"
MONGODB_DATABASE = "psicocam"
MONGODB_HORA_OPERACION_COLLECTION = "hora_operacion"
```

El documento debe contener `horaInicio` y `horaTermino`. El adaptador acepta fechas BSON de MongoDB o cadenas ISO 8601, y devuelve una tupla de objetos `datetime`.
## Recepción continua de audio y video desde MediaMTX (SCRUM-427)

El sistema se suscribe a los *paths* publicados en MediaMTX y entrega audio y video
de forma continua al resto del programa, con reconexión automática ante caídas.

### Requisitos
- **MediaMTX** (por ejemplo `mediamtx-bin`) con SRT habilitado en el puerto 8890.
- **ffmpeg** con soporte SRT en el sistema: `ffmpeg -protocols | grep srt`.
  PyAV y OpenCV no incluyen el protocolo SRT, por eso la recepción se delega a ffmpeg.

### Variables de entorno
| Variable | Descripción | Por defecto |
| --- | --- | --- |
| `MEDIAMTX_HOST` | IP o host del servidor MediaMTX | `127.0.0.1` |
| `MEDIAMTX_PUERTO` | Puerto SRT de MediaMTX | `8890` |
| `MEDIAMTX_CANAL_BOX1..5` | Path que publica cada box | vacío |
| `MEDIAMTX_LATENCIA_MS` | Latencia SRT de lectura | `250` |
| `MEDIAMTX_PROTOCOLO_ALTERNATIVO` | `rtsp` activa el plan B | vacío |
| `MEDIAMTX_ANCHO` / `MEDIAMTX_ALTO` / `MEDIAMTX_FPS` | Formato del video entregado | `320` / `240` / `10` |
| `MEDIAMTX_MUESTREO_AUDIO` | Frecuencia del audio entregado | `16000` |
| `MEDIAMTX_TIMEOUT_SIN_DATOS` | Segundos sin datos para declarar caída | `5` |
| `INICIAR_MEDIAMTX` | Levanta el servicio MediaMTX local | `False` |
| `MEDIAMTX_DURACION_SEGUNDOS` | Duración de la demo (0 = indefinido) | `0` |

La URL de lectura se construye como
`srt://<host>:<puerto>?streamid=read:<canal>&mode=caller&latency=<microsegundos>`.

### Archivos involucrados
- `src/Adaptadores/MediaMTXAdaptador.py`: suscripción por box, watchdog, reconexión
  con backoff y plan B a RTSP.
- `src/Adaptadores/Transporte/TransporteFFmpeg.py`: decodificación. Video BGR de tamaño
  fijo por `pipe:1` y audio PCM s16le por `pipe:2`.
- `src/Adaptadores/Transporte/TransporteOpenCV.py`: alternativa con OpenCV (solo video)
  cuando ffmpeg no está disponible.
- `src/Adaptadores/Transporte/FabricaTransporte.py`: selecciona el transporte viable.
- `src/Interfaces/IConsumidorAudiovisual.py`: contrato para recibir las tramas.
- `src/entidades/ConfiguracionBoxMediaMTX.py`, `EstadoConexionMediaMTX.py`,
  `TramaAudiovisual.py`, `OpcionesMediaMTX.py`: configuración, estado y datos.
- `src/Dominio/configuracionMediaMTX.py`: lectura de la configuración desde `.env`.

### Ejecución
```bash
python main.py
```
`main.py` muestra el estado de cada box y las tramas entregadas, para comprobar que la
señal está lista para ASR y análisis acústico.

### Prueba end-to-end
```bash
python prueba_mediamtx.py
```
La prueba levanta un servidor MediaMTX real, publica un stream de prueba, verifica la
recepción de audio y video, corta la publicación para comprobar la caída y verifica que
la suscripción se restablece sola.

### Notas
- La latencia se controla con el parámetro `latency` de SRT. No se usan
  `-flags low_delay` ni `-fflags nobuffer` porque descartan el audio que llega con retraso.
- Si el flujo no trae audio o video, el transporte reintenta con una salida de un solo
  tipo antes de declarar la caída.
