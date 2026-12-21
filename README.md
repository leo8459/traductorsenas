# Traductor de Señas LSB

Aplicación web local que usa la cámara para reconocer letras y números de la Lengua de Señas Boliviana.

## Cómo iniciarlo en Windows

1. Descarga el proyecto desde GitHub con **Code → Download ZIP** y descomprímelo. Si recibiste un archivo RAR, también puedes descomprimirlo.
2. Abre PowerShell dentro de la carpeta del proyecto, donde están `iniciar.py` y `app.py`.
3. Comprueba que tengas **Python 3.12 de 64 bits** instalado. También necesitarás Google Chrome y una cámara.
4. En PowerShell ejecuta:

   ```powershell
   py -3.12 iniciar.py
   ```

   La primera vez se descargan e instalan automáticamente las dependencias; por eso necesitas Internet. Deja PowerShell abierto mientras uses el traductor.

5. Abre en Chrome:

   **http://localhost:8000/**

   Si la terminal indica que el puerto 8000 está ocupado, abre **http://localhost:8001/**.
6. Acepta el permiso para usar la cámara.

Para apagar el servidor, vuelve a PowerShell y presiona **Ctrl + C**.

## Si tienes problemas

- **Python no aparece:** ejecuta `py -3.12 --version` y confirma que esté instalado Python 3.12.
- **La cámara no funciona:** abre la dirección con `localhost`, permite la cámara en Chrome y cierra otras aplicaciones que la estén usando.
- **No se instalan las dependencias:** revisa la conexión a Internet y vuelve a ejecutar `py -3.12 iniciar.py`.

## Nota

El proyecto está preparado para ejecutarse localmente en Windows; no basta con subirlo a un hosting estático o a `htdocs`.

El reconocimiento básico usa el modelo incluido. Para guardar y entrenar señas personales se necesita MySQL y el archivo privado `database/schema.sql`, que no viene incluido en GitHub.
