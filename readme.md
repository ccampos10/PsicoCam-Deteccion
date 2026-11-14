# PsicoCam - Detección

## Descripción general

Sistema desarrollado en Python para el proyecto **PsicoCam: Sistema de Monitoreo y Alerta Temprana para Boxes Clínicos**.

Este repositorio contiene el componente de **detección**. Su función es:

1. Recibir el audio (y video) que transmite cada box clínico a través de MediaMTX.
2. Activar el monitoreo solo durante las sesiones clínicas programadas, según el horario de operación y el horario clínico.
3. Procesar el audio mediante una cadena de filtros (diarización, transcripción, análisis de parámetros acústicos, contexto de la conversación y clasificación).
4. Generar y notificar por correo una alerta cuando se identifica un posible **riesgo suicida (RS)** o una **vulneración de derechos (VD)**.

El proyecto completo se divide en tres repositorios: frontend (web), backend y detección (este).

## Estructura de carpetas

```
PsicoCam-Deteccion/
├── MediaMTX/
└── src/
    ├── Adaptadores/
    │   └── Transporte/
    ├── Dominio/
    │   └── Filtros/
    ├── Interfaces/
    └── entidades/
```

## Descripción de carpetas y archivos

### Carpetas

| Carpeta | Funcionalidad |
| --- | --- |
| `MediaMTX/` | Ejecutable y archivos de configuración del servidor MediaMTX, que recibe las transmisiones de los boxes. |
| `src/Dominio/` | Núcleo del sistema: reglas de negocio, orquestador, pipeline y configuraciones. No depende de ningún servicio externo concreto. |
| `src/Dominio/Filtros/` | Filtros del pipeline. Cada filtro realiza una etapa del procesamiento y cumple el contrato definido en `filtro.py`. |
| `src/Interfaces/` | Puertos de la arquitectura hexagonal. Definen qué operaciones se necesitan de los sistemas externos, sin indicar cómo se implementan. |
| `src/Adaptadores/` | Implementaciones concretas de las interfaces: MongoDB, correo, OBS, MediaMTX y horarios. |
| `src/Adaptadores/Transporte/` | Adaptadores de transporte de audio y video (ffmpeg). |
| `src/entidades/` | Entidades y estructuras de datos compartidas por el dominio y los adaptadores (alertas, sesiones clínicas, configuraciones, tramas). |

### Archivos principales

| Archivo | Descripción |
| --- | --- |
| `main.py` | Punto de entrada. Carga las variables de entorno, inicia (opcionalmente) MediaMTX, levanta la recepción de audio de los boxes y ejecuta el orquestador en un hilo aparte. |
| `src/Dominio/orquestador.py` | Decide qué boxes monitorear y cuándo. Consulta el horario de operación y el horario clínico, programa el inicio y término de cada sesión y, si falla la consulta de horarios, activa todos los boxes por seguridad. |
| `src/Dominio/pipeline.py` | Define la cadena de filtros que se ejecuta para cada box mientras su sesión esté activa. |
| `src/Dominio/Filtros/filtro.py` | Clase abstracta `Filtro` que todos los filtros deben implementar. |
| `src/Dominio/gestorProcesos.py` | Gestión de los procesos de monitoreo por box. |
| `src/Dominio/startMediaMTX.py` | Inicia y detiene el servicio MediaMTX local. |
| `src/Dominio/configuracion*.py` | Lectura de la configuración de MediaMTX, OBS y correo desde las variables de entorno. |
| `src/Adaptadores/MediaMTXAdaptador.py` | Suscripción a los canales de cada box en MediaMTX, con vigilancia de caídas y reconexión automática (con respaldo a RTSP). |
| `src/Adaptadores/Transporte/TransporteFFmpeg.py` | Extrae solo la pista de audio con ffmpeg y la entrega como PCM s16le. El video se descarta y nunca llega a Python. |
| `src/Adaptadores/HorarioOpMongo.py` | Obtiene el horario de operación desde MongoDB (implementa `IHorarioOperacion`). |
| `src/Adaptadores/MockHorarioClinico.py` | Horario clínico simulado (implementa `IHorarioClinico`). |
| `src/Adaptadores/AlertasMongo.py` | Registro de alertas en MongoDB. |
| `src/Adaptadores/BitacoraMongo.py` | Registro de la bitácora en MongoDB. |
| `src/Adaptadores/CorreoAdaptador.py` | Envío de las notificaciones de alerta por correo (SMTP). |
| `src/Adaptadores/ObsAdaptador.py` | Control de OBS mediante WebSocket. |
| `.env.example` | Plantilla de las variables de entorno del sistema. |
| `.env` | Variables de entorno propias de cada instalación (credenciales, direcciones de servicios). Se crea a partir de `.env.example` y no se incluye en el repositorio. |
| `.gitignore` | Archivos y carpetas que Git ignora (entorno virtual, `.env`, archivos temporales). |
| `requirements.txt` | Dependencias de Python del proyecto. |

