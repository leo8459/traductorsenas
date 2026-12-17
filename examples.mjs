import { LSB_LABELS } from './ui.mjs';

const hints = {
  A: 'Cierra el puño y deja el pulgar recto al lado del índice.',
  B: 'Levanta los cuatro dedos juntos y dobla el pulgar sobre la palma.',
  C: 'Curva los dedos y el pulgar como una C, sin juntar las puntas.',
  D: 'Levanta el índice y une la punta del pulgar con la del dedo medio.',
  E: 'Dobla los cuatro dedos hacia la palma y deja el pulgar bajo las yemas.',
  F: 'Une el índice con el pulgar y extiende los otros tres dedos.',
  G: 'Apunta hacia un lado con el índice y coloca el pulgar detrás de él.',
  H: 'Extiende juntos el índice y el dedo medio hacia un lado.',
  I: 'Cierra el puño y levanta solo el meñique.',
  J: 'Empieza con el meñique levantado. Baja la mano y haz la curva que indica la flecha.',
  K: 'Separa el índice y el dedo medio y coloca el pulgar entre ellos.',
  L: 'Apunta hacia arriba con el índice y hacia un lado con el pulgar.',
  LL: 'Forma una L y desliza la mano hacia un lado siguiendo la flecha.',
  M: 'Cierra el índice, el medio y el anular sobre el pulgar.',
  N: 'Cierra el índice y el dedo medio sobre el pulgar.',
  Ñ: 'Forma una N y mueve la mano de lado a lado siguiendo la curva.',
  O: 'Redondea la mano y junta las puntas de los dedos con el pulgar.',
  P: 'Apunta hacia un lado con el índice y hacia abajo con el dedo medio.',
  Q: 'Orienta el índice y el pulgar hacia abajo. Dobla los otros dedos.',
  R: 'Levanta el índice y el dedo medio y cruza uno sobre el otro.',
  S: 'Cierra el puño y apoya el pulgar por delante de los dedos doblados.',
  T: 'Dobla el índice sobre el pulgar y mantén los otros dedos cerrados.',
  U: 'Levanta el índice y el dedo medio juntos, con la palma hacia delante.',
  V: 'Levanta el índice y el dedo medio y sepáralos para formar una V.',
  W: 'Levanta y separa el índice, el medio y el anular. Sujeta el meñique con el pulgar.',
  X: 'Cierra la mano y dobla el índice como un gancho.',
  Y: 'Extiende el pulgar y el meñique. Cierra los tres dedos del centro.',
  Z: 'Dibuja una Z en el aire con la punta del índice siguiendo las flechas.',
  0: 'Junta las puntas de los dedos con el pulgar. El modelo usa la seña de la letra O para el cero.',
  1: 'Levanta solo el índice, con el dorso de la mano hacia delante.',
  2: 'Levanta y separa el índice y el dedo medio, con el dorso hacia delante.',
  3: 'Extiende el pulgar, el índice y el dedo medio. Dobla el anular y el meñique.',
  4: 'Levanta y separa los cuatro dedos y dobla el pulgar hacia la palma.',
  5: 'Abre la mano y separa los cinco dedos.',
  6: 'Junta el pulgar con el meñique y extiende los otros tres dedos.',
  7: 'Junta el pulgar con el anular y extiende los otros tres dedos.',
  8: 'Junta el pulgar con el dedo medio y extiende los otros tres dedos.',
  9: 'Junta el pulgar con el índice y extiende los otros tres dedos.',
  10: 'Cierra el puño, levanta el pulgar y muévelo de lado a lado como indica la flecha.',
};

// The chart includes CH and RR, which the recognizer spells one letter at a time.
const chart = 'A B C CH D E F G H I J K L LL M N Ñ O P Q R RR S T U V W X Y Z'.split(' ');
const rows = [1903, 1579, 1256, 937, 613, 289];

function photoBounds(label) {
  if (Number(label) > 0) return [205 + 155.25 * (Number(label) - 1), 109, 154, 168];
  if (label === 'J') return [193, 1218, 298, 361]; // Include the curved movement arrow.
  if (label === 'Y') return [1135, 289, 310, 324];
  const index = chart.indexOf(label === '0' ? 'O' : label);
  const width = ['G', 'H', 'LL', 'P'].includes(label) ? 309 : 298;
  return [194 + 319 * (index % 5), rows[Math.floor(index / 5)], width, 334];
}

function photo(label) {
  const [x, y, width, height] = photoBounds(label);
  const frame = document.createElement('span');
  frame.className = 'sign-photo';
  frame.setAttribute('aria-hidden', 'true');
  // The original JPEG is stored upside down. CSS restores the PDF orientation.
  frame.style.backgroundSize = `${1956 / width * 100}% ${2529 / height * 100}%`;
  frame.style.backgroundPosition = `${x / (1956 - width) * 100}% ${y / (2529 - height) * 100}%`;
  return frame;
}

const list = document.getElementById('example-list');
const dialog = document.getElementById('example-dialog');
const picker = document.getElementById('example-picker');
const numbers = LSB_LABELS['lsb-numbers'];
const labels = [...LSB_LABELS['lsb-alphabet'], ...numbers];
const featured = ['A', 'B', 'C', '1', '2'];
const thumbnails = [...featured, ...labels.filter(label => !featured.includes(label))];
const pageSize = featured.length;
let page;

function showPage(next) {
  const count = Math.ceil(labels.length / pageSize);
  page = (next + count) % count;
  const start = page * pageSize;
  for (const [index, button] of Array.from(list.children).entries()) {
    button.hidden = index < start || index >= start + pageSize;
  }
}

export function openExample(label) {
  const kind = numbers.includes(label) ? 'Número' : 'Letra';
  document.getElementById('example-title').textContent = `${kind} ${label}`;
  document.getElementById('example-photo').replaceChildren(photo(label));
  document.getElementById('example-hint').textContent = hints[label];
  for (const button of picker.children) {
    button.setAttribute('aria-pressed', String(button.textContent === label));
  }
  if (!dialog.open) dialog.showModal();
}

for (const label of thumbnails) {
  const thumbnail = document.createElement('button');
  thumbnail.type = 'button';
  thumbnail.setAttribute('aria-label', `Ampliar ejemplo de ${label}`);
  thumbnail.setAttribute('aria-haspopup', 'dialog');
  thumbnail.append(photo(label), label);
  thumbnail.addEventListener('click', () => openExample(label));
  list.append(thumbnail);
}

for (const label of labels) {
  const choice = document.createElement('button');
  choice.type = 'button';
  choice.textContent = label;
  choice.addEventListener('click', () => openExample(label));
  picker.append(choice);
}

showPage(0);
document.getElementById('examples-all').addEventListener('click', () => openExample(thumbnails[page * pageSize]));

export function highlightExample(label) {
  const index = thumbnails.indexOf(label);
  list.querySelector('[aria-current]')?.removeAttribute('aria-current');
  if (index < 0) return;
  list.children[index].setAttribute('aria-current', 'true');
  showPage(Math.floor(index / pageSize));
}

document.getElementById('examples-prev').addEventListener('click', () => showPage(page - 1));
document.getElementById('examples-next').addEventListener('click', () => showPage(page + 1));
