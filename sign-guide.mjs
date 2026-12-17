import { previewHands } from './ui.mjs';

const paths = [
  [0, 1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12],
  [13, 14, 15, 16], [17, 18, 19, 20], [0, 5, 9, 13, 17, 0],
];

function drawExample(canvas, sample) {
  const hands = previewHands(sample);
  const points = hands.flat();
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!points.length) return;
  const xs = points.map(point => point.x);
  const ys = points.map(point => point.y);
  const width = Math.max(...xs) - Math.min(...xs);
  const height = Math.max(...ys) - Math.min(...ys);
  const scale = Math.min((canvas.width - 64) / Math.max(.1, width), (canvas.height - 64) / Math.max(.1, height));
  const x0 = (canvas.width - width * scale) / 2 - Math.min(...xs) * scale;
  const y0 = (canvas.height - height * scale) / 2 - Math.min(...ys) * scale;
  ctx.lineCap = ctx.lineJoin = 'round';
  for (const [index, hand] of hands.entries()) {
    const joints = hand.map(({ x, y }) => [x0 + x * scale, y0 + y * scale]);
    ctx.fillStyle = index ? '#117968' : '#6542d6';
    ctx.strokeStyle = ctx.fillStyle;
    ctx.lineWidth = 7;
    for (const path of paths) {
      ctx.beginPath();
      for (const joint of path) ctx.lineTo(...joints[joint]);
      ctx.stroke();
    }
    ctx.lineWidth = 2.5;
    ctx.strokeStyle = 'white';
    for (const joint of joints) {
      ctx.beginPath();
      ctx.arc(...joint, 8, 0, 2 * Math.PI);
      ctx.fill();
      ctx.stroke();
    }
  }
}

function drawPath(canvas, trace) {
  const ctx = canvas.getContext('2d');
  const xs = trace.map(row => row[0]), ys = trace.map(row => row[1]);
  const width = Math.max(...xs)-Math.min(...xs), height = Math.max(...ys)-Math.min(...ys);
  const scale = Math.min(440 / Math.max(width, 0.1), 240 / Math.max(height, 0.1));
  const x0 = (canvas.width - width*scale)/2 - Math.min(...xs)*scale;
  const y0 = (canvas.height - height*scale)/2 - Math.min(...ys)*scale;
  // Match the mirrored camera preview. Dots grow darker along the path.
  const points = trace.map(([x,y]) => [canvas.width - (x0+x*scale), y0+y*scale]);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.lineWidth = 7;
  ctx.lineJoin = 'round';
  ctx.strokeStyle = '#b9a9ff';
  ctx.beginPath();
  for (const point of points) ctx.lineTo(...point);
  ctx.stroke();
  points.forEach(([x,y], index) => {
    ctx.fillStyle = index ? '#6542d6' : '#117968';
    ctx.beginPath();
    ctx.arc(x, y, index ? 5 + index/3 : 14, 0, Math.PI*2);
    ctx.fill();
  });
}

function signCard({ label, samples, motions }, heading) {
  const moving = Boolean(motions?.length);
  const examples = moving ? motions : samples;
  const card = document.createElement('article');
  const title = document.createElement(heading);
  title.textContent = /^\d+$/.test(label) ? `Número ${label}` : `Letra ${label}`;
  card.append(title);
  const caption = document.createElement('span');
  if (!examples.length) {
    caption.textContent = 'Sin ejemplos disponibles';
    card.append(caption);
    return card;
  }
  const canvas = document.createElement('canvas');
  canvas.width = 540;
  canvas.height = 340;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', moving ? `Recorrido de ${label}` : `Esquema de la seña ${label}`);
  card.append(canvas, caption);
  const slider = document.createElement('input');
  slider.type = 'range';
  slider.min = 1;
  slider.max = examples.length;
  slider.value = moving ? examples.length : Math.ceil(examples.length / 2);
  slider.setAttribute('aria-label', `Ejemplo de ${label}`);
  const display = () => {
    caption.textContent = `${moving ? 'Movimiento' : 'Ejemplo'} ${slider.value} de ${examples.length}`;
    slider.setAttribute('aria-valuetext', caption.textContent);
    const draw = moving ? drawPath : drawExample;
    draw(canvas, examples[slider.valueAsNumber - 1]);
  };
  if (examples.length > 1) {
    slider.addEventListener('input', display);
    card.append(slider);
  }
  display();
  return card;
}

export function renderSavedSigns(list, status, classes, heading = 'h4') {
  list.replaceChildren(...classes.map(item => signCard(item, heading)));
  if (!classes.length) {
    status.textContent = 'Aún no tienes señas guardadas en este perfil. Graba tu primera letra o número debajo de la cámara.';
    return;
  }
  status.textContent = 'Los dibujos muestran la posición aproximada de tus manos y pueden verse en espejo.';
  if (classes.some(item => item.motions?.length)) status.textContent += ' El recorrido empieza en el punto verde.';
  if (classes.some(item => item.samples.length > 1 || item.motions?.length > 1)) status.textContent += ' Mueve la barra para recorrer tus ejemplos.';
}
