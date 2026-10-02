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