# Bitácora y horario mediante la API

Configurar en el entorno (no subir contraseñas a Git):

```dotenv
API_URL=https://backend.example.cl
API_CORREO=cuenta-del-sistema@example.cl
API_PASSWORD=contraseña-configurada-en-el-backend
```

`API_URL` es la raíz del backend, sin `/api`. Ambos adaptadores implementan
las interfaces existentes y usan `ClienteAPI`: login diferido en `/api/login`,
cookie conservada por `requests.Session`, timeout de 10 segundos y una sola
renovación ante 401. Los errores de red/403/500 se propagan al consumidor.
No se repite automáticamente un POST que falle por timeout, pues podría haberse guardado.

## BitacoraAPI

```python
from datetime import datetime
from src.Adaptadores.BitacoraAPI import BitacoraAPI
from src.entidades.SystemInfo import SystemInfo, NivelError

bitacora = BitacoraAPI()
try:
    identificador = bitacora.registrar(
        SystemInfo("Conexión iniciada", NivelError.INFORMACION, datetime.now().astimezone()),
        usuario="Box-1", accion="conexion",
    )
finally:
    bitacora.cerrar()
```

POST `/api/bitacora` recibe `fecha_hora`, `usuario`, `clasificacion`, `accion`,
`detalle` y `alerta`. `alerta` es un ObjectId hexadecimal de 24 caracteres o
`null` para eventos sin alerta asociada. Retorna 201 con el registro formateado
y su `id`; el adaptador retorna ese identificador. Se conserva la fecha enviada.
Usar fechas ISO con zona horaria evita ambigüedades entre equipos.
La mención a `/api/alertas` en una subtarea contradice la descripción: se usa `/api/bitacora`.

## HorarioOpAPI

```python
from src.Adaptadores.HorarioOpAPI import HorarioOpAPI

horario = HorarioOpAPI()
try:
    inicio, fin = horario.obtenerHorario()
finally:
    horario.cerrar()
```

Consulta GET `/api/configuracion` y lee `horaOperacion.hora_inicio` y
`horaOperacion.hora_termino` en formato HH:MM. Retorna dos datetime en la fecha
local del equipo, sin zona explícita, compatibles con el orquestador actual.
El equipo debe tener configurada la zona horaria institucional.
Si el horario cruza medianoche, devuelve el intervalo nocturno actual cuando
corresponde, o el que comienza hoy. Horas iguales o inválidas producen ValueError.

## Alcance y pruebas

El pipeline usa BitacoraAPI y el orquestador usa BitacoraAPI y HorarioOpAPI
por defecto. El gestor de procesos y los filtros reciben esa bitácora mediante
inyección. El orquestador sigue permitiendo adaptadores inyectados para pruebas.
Se debe desplegar primero el endpoint del backend y configurar las credenciales
en cada equipo. Los adaptadores Mongo antiguos se conservan para compatibilidad.
AlertasMongo todavía se utiliza para registrar alertas: esta integración migra
solo bitácora y horario. No quitar aún la configuración Mongo de detección.

Detección: `python -m unittest tests.test_adaptadores_api -v`.
Backend: `node --test tests/crearBitacora.test.cjs tests/horaBitacora.test.js`.
Las pruebas automatizadas usan dobles HTTP o repositorio en memoria, no MongoDB real.
