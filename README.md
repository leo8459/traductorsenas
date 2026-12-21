# Traductor de señas

Prototipo que reconoce el abecedario y los números de la Lengua de Señas Boliviana (LSB) desde la cámara y los convierte en texto.

## Ejecutar con Python

1. Instala Python 3.12 de 64 bits e inicia **MySQL** en XAMPP. En este equipo la base ya está creada.
2. En un equipo nuevo, inicia Apache para abrir [phpMyAdmin](http://localhost/phpmyadmin/) e importa la copia privada `database/schema.sql`. Si ya tenías el esquema con las referencias y solo falta la tabla de movimientos, importa `database/motion.sql` dentro de `traductor_senas`.
3. El servidor Python utiliza `127.0.0.1`, `traductor_senas` y el usuario local `root` sin contraseña de XAMPP. Para cambiarlos define `TRADUCTOR_DB_HOST`, `TRADUCTOR_DB_NAME`, `TRADUCTOR_DB_USER` y `TRADUCTOR_DB_PASSWORD`.
4. Abre PowerShell y ejecuta estos comandos. La primera ejecución instala las dependencias de `requirements.txt` en un entorno privado bajo `%LOCALAPPDATA%\TraductorLSB\venv`. Mantén abierta la terminal mientras uses la aplicación.

   ```powershell
   Set-Location 'C:\xampp\htdocs\traductorseñas'
   python iniciar.py
   ```

5. Para conservar tu perfil abre [localhost:8000](http://localhost:8000/) en el mismo navegador y recarga con **Ctrl + F5**. Python sirve la aplicación en ese puerto si está disponible. Si hay un servidor anterior usando el 8000, abre [localhost:8001](http://localhost:8001/). En ambos casos el reconocimiento y el entrenamiento se ejecutan en Python.
6. Pulsa **Activar cámara** y permite el acceso en Chrome. En la parte superior verás si se cargaron tus señas guardadas.
7. Encuadra la cara, los hombros y las manos. Pulsa **Leer seña** y mantén la posición o repite el movimiento durante 5 segundos. Una sola lectura consulta el modelo LSB, las posturas precargadas y tus ejemplos personales.
8. Verás una letra o número principal, su fuente, la **Confianza estimada** y hasta tres opciones parecidas. Pulsa una opción para seleccionarla. Si la lectura es dudosa, elige una seña o vuelve a intentarlo. Puedes desactivar **Leer en voz alta**.
9. Pulsa **Añadir seña** para incluir el resultado en **Tu texto** o activa **Añadir automáticamente**. Cada lectura se añade como máximo una vez. Usa **Espacio** para separar palabras y **Copiar** cuando termines.

Abre **Cómo usar** para consultar los pasos en cualquier momento.

Si ya añadiste la seña, puedes elegir otra opción para reemplazarla sin duplicarla. Si editaste el texto después de añadirla, se conserva tu edición.

Para los movimientos, la **Confianza estimada** considera la continuidad de la postura durante el recorrido y el parecido con tus secuencias si están disponibles. Para las posturas fijas se calcula con el parecido de las posturas guardadas y las puntuaciones del modelo LSB. En cada instante se conserva el mayor valor por seña, se limita la suma al 100 % y se promedian los valores durante los 5 segundos. Las pausas y las coincidencias débiles reducen el porcentaje. Las opciones visibles pueden sumar menos del 100 % porque se omiten las que tienen poco apoyo. Es una estimación de esa lectura y no garantiza que la traducción sea correcta.

Pulsa **Pantalla completa** en la esquina superior derecha de la cámara para ampliar la imagen. Si el navegador bloquea la pantalla completa, la cámara ocupará la ventana. Pulsa **Salir** o **Esc** para volver. Para grabar ejemplos en la vista ampliada, abre primero **Guardar y gestionar mis señas**.

### Practicar con los ejemplos

Pulsa una foto en **Ejemplos** para ampliarla y leer cómo colocar la mano. **Ver todos** permite elegir cualquiera de las 39 señas. Puedes practicar sin encender la cámara. Las fotos son referencias y consultarlas no modifica la lectura ni el texto.

Para practicar **SOL**, muestra la S, la O y la L por separado. Para escribir **2026**, muestra 2, 0, 2 y 6. Pulsa **Leer seña** para cada paso. Cuando se reconozca la seña, se resaltará su foto.

### Comprobar el servidor

Abre [el estado del motor](http://127.0.0.1:8001/api/ready). Debe indicar Python, MediaPipe y ONNX Runtime.

**Privacidad.** La API y los modelos funcionan en este equipo. El navegador envía fotogramas JPEG al servidor Python local. Los fotogramas se descartan después de extraer los puntos. Conserva el ZIP, la copia SQL y los datos de participantes en privado.

### Usar las señas precargadas

Al importar `database/schema.sql` ya dispones del preentrenamiento. Recarga [el traductor](http://localhost:8000/). Arriba verás **33 precargadas**. En [Señas guardadas](http://localhost:8000/#mis-senas) puedes desplegar **Señas precargadas** y pulsar una para consultar el ejemplo de la guía. Activa la cámara y pulsa **Leer seña**. Funciona incluso con un perfil vacío.

El ZIP contiene 40 imágenes. MediaPipe extrajo 21 puntos de la mano de cada una de las 33 posturas fijas. El traductor compara estos puntos con tu mano durante la lectura. Cada foto aporta una plantilla. La precisión puede variar con el ángulo de la mano, la luz y las diferencias entre personas. Tus ejemplos se mantienen separados y puedes seguir añadiéndolos.

Las 7 imágenes de **CH, J, LL, Ñ, RR, Z y 10** incluyen movimientos. Una foto con flechas no aporta la secuencia de posiciones necesaria para aprenderlos. Se conservan como referencias. El modelo LSB original sigue procesando J, LL, Ñ, Z y 10. Para CH y RR muestra las dos letras por separado. Los pesos del modelo ONNX permanecen intactos.

En phpMyAdmin puedes comprobar el contenido con esta consulta.

```sql
SELECT tipo, COUNT(*) AS cantidad, GROUP_CONCAT(etiqueta ORDER BY etiqueta) AS etiquetas
FROM traductor_senas.senas_precargadas
GROUP BY tipo;
```

**Regenerar las plantillas de consulta es opcional.** Después de instalar las dependencias, ejecuta en PowerShell desde la carpeta del proyecto.

```powershell
& "$env:LOCALAPPDATA\TraductorLSB\venv\Scripts\python.exe" database\import_pretraining.py "$env:USERPROFILE\Downloads\drive-download-20261217T181841Z-1-001.zip"
```

El importador espera las 40 imágenes PNG de esta lámina en la raíz del ZIP. Verifica la copia en MySQL antes de confirmar la transacción. Repetir la importación del mismo archivo actualiza sus plantillas sin duplicar las filas. Recarga la página tras la importación.

### Migrar la base completa

El archivo `database/schema.sql` incluye la estructura de `perfiles` y `senas`, las claves, la fecha de actualización de cada perfil, el modelo personalizado si existe y todos los ejemplos de cada seña en su orden original. Incluye las secuencias de `movimientos_senas`, las plantillas y referencias de `senas_precargadas` y el ZIP completo en `archivos_preentrenamiento`, dividido en partes ordenadas por `numero_parte` para respetar el límite de MySQL. Es una copia del momento de la exportación.

### Tablas de la base de datos

Los nombres de tablas, columnas e índices están en español. `id_perfil` conecta las señas y los movimientos con su perfil. Las claves foráneas eliminan automáticamente esos datos relacionados cuando se elimina una seña o un perfil.

| Tabla | Qué guarda | Columnas principales |
| --- | --- | --- |
| `perfiles` | Cada perfil personal del navegador y los pesos de su modelo entrenado. | `id_perfil`, `modelo_json`, `actualizado_en` |
| `senas` | Las letras o números guardados por perfil, su orden y sus ejemplos de postura. | `id_perfil`, `etiqueta`, `orden`, `ejemplos_json` |
| `movimientos_senas` | Los recorridos grabados para señas como J, LL, Ñ, Z y 10. | `id_perfil`, `etiqueta`, `numero_grabacion`, `trayectoria_json` |
| `senas_precargadas` | Plantillas de señas preparadas desde el archivo de preentrenamiento. | `huella_sha256`, `etiqueta`, `tipo`, `rasgos_json` |
| `archivos_preentrenamiento` | El ZIP original dividido en partes para guardarlo en MySQL. | `huella_sha256`, `numero_parte`, `nombre_archivo`, `datos` |

Si ya tienes una base con los nombres antiguos, primero crea un respaldo SQL desde **phpMyAdmin → Exportar**. Después aplica la migración y actualiza el archivo de copia del proyecto:

```powershell
& "$env:LOCALAPPDATA\TraductorLSB\venv\Scripts\python.exe" database\migrar_esquema.py
& "$env:LOCALAPPDATA\TraductorLSB\venv\Scripts\python.exe" database\export.py
```

La migración renombra las tablas y columnas, ajusta sus claves foráneas y traduce los nombres internos del modelo y los tipos de seña. La exportación deja `database/schema.sql` con el esquema y los datos actuales. La migración conserva los registros existentes y se puede volver a ejecutar después de completarse.

1. Si grabaste más señas, actualiza la copia desde la carpeta del proyecto en el equipo de origen. El siguiente comando reemplaza `database/schema.sql`. Guarda una copia aparte si quieres conservar la versión anterior.

   ```powershell
   & "$env:LOCALAPPDATA\TraductorLSB\venv\Scripts\python.exe" database\export.py
   ```

2. En el equipo de destino, inicia MySQL y Apache, abre phpMyAdmin e importa el archivo como se indica en el paso 3 de instalación. Para restaurar todos los datos de la copia utiliza una base vacía. Si ya existe un perfil con el mismo identificador, se conserva completo y se omite su importación.
3. Para comprobar los datos, abre la pestaña **SQL** de phpMyAdmin y ejecuta la consulta.

   ```sql
   SELECT etiqueta AS sena, JSON_LENGTH(ejemplos_json) AS ejemplos
   FROM traductor_senas.senas
   ORDER BY id_perfil, orden;
   ```

El navegador identifica el perfil mediante un dato local. Al cambiar de equipo, navegador, dirección o puerto, la aplicación puede mostrar un perfil nuevo aunque las filas importadas estén en MySQL.

### Guía de señas

Abre **Guía de señas** en el menú superior. Desde el puerto 8000 puedes entrar directamente a cada sección.

- [Señas de Bolivia](http://localhost:8000/#senas-bolivia) reúne videos del [abecedario](https://www.youtube.com/watch?v=03JluZsqVhs) y los [números del 1 al 50](https://www.youtube.com/watch?v=Rtyn_dSUaug).
- [Señas guardadas internas](http://localhost:8000/#senas-guardadas) muestra las señas que guardaste en MySQL con este perfil. Mueve el control debajo de cada dibujo para ver otros ejemplos. Los puntos reconstruyen una postura aproximada y la orientación puede aparecer invertida.
- [Del Ministerio](http://localhost:8000/#ministerio) incluye la [lámina del Ministerio de Salud y Deportes, página 46](https://www.minsalud.gob.bo/component/jdownloads/send/20-normas-discapacidad/702-guia-del-buen-trato-a-las-personas-con-discapacidad-en-los-servicios-de-salud?Itemid=519#page=46) con fotografías del abecedario y los números del 1 al 10.

### Pasar a MySQL los datos guardados anteriormente

La versión anterior guardaba el perfil en el navegador. Para migrarlo, inicia MySQL y el servidor que usabas antes. Abre esta versión desde **el mismo perfil de Chrome y la misma dirección** donde entrenaste las señas. La aplicación detecta el perfil local y lo copia a MySQL automáticamente. Abre **Guardar y gestionar mis señas** debajo de la cámara para ver el mensaje **«Perfil anterior migrado y guardado en MySQL»**. Conserva los datos del sitio hasta confirmar la migración. En phpMyAdmin puedes verificarla abriendo `traductor_senas` y revisando que haya registros en `perfiles` y `senas`.

## Señas disponibles

El modelo incluye las 27 letras de la A a la Z con Ñ, la seña de LL y los números del 0 al 10. Para escribir números mayores, muestra cada dígito por separado. El modelo original comparte una clase para O y 0. Si hay una coincidencia estable con la O o el 0 de tu perfil se respeta esa etiqueta. En caso contrario se escribe 0 después de un dígito y O en los demás casos. Puedes corregirlo en **Tu texto**. Las señas individuales de CH y RR que figuran en la lámina oficial se escriben componiendo sus dos letras. [Lámina de LSB del Ministerio de Salud](https://www.minsalud.gob.bo/component/jdownloads/send/20-normas-discapacidad/702-guia-del-buen-trato-a-las-personas-con-discapacidad-en-los-servicios-de-salud?Itemid=519#page=46)

## Entrenar y leer LL, J, Ñ, Z y 10

1. Abre [Guardar y gestionar mis señas](http://localhost:8000/#entrenamiento), activa la cámara y elige una opción marcada como **Movimiento**.
2. Coloca una sola mano en la posición inicial y pulsa **Grabar movimiento · 5 s**. Realiza el recorrido una vez, sin sacar la mano del encuadre. Con **Mostrar puntos de la mano** activo verás el trazo en color turquesa. Si el recorrido está incompleto, vuelve a intentarlo más despacio.
3. Cuando aparezca **Movimiento guardado**, pulsa **Leer seña** y repite el recorrido. El reconocimiento usa el primer ejemplo guardado de inmediato. También hay reglas de movimiento para probar las cinco señas antes de grabar ejemplos.
4. Usa **Seguir entrenando** para añadir hasta 20 recorridos por seña. En **Señas guardadas** el punto verde marca el inicio de cada recorrido y la barra permite cambiar de grabación.

| Seña | Movimiento |
| --- | --- |
| LL | Forma una L y desliza la mano hacia un lado. |
| J | Levanta el meñique, baja la mano y termina con una curva. |
| Ñ | Forma una N y desplaza la mano hacia un lado y de vuelta. |
| Z | Con el índice, traza una línea horizontal, una diagonal hacia abajo y otra horizontal. |
| 10 | Con el puño cerrado, levanta el pulgar y muévelo de lado a lado. |

La cámara toma puntos de la mano y guarda 16 pasos por recorrido en `movimientos_senas`. Cada paso conserva el desplazamiento y la forma de la mano. El video queda en el dispositivo y se descarta. Los antiguos ejemplos de postura se conservan. Si habías grabado alguna de estas cinco señas antes de esta actualización, vuelve a grabar su recorrido para personalizarlo.

Para comprobar los movimientos guardados en phpMyAdmin, ejecuta esta consulta.

```sql
SELECT etiqueta, COUNT(*) AS movimientos FROM traductor_senas.movimientos_senas GROUP BY etiqueta;
```

## Guardar tus propias señas

Debajo de **Consejo para empezar** encontrarás [Señas guardadas](http://localhost:8000/#mis-senas). Mueve la barra de cada dibujo para repasar tus ejemplos sin activar la cámara. Pulsa **Gestionar mis señas** para grabar más ejemplos o quitar una seña.

1. Activa la cámara y abre **Guardar y gestionar mis señas** debajo de ella, en la misma pantalla del traductor.
2. Para una postura fija, elige una letra o número, pulsa **Grabar 5 s** y mantén la posición. Puedes guardar hasta 39 señas distintas por perfil.
3. Para sumar ejemplos, pulsa **Seguir entrenando** al lado de la seña. Comprueba la selección y pulsa **Añadir ejemplos · 5 s**. Cada grabación conserva los ejemplos anteriores y muestra el nuevo total. Puedes guardar hasta 180 ejemplos por postura fija.
4. Una vez guardada, la seña ya participa en **Leer seña**, incluso si es la única de tu perfil. El modelo LSB sigue disponible en la misma lectura.
5. Con dos o más posturas fijas y al menos 20 ejemplos de cada una puedes pulsar **Entrenar mis señas**. Si ya entrenaste un modelo, pulsa **Seguir entrenando el modelo** para actualizarlo con tus ejemplos a partir de los pesos guardados. Este paso es opcional.

Python procesa la cámara y guarda las coordenadas y el modelo personalizado en MySQL. El navegador conserva un identificador para recuperar el perfil. Si borras los datos del sitio, se generará otro identificador.

## Comparación con la guía del proyecto final

La demo reconoce las cinco vocales y las demás letras estáticas. El entrenamiento personal admite posturas, números y cinco recorridos. Las 40 láminas quedan como referencias. La demo puede consultar las 33 plantillas fijas por semejanza. La red personal se entrena solo con grabaciones del perfil. La evaluación académica se ejecuta por separado, sin cargar MySQL, las láminas ni el modelo de terceros.

**Falta realizar la evaluación con personas nuevas.** Los 252 ejemplos guardados de A, B, C, D y E pertenecen a un solo perfil. No permiten documentar una prueba con personas distintas ni reconstruir las fotografías necesarias para la CNN. La confianza mostrada durante una lectura tampoco mide la exactitud del sistema.

1. Reúne fotos LSB de 3 a 5 participantes con su permiso. Varía iluminación, fondo y posición. Usa un código diferente por persona y conserva todas sus sesiones juntas. Guarda los archivos JPG o PNG con una mano visible fuera del directorio web.
2. Organiza las carpetas por participante y después por letra. Por ejemplo, `Documentos\LSB\P01\A\01.jpg`, `Documentos\LSB\P01\E\01.jpg` y así para A, E, I, O y U de P01, P02 y P03. Evita duplicar fotografías o cambiar de código a una misma persona.
3. Si necesitas tomar las fotos, cierra la cámara de la demo y ejecuta el comando siguiente. **Espacio** guarda el recorte del recuadro verde, **N** cambia de letra y **Esc** cierra la cámara. Revisa que el recorte muestre únicamente la mano. Repite con P02, P03 y los demás participantes. Este capturador es independiente del traductor.

   ```powershell
   & "$env:LOCALAPPDATA\TraductorLSB\venv\Scripts\python.exe" capturar.py "$env:USERPROFILE\Documents\LSB" P01
   ```

4. Ejecuta el comparador con la ruta de tus fotos. Para ampliar la prueba a las 24 letras estáticas, añade `--letras ABCDEFGHIKLMNOPQRSTUVWXY` en ambos comandos cuando todas estén presentes para cada persona.

   ```powershell
   & "$env:LOCALAPPDATA\TraductorLSB\venv\Scripts\python.exe" evaluar.py "$env:USERPROFILE\Documents\LSB"
   ```

5. Revisa `resultados.json` en la carpeta de las fotos. Cada ronda reserva a una persona completa y entrena KNN y una CNN pequeña desde cero con las demás. KNN usa los 21 puntos normalizados. La CNN usa recortes de la mano en gris de 32 × 32. El informe muestra el número de fotos, descartes, exactitud, F1 macro, F1 por clase y matriz de confusión por participante y en conjunto. Las filas son las clases reales y las columnas las predicciones. Revisa especialmente M, N y P al ampliar el alfabeto. Las métricas corresponden a imágenes con una mano detectable.

## Implementación

- `app.py` sirve la aplicación con Flask y Waitress y atiende la API. `lsb/storage.py` accede a MySQL con PyMySQL.
- `lsb/vision.py` procesa los fotogramas con OpenCV, MediaPipe y ONNX Runtime. El modelo LSB procesa secuencias de 30 fotogramas de 138 valores.
- `lsb/classifier.py` normaliza los 21 puntos respecto a la muñeca y el tamaño de la mano, compara vecinos y entrena una red de 32 neuronas ocultas con NumPy.
- `lsb/motion.py` analiza los trazos y compara los 16 pasos de cada recorrido. `lsb/reading.py` combina las fuentes y devuelve el resultado, la confianza y las alternativas.
- `app.mjs`, `ui.mjs`, `examples.mjs` y `sign-guide.mjs` se encargan de la interfaz, la captura, los dibujos, la voz y el texto. El reconocimiento y el entrenamiento se ejecutan en Python.
- `database/export.py` genera con Python el respaldo completo de MySQL.
- `.gitattributes` excluye del cálculo de lenguajes de GitHub los paquetes de JavaScript de terceros que ya se entregan con el proyecto. El código de la interfaz permanece en JavaScript y el servidor, reconocimiento, entrenamiento y evaluación usan Python.
- Los pesos preentrenados y el preprocesamiento LSB adaptado provienen de Freddy Villca Villegas. La licencia MIT está en `assets/lsb/LICENSE.txt`. Se usó la revisión [50ea194 del proyecto original](https://github.com/freddxvill/Proyecto_Traductor_de_la_LSB/tree/50ea19478709fcbb9f9ac4584f4d27ed59329c4f).

## Pruebas

Con MySQL activo y la copia importada, ejecuta desde el proyecto el siguiente comando.

```powershell
& "$env:LOCALAPPDATA\TraductorLSB\venv\Scripts\python.exe" -m unittest discover -s tests -v
```

Las pruebas verifican el funcionamiento con trayectorias simuladas y la compatibilidad de las plantillas. Para informar resultados académicos utiliza fotos independientes y el procedimiento anterior.