## Arquitectura

El sistema combina dos arquitecturas: **hexagonal** para organizar el código y **filtros (pipes and filters)** para procesar el audio.

### Arquitectura hexagonal (puertos y adaptadores)

- **Dominio** (`src/Dominio/`): contiene la lógica del sistema y solo conoce las interfaces.
- **Interfaces** (`src/Interfaces/`): son los puertos. Por ejemplo, `INotificacion`, `IRegistroAlertas` o `IHorarioClinico`.
- **Adaptadores** (`src/Adaptadores/`): implementan los puertos y son los únicos que se comunican con servicios externos.

**Por qué se eligió:**
- El sistema depende de muchos servicios externos (MongoDB, MediaMTX, ffmpeg, OBS, correo y la fuente del horario clínico). Aislarlos en adaptadores evita que un cambio en uno de ellos afecte la lógica de detección.
- Permite reemplazar una implementación sin tocar el dominio. Por ejemplo, el horario clínico se obtiene hoy desde `MockHorarioClinico` y puede cambiarse por un adaptador real.
- Facilita las pruebas, ya que el dominio y los adaptadores se pueden probar por separado con implementaciones simuladas.

### Arquitectura de filtros (pipes and filters)

Cada box con una sesión activa ejecuta el `Pipeline`, una cadena de filtros que transforma los datos paso a paso hasta decidir si existe una alerta. Todos los filtros implementan la clase abstracta `Filtro`, con un método `process(data)` que ejecuta la etapa y una propiedad `data` que expone su resultado.

El flujo es el siguiente:

1. Se inicia la transmisión del box asignado y se obtiene su audio.
2. A partir del audio se obtienen, de forma independiente, la diarización, la transcripción y los parámetros acústicos.
3. Se combinan la diarización y la transcripción, y un modelo de lenguaje (LLM) extrae el contexto verbal de la conversación.
4. La clasificación recibe el contexto verbal y los parámetros acústicos, y determina si existe una alerta.
5. Si existe una alerta, se genera y se notifica por correo. El ciclo se repite mientras dure la consulta y se detiene cuando esta termina.

| Etapa | Filtro | Resultado |
| --- | --- | --- |
| Inicio de transmisión | `ConexionStreaming.py` | Referencia a la transmisión del box. |
| Obtener audio | `ObtenerAudio.py` | Flujo de audio en streaming. |
| Diarización | Por implementar | Quién habla en cada momento. |
| Transcripción | Por implementar | Texto de la conversación. |
| Parámetros acústicos | `parametrosAcusticos.py` | Características acústicas del audio. |
| Diarización + Transcripción | Por implementar | Conversación transcrita y separada por hablante. |
| Contexto verbal (LLM) | Por implementar | Si se identifica RS o VD, el fragmento de interés y, en caso de RS, el nivel de planificación. |
| Clasificación | `clasificacion.py` | Si existe alerta, su tipo (RS o VD) y su nivel de urgencia (rojo, amarillo o verde). |
| Notificación | `CorreoAdaptador.py` (puerto `INotificacion`) | Envío de la alerta por correo. |

**Criterio de clasificación:** si en la conversación se habla de una vulneración de derechos, o de una acción suicida ya planificada, se genera una alerta roja. En los demás casos, un modelo de clasificación preentrenado usa el contexto verbal y los parámetros acústicos para determinar si existe una alerta y su nivel.

Las etapas por implementar están definidas en `pipeline.py`.

