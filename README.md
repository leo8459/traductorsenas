# Traductor de señas

Prototipo que reconoce el abecedario y los números de la Lengua de Señas Boliviana (LSB) desde la cámara y los convierte en texto.

## Ejecutarlo en Chrome

1. Inicia Apache en el panel de XAMPP.
2. Abre [Traductor de señas en localhost](http://localhost/traductorse%C3%B1as/).
3. Pulsa **Activar cámara** y permite el acceso en Chrome. En el selector de **Traducción**, elige **LSB · Abecedario** o **LSB · Números**.
4. Colócate aproximadamente a un brazo de distancia de la cámara con la cara, los hombros y las manos dentro del encuadre. Haz una seña a la vez. Mantén las formas estáticas un momento y completa los movimientos antes de bajar la mano.
5. Cuando aparezca el resultado, pulsa **Añadir seña**. También puedes activar **Añadir automáticamente**. Separa las señas repitiendo una pausa breve con la mano baja. Pulsa **Espacio** para separar las palabras o los números.

El modelo incluye las 27 letras de la A a la Z con Ñ, la seña de LL y los números del 0 al 10. Para escribir números mayores, muestra cada dígito por separado. El modelo original comparte una clase para O y 0, por lo que el selector de modo determina cuál se escribe. Las señas individuales de CH y RR que figuran en la lámina oficial se escriben componiendo sus dos letras. [Lámina de LSB del Ministerio de Salud](https://www.minsalud.gob.bo/component/jdownloads/send/20-normas-discapacidad/702-guia-del-buen-trato-a-las-personas-con-discapacidad-en-los-servicios-de-salud?Itemid=519#page=46)

## Entrenar tus propias señas

1. Con la cámara activa, escribe una letra o palabra en **Entrenar mis señas**.
2. Pulsa **Grabar 5 segundos** y muestra la seña. Variar ligeramente el ángulo y la distancia ayuda a reunir ejemplos distintos. Repite la grabación si obtienes menos de 20 ejemplos.
3. Repite con al menos otra seña. El botón **Entrenar red neuronal** se habilita cuando cada etiqueta tiene 20 ejemplos o más.
4. Entrena, luego prueba el modo **Mis señas** con ejemplos distintos de los grabados. Puedes volver a **Demostración** desde el selector.

La cámara, los ejemplos y el entrenamiento se procesan en el navegador. El modelo propio y las coordenadas se guardan en el almacenamiento local para este sitio. Si borras los datos del sitio o cambias de perfil de Chrome, tendrás que entrenar de nuevo. El modo **Mis señas** admite poses estáticas. **Demostración** conserva los siete gestos del modelo de Google.

## Implementación

- `app.mjs` controla la cámara, la interfaz y los tres tipos de reconocimiento. El modo LSB usa [MediaPipe Holistic](https://developers.google.com/edge/mediapipe/solutions/vision/holistic_landmarker?tab=Web) y `lsb.mjs` convierte los puntos de cada secuencia en una entrada de 30 fotogramas para [ONNX Runtime Web](https://onnxruntime.ai/docs/get-started/with-javascript/web.html).
- Los pesos preentrenados y el preprocesamiento LSB adaptado provienen de Freddy Villca Villegas. La licencia MIT está en `assets/lsb/LICENSE.txt`. Se usó la revisión [50ea194 del proyecto original](https://github.com/freddxvill/Proyecto_Traductor_de_la_LSB/tree/50ea19478709fcbb9f9ac4584f4d27ed59329c4f).
- `network.mjs` normaliza las coordenadas respecto a la muñeca y la escala de la mano. La red personalizada usa una capa oculta de 32 neuronas y una salida softmax. `trainer.mjs` la entrena en un Web Worker con retropropagación.
- Apache sirve las dependencias y los modelos desde localhost. `assets/mediapipe/` contiene MediaPipe Tasks Vision 0.10.32 y los modelos de gestos y de puntos corporales de Google. `assets/onnxruntime/` contiene ONNX Runtime Web 1.22.0 para WebAssembly.
