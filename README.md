# Traductor de Se�as LSB

Aplicaci�n web local que usa la c�mara para reconocer letras y n�meros de la Lengua de Se�as Boliviana.

## C�mo iniciarlo en Windows

1. Descarga el proyecto desde GitHub con **Code  Download ZIP** y descompr�melo. Si recibiste un archivo RAR, tambi�n puedes descomprimirlo.
2. Abre PowerShell dentro de la carpeta del proyecto, donde est�n `iniciar.py` y `app.py`.
3. Comprueba que tengas **Python 3.12 de 64 bits** instalado. Tambi�n necesitar�s Google Chrome y una c�mara.
4. En PowerShell ejecuta:

   ```powershell
   py -3.12 iniciar.py
   ```

   La primera vez se descargan e instalan autom�ticamente las dependencias; por eso necesitas Internet. Deja PowerShell abierto mientras uses el traductor.

5. Abre en Chrome:

   **http://localhost:8000/**

   Si la terminal indica que el puerto 8000 est� ocupado, abre **http://localhost:8001/**.
6. Acepta el permiso para usar la c�mara.

Para apagar el servidor, vuelve a PowerShell y presiona **Ctrl + C**.

## Si tienes problemas

- **Python no aparece:** ejecuta `py -3.12 --version` y confirma que est� instalado Python 3.12.
- **La c�mara no funciona:** abre la direcci�n con `localhost`, permite la c�mara en Chrome y cierra otras aplicaciones que la est�n usando.
- **No se instalan las dependencias:** revisa la conexi�n a Internet y vuelve a ejecutar `py -3.12 iniciar.py`.

## Nota

El proyecto est� preparado para ejecutarse localmente en Windows; no basta con subirlo a un hosting est�tico o a `htdocs`.

El reconocimiento b�sico usa el modelo incluido. Para guardar y entrenar se�as personales se necesita MySQL y el archivo privado `database/schema.sql`, que no viene incluido en GitHub.