**Por qué se eligió:**
- Cada etapa tiene una única responsabilidad y un contrato común, por lo que se puede desarrollar, probar y reemplazar de forma independiente (por ejemplo, cambiar el modelo de transcripción sin tocar el resto).
- Permite que distintos integrantes del equipo trabajen en filtros distintos en paralelo.
- La salida de cada etapa alimenta a la siguiente, lo que calza con el procesamiento continuo de audio y facilita agregar, quitar o reordenar etapas.

## Instrucciones de ejecución

### Requisitos previos

- Python 3.12
- ffmpeg con soporte SRT (se verifica con `ffmpeg -protocols | grep srt`)
- MediaMTX con SRT habilitado en el puerto 8890 (el ejecutable para Windows se incluye en `MediaMTX/`)
- MongoDB accesible desde el equipo
- OBS Studio con WebSocket habilitado (solo si se usa `ObsAdaptador`)

### Variables de entorno

Se definen en un archivo `.env` en la raíz del proyecto. Se puede partir copiando la plantilla, que incluye todas las variables con comentarios:

```bash
cp .env.example .env
```

Al iniciar `main.py`, se validan las variables del entorno, sus rangos y la ruta
obligatoria de MediaMTX. Si se configura una ruta del modelo, también se valida.
Las credenciales de SMILE y su clave
privada solo se exigen cuando corresponden. Las opciones con valores por defecto
pueden omitirse. Un error identifica la variable afectada; la validación no
comprueba la conectividad ni la autenticación de los servicios.

**Ejecutable de MediaMTX**

| Variable | Descripción | Ejemplo |
| --- | --- | --- |
| `MEDIAMTX_PATH` | Ruta al ejecutable de MediaMTX. | `./MediaMTX/mediamtx.exe` |
| `INICIAR_MEDIAMTX` | Si es `True`, `main.py` inicia el servidor MediaMTX local. | `False` |
| `MEDIAMTX_DURACION_SEGUNDOS` | Duración de la ejecución en segundos (`0` = indefinida). | `0` |

**Conexión a MediaMTX**

| Variable | Descripción | Ejemplo |
| --- | --- | --- |
| `MEDIAMTX_HOST` | IP o nombre del servidor MediaMTX. Sin este valor el sistema no se conecta a ningún box. | - |
| `MEDIAMTX_PROTOCOLO` | Protocolo de lectura: `srt` (recomendado) o `rtsp`. | `srt` |
| `MEDIAMTX_SRT_PUERTO` | Puerto SRT. | `8890` |
| `MEDIAMTX_RTSP_PUERTO` | Puerto RTSP. | `8554` |
| `MEDIAMTX_LATENCIA_MS` | Latencia de lectura (ms). | `250` |
| `MEDIAMTX_USUARIO` / `MEDIAMTX_CLAVE` | Credenciales de lectura (opcionales, solo si MediaMTX exige autenticación). | - |
| `MEDIAMTX_PASSPHRASE` | Frase de cifrado SRT (opcional). Debe coincidir con la del servidor. | - |
| `MEDIAMTX_CANAL_BOX1` a `MEDIAMTX_CANAL_BOX5` | Path que publica cada box. Un box sin canal queda fuera de la recepción. | `box1` |
| `MEDIAMTX_HOST_BOXn` / `MEDIAMTX_PUERTO_BOXn` | Opcionales: apuntan un box a otro servidor o puerto. | - |

**Recepción de audio**

| Variable | Descripción | Ejemplo |
| --- | --- | --- |
| `MEDIAMTX_MUESTREO_AUDIO` | Frecuencia de muestreo del audio entregado (Hz). | `16000` |
| `MEDIAMTX_CANALES_AUDIO` | Canales de audio (1 = mono). | `1` |
| `MEDIAMTX_MS_AUDIO` | Duración de cada bloque de audio entregado (ms). | `100` |
| `MEDIAMTX_COLA_MAXIMA` | Tamaño máximo de la cola de bloques. | `250` |
| `MEDIAMTX_FFMPEG_PATH` | Ruta al ejecutable de ffmpeg, necesario para leer por SRT. Si se omite, se busca en el `PATH`. | - |
| `MEDIAMTX_PROBE_TCP` | Verificación TCP previa a la conexión. | `True` |

**Reconexión automática**

