# Traductor de Señas LSB

Esta aplicación usa la cámara de tu computadora para reconocer letras y números de la Lengua de Señas Boliviana (LSB).

## Antes de empezar

Necesitas Windows, Python 3.12, Google Chrome, una cámara y conexión a Internet para la primera ejecución.

Para usar las señas precargadas y guardar o entrenar señas personales, instala **XAMPP** y consigue el respaldo **`traductor_senas (1).sql`**. Si solo quieres probar el reconocimiento básico con el modelo incluido, puedes pasar directamente de la descarga del proyecto a [Iniciar el traductor](#iniciar-el-traductor).

Abre PowerShell y comprueba que tienes Python 3.12 instalado.

```powershell
py -3.12 --version
```

Si aparece `Python 3.12.x`, elige **una sola opción** según cómo recibiste el proyecto. Si el comando falla, instala Python 3.12 con el lanzador `py` y vuelve a abrir PowerShell.

## Opción 1. Desde un archivo RAR

1. Haz clic derecho en el archivo `.rar` y extrae todo su contenido con WinRAR o 7-Zip.
2. Abre la carpeta extraída en el Explorador de archivos. Si hay otra carpeta dentro, entra hasta que veas `iniciar.py`, `requirements.txt` y la carpeta `assets` juntos.
3. Busca `traductor_senas (1).sql` entre los archivos extraídos. Si lo recibiste por separado, guárdalo en **Descargas**.
4. Continúa en [Importar la base de datos](#importar-la-base-de-datos).

## Opción 2. Desde GitHub

1. Instala Git para Windows si aún no lo tienes.
2. Abre en el Explorador de archivos la carpeta donde quieres guardar el proyecto. Escribe `powershell` en la barra de direcciones y presiona **Enter**.
3. Ejecuta estos comandos para clonar el [repositorio de GitHub](https://github.com/leo8459/traductorsenas) y entrar en la carpeta del proyecto.

   ```powershell
   git clone https://github.com/leo8459/traductorsenas.git
   Set-Location .\traductorsenas
   ```

4. Solicita `traductor_senas (1).sql` a quien te entregó el proyecto y guárdalo en **Descargas**. El respaldo se distribuye por separado porque contiene datos de perfiles y muestras de señas.
5. Continúa en [Importar la base de datos](#importar-la-base-de-datos). Puedes dejar PowerShell abierto para iniciar el traductor después.

Si prefieres descargar el proyecto sin instalar Git, abre el repositorio y elige **Code → Download ZIP**. Extrae el ZIP, abre la carpeta que contiene `iniciar.py` y continúa desde el paso 4 de esta opción.

## Importar la base de datos

Haz esta importación **una sola vez por instalación**, tanto si usaste el RAR como si descargaste el proyecto desde GitHub. Puedes seleccionar el archivo desde **Descargas**. Copiarlo a la carpeta del proyecto no carga los datos en MySQL.

1. Abre el panel de XAMPP e inicia **Apache** y **MySQL**.
2. Entra en [phpMyAdmin](http://localhost/phpmyadmin/) y busca `traductor_senas` en el panel izquierdo.
3. Prepara una base de datos vacía para la importación.
   - **Si no existe**, pulsa **Nueva**, escribe `traductor_senas`, elige el cotejamiento `utf8mb4_unicode_ci` y pulsa **Crear**.
   - **Si ya existe y está vacía**, continúa con el paso 4.
   - **Si contiene tablas**, evita importar encima de ellas. Si ya cargaste este respaldo, pasa a [Iniciar el traductor](#iniciar-el-traductor). Si hay otros datos, haz una copia de seguridad antes de cualquier cambio.
4. Selecciona **traductor_senas** en el panel izquierdo y abre la pestaña **Importar**.
5. Pulsa **Seleccionar archivo**, elige `traductor_senas (1).sql`, conserva el formato **SQL** y pulsa **Importar** al final de la página.
6. Espera el mensaje de éxito. En **Estructura** comprueba que aparezcan las cinco tablas del respaldo.

   - `archivos_preentrenamiento`
   - `movimientos_senas`
   - `perfiles`
   - `senas`
   - `senas_precargadas`

El respaldo ya usa el esquema en español. No necesitas ejecutar `database/migrar_esquema.py` ni importar otro SQL. Mantén el respaldo fuera del repositorio público.

## Iniciar el traductor

Mantén **MySQL** activo si vas a usar la base de datos. Si aún no tienes PowerShell abierto en la carpeta que contiene `iniciar.py`, abre esa carpeta en el Explorador de archivos, escribe `powershell` en la barra de direcciones y presiona **Enter**.

Ejecuta el siguiente comando.

```powershell
py -3.12 iniciar.py
```

## Cómo usar el traductor

1. Espera a que PowerShell muestre la dirección del servidor. La primera vez, `iniciar.py` crea un entorno de Python e instala las dependencias automáticamente. Deja la terminal abierta.
2. Abre [http://localhost:8001/](http://localhost:8001/) en Chrome.
3. Pulsa **Activar cámara** y acepta el permiso del navegador. Encuadra tu cara, hombros y manos.
4. Pulsa **Leer seña** y mantén la postura o repite el movimiento durante 5 segundos. Revisa el resultado en pantalla.
5. Si importaste la base de datos, abre **Guardar y gestionar mis señas** para grabar y entrenar tus propios ejemplos.

Para **detener el servidor**, presiona **Ctrl + C** en PowerShell. La próxima vez, inicia MySQL en XAMPP si usas la base de datos y vuelve a ejecutar `py -3.12 iniciar.py` desde la carpeta del proyecto.

## Si tienes problemas

- **Aparece un aviso de MySQL.** Comprueba que MySQL esté activo y que `traductor_senas` contenga las cinco tablas. Por defecto, la aplicación se conecta a `127.0.0.1` con el usuario `root` y la contraseña vacía. Si tu configuración es distinta, define `TRADUCTOR_DB_HOST`, `TRADUCTOR_DB_USER` y `TRADUCTOR_DB_PASSWORD` en PowerShell antes de iniciar el servidor.
- **PowerShell no encuentra `iniciar.py`.** Abre la terminal en la carpeta donde ves ese archivo.
- **Falla la instalación de dependencias.** Revisa tu conexión a Internet y vuelve a ejecutar `py -3.12 iniciar.py`.
- **La página no abre.** Comprueba que el servidor siga activo y usa [http://localhost:8001/](http://localhost:8001/). Abrir `index.html` directamente o copiar el proyecto a `htdocs` no inicia el servidor de Python.
- **La cámara no funciona.** Revisa los permisos de cámara en Chrome y cierra otras aplicaciones que la estén usando.
