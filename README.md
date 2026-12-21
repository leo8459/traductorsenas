# Traductor de señas — Lengua de Señas Boliviana (LSB)

Aplicación web local que usa la cámara para reconocer letras y números de la LSB y añadirlos a un texto editable. El navegador muestra la interfaz; el reconocimiento y el entrenamiento se ejecutan en Python en el mismo equipo.

> **Alcance:** es un prototipo para reconocer señas aisladas. No traduce una conversación continua ni genera palabras automáticamente. La confianza que muestra es una estimación del modelo, no una medida certificada de exactitud.

## Funcionalidades

- Leer una seña con la cámara durante cinco segundos y mostrar la letra o el número más probable.
- Mostrar hasta tres alternativas cuando la lectura tenga opciones parecidas.
- Añadir resultados al texto, corregirlo, agregar espacios, copiarlo y, si se desea, escucharlo en español.
- Guardar ejemplos personales de posturas fijas y entrenar un clasificador para el perfil actual.
- Guardar recorridos de movimiento para **LL, J, Ñ, Z y 10**.
- Consultar ejemplos y materiales de referencia de la LSB.
- Reconocer las letras y los números del **0 al 10**. Para **CH** y **RR**, se agregan las letras correspondientes por separado. El modelo comparte la seña de **O** y **0**, por lo que puede ser necesario corregir el resultado según el contexto.

## Tecnologías y arquitectura

| Parte | Tecnología | Función |
| --- | --- | --- |
| Interfaz | HTML, CSS y módulos JavaScript | Cámara, guía, entrenamiento, lectura y editor de texto. No necesita Node.js ni un paso de compilación. |
| Servidor local | Python, Flask y Waitress | Publica la interfaz y ofrece la API en el equipo. |
| Visión | OpenCV, MediaPipe y ONNX Runtime | Detecta manos y cuerpo, extrae puntos y ejecuta el modelo LSB incorporado. |
| Clasificación personal | NumPy | Compara ejemplos guardados y entrena un clasificador del perfil. |
| Persistencia | MySQL y PyMySQL | Guarda perfiles, ejemplos, movimientos y plantillas precargadas. |
| Modelos y recursos | Archivos incluidos en `assets/` | Modelos de visión, runtime y recursos de la interfaz. |

El servidor procesa los fotogramas localmente. El navegador los envía al servidor Python del mismo equipo; Python extrae los puntos de la mano y descarta el fotograma. Los perfiles y ejemplos que guardes se almacenan en MySQL.

## Requisitos

- Windows con PowerShell para seguir los pasos de instalación de esta guía.
- Python **3.12 de 64 bits**.
- Google Chrome o un navegador compatible con cámara.
- Cámara web integrada o USB.
- MySQL local; se puede usar el incluido con XAMPP. Apache solo hace falta si usarás phpMyAdmin para importar la base.
- Conexión a Internet durante la primera instalación para descargar las dependencias de Python.

Las versiones de las dependencias están fijadas en `requirements.txt`. `iniciar.py` crea un entorno virtual separado en `%LOCALAPPDATA%\TraductorLSB\venv` e instala allí los paquetes.

## Instalación local paso a paso

### 1. Obtener el proyecto

El repositorio de GitHub se descarga como ZIP, no como RAR. Puedes clonarlo con Git:

```powershell
git clone https://github.com/leo8459/traductorsenas.git
Set-Location .\traductorsenas
```

O en GitHub selecciona **Code → Download ZIP**, descomprime el archivo en una carpeta local y abre PowerShell en la carpeta que contiene `iniciar.py`, `app.py`, `requirements.txt`, `lsb/` y `assets/`.

Si recibiste un RAR creado aparte, descomprímelo primero y comprueba que conserve esa misma estructura. No hace falta instalar el proyecto dentro de `htdocs`: Python sirve la aplicación directamente.

### 2. Confirmar Python

```powershell
py -3.12 --version
```

El resultado debe indicar Python 3.12. Si `py` no está disponible, instala Python 3.12 de 64 bits y usa `python iniciar.py` siempre que `python --version` confirme esa versión.

### 3. Iniciar MySQL y preparar la base