| Variable | Descripción | Ejemplo |
| --- | --- | --- |
| `MEDIAMTX_TIMEOUT_CONEXION` | Segundos máximos para conectar. | `10` |
| `MEDIAMTX_TIMEOUT_ESTABLECIMIENTO` | Segundos máximos para establecer la conexión. | `8` |
| `MEDIAMTX_TIMEOUT_SIN_DATOS` | Segundos sin datos para declarar una caída. | `15` |
| `MEDIAMTX_RECONEXION_DELAY_INICIAL` | Espera inicial antes de reintentar (s). | `2` |
| `MEDIAMTX_RECONEXION_FACTOR` | Factor multiplicador de la espera entre reintentos. | `2` |
| `MEDIAMTX_RECONEXION_DELAY_MAXIMO` | Espera máxima entre reintentos (s). | `30` |
| `MEDIAMTX_RECONEXION_JITTER` | Variación aleatoria aplicada a la espera. | `0.2` |
| `MEDIAMTX_RECONEXION_MAX_INTENTOS` | Máximo de reintentos (`0` = indefinido). | `0` |
| `MEDIAMTX_INTENTOS_ANTES_DE_ALTERNATIVA` | Intentos con el protocolo primario antes de probar el de respaldo (SRT ↔ RTSP). | `3` |

**MongoDB**

| Variable | Descripción | Ejemplo |
| --- | --- | --- |
| `MONGODB_URI` | URI de conexión a MongoDB, utilizada para el horario de operación, la bitácora y el registro de alertas. | `mongodb://localhost:27017` |
| `MONGODB_DATABASE` | Nombre de la base de datos utilizada por el sistema. | `psicocam` |
| `MONGODB_HORA_OPERACION_COLLECTION` | Colección con el horario de operación. | `hora_operacion` |
| `MONGODB_BITACORA_COLLECTION` | Colección de la bitácora. | `bitacora` |

El registro de alertas utiliza la colección `alertas`.

El documento de horario de operación debe contener los campos `horaInicio` y `horaTermino`, como fechas BSON o cadenas ISO 8601.

**OBS**

| Variable | Descripción | Ejemplo |
| --- | --- | --- |
| `OBS_BOX1_HOST` a `OBS_BOX5_HOST` | Dirección del OBS de cada box. | - |
| `OBS_BOX1_PUERTO` a `OBS_BOX5_PUERTO` | Puerto WebSocket del OBS de cada box. | `4455` |
| `OBS_BOX1_PASSWORD` a `OBS_BOX5_PASSWORD` | Contraseña WebSocket del OBS de cada box. | - |
| `OBS_RED_ESCANEO` | Red a escanear para descubrir los boxes. | - |
| `OBS_PUERTO` | Puerto WebSocket usado en el descubrimiento. | `4455` |
| `OBS_PASSWORD` | Contraseña WebSocket usada en el descubrimiento (la misma para todos los boxes). | - |

**Correo (SMTP)**

| Variable | Descripción | Ejemplo |
| --- | --- | --- |
| `SMTP_HOST` | Servidor SMTP. | - |
| `SMTP_PORT` | Puerto SMTP. | `587` |
| `SMTP_USER` | Usuario SMTP. | - |
| `SMTP_PASSWORD` | Contraseña SMTP. | - |
| `SMTP_FROM` | Remitente que se muestra. Si se omite, se usa `SMTP_USER`. | - |

**Clasificación de alertas**

| Variable | Descripción | Ejemplo |
| --- | --- | --- |
| `MODELO_CLASIFICACION_RUTA` | Ruta opcional al modelo preentrenado guardado con `joblib`. El filtro no entrena modelos en tiempo de ejecución. | `./modelos/clasificacion.joblib` |

El modelo debe haberse entrenado con el vector de características en el orden definido en `clasificacion.py` y exponer `predict(X)`.
Sin un modelo configurado, el pipeline solo genera alertas directas de violencia o planificación suicida; no predice las demás.

La URL de lectura de cada box por SRT se construye como `srt://<host>:<puerto>?streamid=read:<canal>&mode=caller&latency=<microsegundos>`.

### Instalación

1. Clonar el repositorio y cambiarse a la rama de desarrollo:

   ```bash
   git clone [https://github.com/ccampos10/PsicoCam-Deteccion.git](https://github.com/ccampos10/PsicoCam-Deteccion.git)
   cd PsicoCam-Deteccion
   git checkout Dev
   ```

2. Crear el entorno virtual:

   ```bash
   python -m venv entorno
   ```

