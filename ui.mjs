// Etiquetas, instrucciones y dibujo de los ejemplos ya procesados por Python.
export const LSB_LABELS = {
  'lsb-alphabet': 'A B C D E F G H I J K L LL M N Ñ O P Q R S T U V W X Y Z'.split(' '),
  'lsb-numbers': Array.from({ length: 11 }, (_, number) => String(number)),
};

export const motionHints = {
  LL: 'Forma una L y deslízala hacia un lado.',
  J: 'Levanta el meñique, baja la mano y termina con una curva.',
  Ñ: 'Forma una N y muévela de un lado al otro y de vuelta.',
  Z: 'Dibuja una Z con el índice, de arriba hacia abajo.',
  10: 'Cierra el puño, levanta el pulgar y muévelo de lado a lado.',
};
export const isMotion = label => Object.hasOwn(motionHints, label);

const HAND_SIZE = 64;
export function previewHands(example) {
  const [dx, dy, logScale] = example.slice(2 * HAND_SIZE);
  const hands = [];
  for (let index = 0; index < 2; index++) {
    const start = index * HAND_SIZE;
    if (!example[start]) continue;
    const scale = index ? Math.exp(logScale) : 1;
    hands.push(Array.from({ length: 21 }, (_, joint) => {
      const offset = start + 1 + joint * 3;
      return {
        x: -((index ? dx : 0) + example[offset] * scale),
        y: (index ? dy : 0) + example[offset + 1] * scale,
      };
    }));
  }
  return hands;
}