1. Abre el panel de XAMPP e inicia **MySQL**.
2. Inicia **Apache** solo si usarás phpMyAdmin para importar un respaldo.
3. El servidor espera una base llamada `traductor_senas`. Por defecto intenta conectarse a `127.0.0.1` con el usuario `root` sin contraseña, configuración típica de XAMPP.
4. Si tienes el respaldo privado `database/schema.sql`, abre [phpMyAdmin](http://localhost/phpmyadmin/), entra en **Importar**, selecciona el archivo y ejecútalo.

**El archivo `database/schema.sql` no se distribuye en este repositorio.** Está excluido por `.gitignore` porque puede contener identificadores y coordenadas de manos. Para habilitar perfiles, plantillas precargadas y entrenamiento personal, obtén ese respaldo desde una copia autorizada y mantenlo privado. `database/motion.sql` solo agrega la tabla de recorridos a una base ya preparada; no crea por sí solo toda la base.

Sin la base o el respaldo, el modo de lectura con el modelo LSB incorporado puede funcionar, pero no estarán disponibles el perfil de MySQL, las señas personales ni las plantillas almacenadas allí.

### 4. Configurar la conexión, si es necesario

Para usar otros datos de conexión, define las variables en la misma ventana de PowerShell antes de iniciar el programa:

```powershell
$env:TRADUCTOR_DB_HOST = "127.0.0.1"
$env:TRADUCTOR_DB_NAME = "traductor_senas"
$env:TRADUCTOR_DB_USER = "root"
$env:TRADUCTOR_DB_PASSWORD = ""
```

Si las variables no se definen, se utilizan los valores predeterminados indicados arriba. No guardes contraseñas en el repositorio.

### 5. Iniciar la aplicación

Desde la carpeta raíz del proyecto ejecuta:

```powershell
py -3.12 iniciar.py
```

En el primer inicio, el script crea el entorno virtual, instala `requirements.txt` y arranca el servidor. Mantén abierta la terminal mientras uses la aplicación.

### 6. Abrir y comprobar el servicio

Abre la dirección que corresponda:

- `http://localhost:8000/` cuando el puerto 8000 esté disponible.
- `http://localhost:8001/` si el puerto 8000 ya está ocupado.

La API de Python escucha en `127.0.0.1:8001`. Para comprobar que cargaron el motor y los modelos, abre:

[http://127.0.0.1:8001/api/ready](http://127.0.0.1:8001/api/ready)

La respuesta esperada indica `Python`, `MediaPipe` y `ONNX Runtime`.

## Guía de uso

1. En la pantalla **Traductor**, pulsa **Activar cámara** y concede el permiso a Chrome.
2. Coloca cara, hombros y manos dentro del encuadre, con buena iluminación.
3. Pulsa **Leer seña**. Durante los cinco segundos, mantén la postura o repite el movimiento completo.
4. Revisa la letra o el número, la confianza estimada y las alternativas. Elige una alternativa si representa mejor la seña.
5. Pulsa **Añadir seña** o activa **Añadir automáticamente**. Puedes editar **Tu texto**, pulsar **Espacio** entre palabras y usar **Copiar**.
6. Para revisar tus ejemplos, abre **Señas guardadas**. El menú **Guía de señas** muestra recursos de referencia.
7. Para guardar una seña personal, abre **Guardar y gestionar mis señas**, selecciona la letra o el número y pulsa **Grabar 5 s**. Mantén visible la postura fija durante la captura.
8. Para **LL, J, Ñ, Z y 10**, realiza el movimiento completo durante la grabación. Se permite guardar hasta 20 recorridos por seña.
9. El entrenamiento de posturas es opcional. Requiere al menos 20 ejemplos de cada una de dos o más posturas fijas. Puedes seguir añadiendo ejemplos, hasta 180 por postura.

Las secciones principales también se pueden abrir con estos fragmentos de URL:

| Sección | Dirección |
| --- | --- |
| Entrenamiento y gestión | `http://localhost:8000/#entrenamiento` |
| Señas guardadas | `http://localhost:8000/#mis-senas` |
| Guía: señas de Bolivia | `http://localhost:8000/#senas-bolivia` |
| Guía: señas del perfil | `http://localhost:8000/#senas-guardadas` |
| Guía: material del Ministerio | `http://localhost:8000/#ministerio` |

Si la interfaz está en el puerto 8001, reemplaza `8000` por `8001`.

### Rutas de la API

Las rutas las usa la interfaz; normalmente no es necesario abrirlas manualmente.

| Método y ruta | Uso |
| --- | --- |
| `GET /` | Interfaz principal. |
| `GET /api/ready` | Comprueba que el motor de visión cargue. |
| `GET /api/references` | Obtiene las etiquetas precargadas disponibles en MySQL. |
| `POST /api/profile` | Carga o migra el perfil del navegador. |
| `POST /api/frame` | Envía un fotograma al motor local para obtener puntos de visión. |
| `POST /api/finish` | Finaliza una lectura o guarda ejemplos de una captura. |
| `POST /api/train` | Entrena el clasificador personal. |
| `POST /api/remove` | Elimina una seña guardada del perfil. |

## Estructura del proyecto

```text
traductorsenas/
├── app.py                       # Servidor Flask/Waitress y API
├── iniciar.py                   # Prepara el entorno e inicia el servidor
├── requirements.txt             # Dependencias Python fijadas por versión
├── index.html                   # Interfaz principal
├── styles.css                   # Estilos
├── app.mjs                      # Cámara, lecturas, perfil y texto
├── ui.mjs                       # Elementos y funciones compartidas de interfaz
├── examples.mjs                 # Ejemplos visuales de señas
├── sign-guide.mjs               # Dibujos y guía de señas guardadas
├── lsb/
│   ├── __init__.py              # Etiquetas y configuración del motor
│   ├── vision.py                # MediaPipe, extracción de puntos y ONNX
│   ├── classifier.py            # Normalización, comparación y entrenamiento
│   ├── motion.py                # Detección de movimientos
│   ├── reading.py               # Combina resultados y alternativas
│   └── storage.py               # Acceso a perfiles y señas en MySQL
├── assets/
│   ├── lsb/                     # Modelo LSB y su licencia
│   ├── mediapipe/               # Modelos y archivos de MediaPipe
│   ├── onnxruntime/             # Runtime ONNX incluido
│   └── ui/                      # Imágenes, iconos y fuentes
├── database/
│   ├── motion.sql               # Tabla de recorridos para esquema existente
│   ├── import_pretraining.py    # Importa plantillas desde el ZIP de referencias
│   ├── migrar_esquema.py        # Migra el esquema anterior en inglés
│   ├── export.py                # Genera un respaldo privado
│   └── schema.sql               # Respaldo privado; no está en GitHub
├── capturar.py                  # Captura voluntaria para evaluación académica
├── evaluar.py                   # Evalúa fotos separadas por participante
└── tests/
    └── test_motor.py            # Pruebas existentes del motor
```

## Base de datos y respaldos

La aplicación usa estas tablas:

| Tabla | Contenido |
| --- | --- |
| `perfiles` | Identificador del perfil y modelo personal entrenado. |
| `senas` | Etiquetas, orden y ejemplos de posturas guardadas. |
| `movimientos_senas` | Recorridos guardados para señas dinámicas. |
| `senas_precargadas` | Plantillas de referencia cargadas desde imágenes. |
| `archivos_preentrenamiento` | Partes del ZIP de referencia almacenadas en la base. |

`database/migrar_esquema.py` es para migrar una base existente desde tablas antiguas en inglés; no es un instalador para una base vacía. `database/export.py` crea `database/schema.sql` desde una base ya cargada. Ese respaldo contiene datos de perfiles y no debe publicarse ni compartirse sin autorización.

## Despliegue y seguridad

Esta versión está preparada para ejecutarse localmente. **No se puede subir tal cual a un hosting público o abrir desde otra computadora de la red.** El backend acepta solicitudes solo desde `localhost` o `127.0.0.1`, escucha en direcciones de loopback y la interfaz fija la API en `127.0.0.1:8001`.

Para publicarla en un servidor habría que adaptar el host de la API, el acceso a cámara y la validación de origen, además de configurar HTTPS, autenticación, acceso seguro a MySQL y protección de datos. No expongas el servidor Waitress actual directamente a Internet.

## Solución de problemas

| Problema | Qué revisar |
| --- | --- |
| La primera ejecución no instala paquetes | Comprueba que Python sea 3.12 de 64 bits, que haya conexión a Internet y que PowerShell esté en la raíz del proyecto. Vuelve a ejecutar `py -3.12 iniciar.py`. |
| Aparece un error de conexión a MySQL o HTTP 503 | Inicia MySQL en XAMPP, revisa `TRADUCTOR_DB_HOST`, `TRADUCTOR_DB_NAME`, usuario y contraseña. Para perfiles y plantillas, importa el respaldo privado correcto. |
| No existe `database/schema.sql` | Es normal que falte en GitHub: el archivo está ignorado por contener datos privados. Recupéralo desde una copia autorizada; `motion.sql` no reemplaza el esquema completo. |
| La cámara no se activa | Abre la aplicación desde `localhost`, permite la cámara en Chrome, cierra otras aplicaciones que la estén usando y revisa los permisos de cámara de Windows. No uses la IP de otra computadora. |
| Python no inicia porque el puerto está ocupado | Cierra una instancia anterior del traductor y vuelve a ejecutar `iniciar.py`. Si el puerto 8000 está ocupado, abre la dirección en el puerto 8001. |
| Faltan modelos o no carga MediaPipe/ONNX | Descarga el ZIP completo de GitHub o vuelve a clonar el repositorio. No elimines `assets/lsb/` ni `assets/mediapipe/`. |
| La lectura muestra opciones incorrectas o poca confianza | Mejora la luz, acerca las manos, mantenlas completas dentro del encuadre y repite la seña. Para personalizar posturas, graba más ejemplos del mismo modo. La confianza no garantiza que la etiqueta sea correcta. |
| Desapareció el perfil personal | El perfil se identifica en el almacenamiento local del navegador. Otro navegador, otro origen (`localhost` frente a `127.0.0.1`) o cambiar de puerto puede crear un perfil diferente. Evita borrar los datos del sitio. |

## Comprobaciones de desarrollo

Para ejecutar las pruebas existentes desde la raíz, con el entorno del proyecto activo:

```powershell
& "$env:LOCALAPPDATA\TraductorLSB\venv\Scripts\python.exe" -m unittest discover -s tests -v
```

Este comando ejecuta la suite incluida en `tests/`; no mide la precisión con personas nuevas. Para una evaluación académica separada, `capturar.py` y `evaluar.py` trabajan con fotografías organizadas por participante y no forman parte del arranque normal de la aplicación.

## Licencias de terceros

Conserva los avisos de licencia incluidos en `assets/lsb/`, `assets/mediapipe/`, `assets/onnxruntime/` y `assets/ui/` al redistribuir el proyecto. El modelo LSB y su preprocesamiento original se atribuyen a Freddy Villca Villegas. Su licencia está en `assets/lsb/LICENSE.txt`.