3. Activar el entorno según el sistema operativo:

   - Windows PowerShell:

     ```powershell
     .\entorno\Scripts\Activate.ps1
     ```

   - Windows CMD:

     ```cmd
     .\entorno\Scripts\activate.bat
     ```

   - Linux / macOS:

     ```bash
     source entorno/bin/activate
     ```

4. Instalar las dependencias:

   ```bash
   pip install -r requirements.txt
   ```

5. Crear el archivo `.env` a partir de `.env.example` y completar las variables.

### Ejecución

Desde la raíz del proyecto:

```bash
python main.py
```

`main.py` muestra el estado de cada box y los bloques de audio recibidos, y ejecuta el orquestador. Para detenerlo, usar `Ctrl + C`.

## Librerías y versiones utilizadas

| Dependencia | Versión | Uso |
| --- | --- | --- |
| obsws-python | 1.8.0 | Control de OBS mediante WebSocket. |
| python-dotenv | 1.2.4 | Lectura de las variables de entorno desde `.env`. |
| numpy | >= 1.26 | Procesamiento numérico de las señales. |
| opencv-python-headless | >= 4.9 | Procesamiento de video e imagen sin interfaz gráfica. |
| pymongo | 4.10.1 | Conexión con MongoDB. |
| librosa | 1.0.0 | Extracción de parámetros acústicos del audio. |

**Software requerido:** Python 3.14, ffmpeg (con SRT), MediaMTX, MongoDB y, opcionalmente, OBS Studio.

### Notas
- La latencia se controla con el parámetro `latency` de SRT. No se usan
  `-flags low_delay` ni `-fflags nobuffer` porque descartan el audio que llega con retraso.

## Prueba de Transcripción Whisper

El proyecto incluye un script de diagnóstico (`prueba_whisper.py`) que permite probar el rendimiento del motor Whisper y el filtro de preparación de audio (VAD dinámico) en tiempo real, utilizando el micrófono local de tu equipo.

Este script simula el comportamiento que tendrán los *boxes* clínicos en el servidor, permitiéndote medir los tiempos de inferencia de tu GPU, el recorte de silencios y la precisión de la transcripción sin necesidad de arrancar la pipeline completa ni el servidor MediaMTX.

### Uso básico

Para iniciar la prueba con la configuración recomendada para hardware con buena VRAM (modelo `large`, ventanas dinámicas de ~6 segundos):

```bash
python prueba_whisper.py
```

### Parámetros disponibles

Puedes ajustar el comportamiento del modelo y de las ventanas dinámicas de captura pasando los siguientes argumentos por consola:

| Argumento | Descripción | Valor por defecto |
| :--- | :--- | :--- |
| `--modelo` | Variante del modelo Whisper a cargar (`large`, `turbo`, `base`, `small`, etc.). | `large` |
| `--ventana` | Duración objetivo de la ventana de audio (en segundos). | `6.0` |
| `--min-ventana` | Tiempo mínimo (en segundos) antes de que el filtro busque una pausa para cortar el bloque. | `4.0` |
| `--max-ventana` | Límite máximo (en segundos) de habla continua antes de forzar un corte en un valle acústico. | `10.0` |
| `--idioma` | Código del idioma esperado para la transcripción. | `es` |

### Ejemplos de ejecución

**1. Prueba de alta velocidad (Modelo Turbo):**
El modelo `turbo` (`large-v3-turbo`) utiliza el mismo codificador que el modelo `large` pero reduce drásticamente las capas del decodificador. Ideal para obtener tiempos de inferencia menores a 1.5s en GPUs de gama de entrada o media, manteniendo casi la misma precisión.
```bash
python prueba_whisper.py --modelo turbo
```

**2. Prueba de alta reactividad (Ventanas cortas):**
Fuerza al VAD a procesar la voz en ráfagas más cortas. Útil para medir la sobrecarga de tu GPU al recibir inferencias con mayor frecuencia. Toma en cuenta que ventanas más cortas generan mayor tiempo total de procesamiento.
```bash
python prueba_whisper.py --ventana 4.0 --min-ventana 2.0 --max-ventana 6.0
```

**3. Prueba en otro idioma:**
Si necesitas evaluar el desempeño de la inferencia forzando a Whisper a transcribir en inglés.
```bash
python prueba_whisper.py --idioma en
```