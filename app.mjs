import { handFeatures, MAX_LABELS, MAX_SAMPLES, MIN_SAMPLES, predict, validExample, validModel } from './network.mjs';
import { createLsbEngine, lsbFeatures, signSequence } from './lsb.mjs';

const $ = id => document.getElementById(id);
const video = $('video');
const overlay = $('overlay');
const context = overlay.getContext('2d');
const mode = $('mode');
const customMode = mode.querySelector('[value="custom"]');
const transcript = $('transcript');
const sampleLabel = $('sample-label');
const feedback = $('training-feedback');
const storageKey = 'traductor-de-senas-v1';
const assets = new URL('./assets/mediapipe/', import.meta.url);
const demoLabels = new Map([
  ['Closed_Fist', 'Puño cerrado'],
  ['Open_Palm', 'Palma abierta'],
  ['Pointing_Up', 'Índice arriba'],
  ['Thumb_Down', 'Pulgar abajo'],
  ['Thumb_Up', 'Pulgar arriba'],
  ['Victory', 'Victoria'],
  ['ILoveYou', 'Te quiero'],
]);

const profile = loadProfile();
let visionPromise;
let gesturePromise;
let lsbPromise;
let drawing;
let handConnections;
let stream;
let cameraState = 'off';
let session = 0;
let animationFrame;
let lastVideoTime;
let lastFrameAt;
let predictionVersion = 0;
const lsbFrames = [];
let lastLsbClassification = -Infinity;
let lsbGuess;
let capture;
let trainer;
let candidateLabel;
let candidateSince;
let stablePrediction;
let releasedSince;
let lastAdded;
let lastTextKind;

mode.value = profile.model ? 'custom' : 'lsb-alphabet';
renderSamples();
updateTrainingControls();
updateTextButtons();
updateModeHelp();

function loadProfile() {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey));
    if (Array.isArray(saved?.classes)) {
      const labels = new Set();
      const classes = [];
      for (const item of saved.classes) {
        if (typeof item?.label !== 'string' || !item.label.trim() || item.label.length > 32 ||
            !Array.isArray(item.samples) || labels.has(item.label)) continue;
        labels.add(item.label);
        classes.push({ label: item.label, samples: item.samples.filter(validExample).slice(0, MAX_SAMPLES) });
        if (classes.length === MAX_LABELS) break;
      }
      const model = validModel(saved.model) && saved.model.labels.every(label => labels.has(label)) ? saved.model : null;
      return { classes, model };
    }
  } catch (error) {
    console.warn('No se pudieron leer los datos guardados.', error);
  }
  return { classes: [], model: null };
}

function saveProfile() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(profile));
    return '';
  } catch (error) {
    console.warn('No se pudieron guardar los datos.', error);
    return ' Chrome conservó estos cambios solo para esta sesión.';
  }
}

function loadVision() {
  visionPromise ??= (async () => {
    const vision = await import(new URL('vision_bundle.mjs', assets).href);
    const files = await vision.FilesetResolver.forVisionTasks(new URL('wasm', assets).href);
    return { ...vision, files, assets };
  })().catch(error => {
    visionPromise = undefined;
    throw error;
  });
  return visionPromise;
}

function loadGestureRecognizer() {
  gesturePromise ??= loadVision().then(({ GestureRecognizer, files }) =>
    GestureRecognizer.createFromOptions(files, {
      baseOptions: { modelAssetPath: new URL('gesture_recognizer.task', assets).href, delegate: 'CPU' },
      runningMode: 'VIDEO',
      numHands: 2,
    }),
  ).catch(error => {
    gesturePromise = undefined;
    throw error;
  });
  return gesturePromise;
}

function loadLsbRecognizer() {
  lsbPromise ??= loadVision().then(createLsbEngine).catch(error => {
    lsbPromise = undefined;
    throw error;
  });
  return lsbPromise;
}

function isLsbMode(value = mode.value) {
  return value === 'lsb-alphabet' || value === 'lsb-numbers';
}

function updateModeHelp() {
  $('lsb-help').hidden = !isLsbMode();
  $('demo-help').hidden = mode.value !== 'demo';
}

function cameraHint() {
  if (cameraState !== 'on') return 'Activa la cámara para comenzar.';
  return isLsbMode()
    ? 'Encuadra la cara, los hombros y las manos.'
    : 'Coloca tus manos frente a la cámara.';
}

function setCameraState(state) {
  cameraState = state;
  const status = $('camera-status');
  status.dataset.state = state;
  status.textContent = { off: 'Apagada', loading: 'Iniciando…', on: 'En vivo' }[state];
  $('camera-toggle').textContent = state === 'on' ? 'Detener cámara' : 'Activar cámara';
  $('camera-toggle').disabled = state === 'loading';
  $('camera-placeholder-title').textContent = state === 'loading' ? 'Iniciando cámara…' : 'Cámara apagada';
  $('camera-placeholder').hidden = state === 'on';
  video.hidden = state !== 'on';
  overlay.hidden = state !== 'on';
  updateTrainingControls();
}

function showCameraError(message) {
  $('camera-error').textContent = message;
  $('camera-error').hidden = !message;
}

function stopCamera() {
  session++;
  cancelAnimationFrame(animationFrame);
  stream?.getTracks().forEach(track => track.stop());
  stream = undefined;
  video.pause();
  video.srcObject = null;
  context.clearRect(0, 0, overlay.width, overlay.height);
  if (capture) {
    capture = undefined;
    $('capture-counter').hidden = true;
    feedback.textContent = 'La grabación se interrumpió.';
  }
  setCameraState('off');
  resetPrediction('Activa la cámara para comenzar.');
}

async function startCamera() {
  const currentSession = ++session;
  showCameraError('');
  if (!navigator.mediaDevices?.getUserMedia) {
    showCameraError('Abre el proyecto en Chrome desde localhost para acceder a la cámara.');
    return;
  }
  setCameraState('loading');
  resetPrediction('Iniciando reconocimiento…');
  let phase = 'camera';
  try {
    const newStream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
    });
    if (currentSession !== session) {
      newStream.getTracks().forEach(track => track.stop());
      return;
    }
    stream = newStream;
    for (const track of stream.getVideoTracks()) {
      track.addEventListener('ended', () => {
        if (currentSession !== session) return;
        stopCamera();
        showCameraError('La cámara se desconectó. Puedes activarla de nuevo cuando esté disponible.');
      }, { once: true });
    }
    video.srcObject = stream;
    await video.play();
    if (currentSession !== session) return;
    phase = 'model';
    const vision = await loadVision();
    await (isLsbMode() ? loadLsbRecognizer() : loadGestureRecognizer());
    if (currentSession !== session) return;

    drawing = new vision.DrawingUtils(context);
    handConnections = vision.GestureRecognizer.HAND_CONNECTIONS;
    lastVideoTime = -1;
    lastFrameAt = -Infinity;
    setCameraState('on');
    resetPrediction(cameraHint());
    if (!trainer) feedback.textContent = 'Escribe una etiqueta y graba un ejemplo de esa seña.';
    animationFrame = requestAnimationFrame(processFrame);
  } catch (error) {
    if (currentSession !== session) return;
    stopCamera();
    console.error('No se pudo iniciar el reconocimiento.', error);
    const cameraErrors = {
      NotAllowedError: 'Chrome rechazó el acceso. Permite usar la cámara desde el icono a la izquierda de la barra de direcciones y vuelve a intentarlo.',
      NotFoundError: 'Chrome no encontró una cámara. Conéctala y vuelve a intentarlo.',
      NotReadableError: 'Chrome no pudo usar la cámara. Cierra otras aplicaciones que puedan estar usándola y vuelve a intentarlo.',
    };
    showCameraError(phase === 'model'
      ? 'No se pudo cargar el modelo. Recarga la página y vuelve a activar la cámara.'
      : cameraErrors[error.name] || 'No se pudo activar la cámara. Revisa la configuración de cámara en Chrome y Windows.');
  }
}

function drawHands(landmarks) {
  if (overlay.width !== video.videoWidth || overlay.height !== video.videoHeight) {
    overlay.width = video.videoWidth;
    overlay.height = video.videoHeight;
  }
  context.clearRect(0, 0, overlay.width, overlay.height);
  if (!$('show-landmarks').checked) return;
  for (const hand of landmarks) {
    drawing.drawConnectors(hand, handConnections, { color: '#54ecc4', lineWidth: 3 });
    drawing.drawLandmarks(hand, { color: '#e9fff8', fillColor: '#0f8a70', radius: 3 });
  }
}

function demoPrediction(gestures) {
  let winner = null;
  for (const categories of gestures) {
    const best = categories[0];
    const label = demoLabels.get(best?.categoryName);
    if (label && best.score >= 0.60 && (!winner || best.score > winner.score)) {
      winner = { label, score: best.score };
    }
  }
  return winner;
}

async function processFrame(now) {
  const currentSession = session;
  const activeMode = mode.value;
  try {
    if (capture && now >= capture.endsAt) finishCapture();
    const useLsb = !capture && isLsbMode(activeMode);
    if (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || video.currentTime === lastVideoTime ||
        now - lastFrameAt < (useLsb ? 32 : 60)) return;

    const version = predictionVersion;
    const recognizer = await (useLsb ? loadLsbRecognizer() : loadGestureRecognizer());
    if (currentSession !== session || version !== predictionVersion) return;
    // Capture the timestamp after loading: this is the actual video frame we read.
    now = performance.now();
    lastVideoTime = video.currentTime;
    lastFrameAt = now;

    if (useLsb) {
      await processLsbFrame(recognizer, activeMode, version, now);
      return;
    }

    const result = recognizer.recognizeForVideo(video, now);
    drawHands(result.landmarks);
    const handCount = result.landmarks.length;
    if (capture) {
      collectSample(result, now);
      showPrediction(null, handCount ? 'Grabando ejemplos…' : 'Coloca la mano dentro de la cámara.');
      return;
    }

    let guess = null;
    if (activeMode === 'custom' && profile.model && handCount) {
      const features = handFeatures(result.landmarks, result.handedness, video.videoWidth / video.videoHeight);
      const prediction = predict(profile.model, features);
      if (prediction.score >= 0.8 && prediction.margin >= 0.24) guess = prediction;
    } else if (activeMode === 'demo') {
      guess = demoPrediction(result.gestures);
    }
    stabilize(guess, handCount, now);
  } catch (error) {
    if (currentSession !== session) return;
    console.error('Se interrumpió el reconocimiento.', error);
    stopCamera();
    showCameraError('Se interrumpió el reconocimiento. Vuelve a activar la cámara.');
  } finally {
    if (currentSession === session && cameraState === 'on') animationFrame = requestAnimationFrame(processFrame);
  }
}

async function processLsbFrame(recognizer, activeMode, version, now) {
  const { right, left, pose } = recognizer.track(video, now);
  const hands = [right, left].filter(hand => hand?.length);
  drawHands(hands);
  const previous = lsbFrames.at(-1);
  if (!pose?.length || (previous && now - previous.time > 420)) {
    lsbFrames.length = 0;
    lsbGuess = null;
  }
  if (!pose?.length || (!hands.length && !lsbFrames.length)) {
    stabilize(null, hands.length, now, true);
    return;
  }
  lsbFrames.push({ time: now, hasHands: Boolean(hands.length), features: lsbFeatures(right, left, pose) });
  const input = signSequence(lsbFrames, now);
  if (!hands.length) {
    lsbGuess = null;
    stabilize(null, 0, now, true);
    return;
  }
  if (!input) {
    candidateLabel = undefined;
    showPrediction(null, 'Capturando la seña…');
    return;
  }
  if (now - lastLsbClassification >= 150) {
    lastLsbClassification = now;
    const guess = await recognizer.classify(input, activeMode);
    if (version !== predictionVersion) return;
    lsbGuess = guess;
  }
  stabilize(lsbGuess, hands.length, now, true);
}

function showPrediction(guess, hint) {
  stablePrediction = guess;
  const label = guess?.label ?? '—';
  if ($('prediction').textContent !== label) $('prediction').textContent = label;
  if ($('prediction-hint').textContent !== hint) $('prediction-hint').textContent = hint;
  $('confidence').hidden = !guess;
  $('confidence-bar').hidden = !guess;
  if (guess) {
    const percent = Math.round(guess.score * 100);
    $('confidence').textContent = `${percent} %`;
    $('confidence-bar').value = percent;
  }
  $('append').disabled = !guess;
}

function resetPrediction(hint) {
  predictionVersion++;
  lsbFrames.length = 0;
  lsbGuess = null;
  lastLsbClassification = -Infinity;
  candidateLabel = undefined;
  releasedSince = undefined;
  lastAdded = undefined;
  showPrediction(null, hint);
}

function stabilize(guess, handCount, now, lsb = false) {
  if (!guess) {
    candidateLabel = undefined;
    releasedSince ??= now;
    if (now - releasedSince >= 350) lastAdded = undefined;
    if (lsb && !handCount && stablePrediction) {
      showPrediction(stablePrediction, 'Última seña detectada');
    } else {
      showPrediction(null, handCount ? 'Buscando una seña conocida…' : cameraHint());
    }
    return;
  }
  releasedSince = undefined;
  if (candidateLabel !== guess.label) {
    candidateLabel = guess.label;
    candidateSince = now;
  }
  const duration = now - candidateSince;
  if (duration < (lsb ? 200 : 380)) {
    showPrediction(null, lsb ? 'Completa la seña y haz una pausa.' : 'Mantén la seña un momento.');
    return;
  }
  showPrediction(guess, 'Confianza del modelo');
  if ($('auto-add').checked && duration >= (lsb ? 450 : 850) && lastAdded !== guess.label) appendPrediction();
}

function appendPrediction() {
  if (!stablePrediction) return;
  const { label } = stablePrediction;
  const isLetter = /^\p{L}$/u.test(label) || (mode.value === 'lsb-alphabet' && label === 'LL');
  const kind = isLetter ? 'letter' : /^\d+$/.test(label) ? 'number' : 'word';
  const join = kind !== 'word' && lastTextKind === kind;
  if (transcript.value && !/\s$/.test(transcript.value) && !join) transcript.value += ' ';
  transcript.value += label;
  lastTextKind = kind;
  lastAdded = label;
  $('text-status').textContent = `Se añadió ${label}.`;
  updateTextButtons();
}

function updateTextButtons() {
  const hasText = Boolean(transcript.value.trim());
  $('copy').disabled = !hasText;
  $('clear').disabled = !transcript.value;
  $('space').disabled = !hasText || /\s$/.test(transcript.value);
}

function readLabel() {
  const label = sampleLabel.value.normalize('NFC').trim().replace(/\s+/g, ' ');
  return profile.classes.find(item => item.label.toLocaleLowerCase('es') === label.toLocaleLowerCase('es'))?.label ?? label;
}

function renderSamples() {
  const list = $('sample-list');
  const datalist = $('sample-labels');
  list.replaceChildren();
  datalist.replaceChildren();
  for (const { label, samples } of profile.classes) {
    const item = document.createElement('li');
    const text = document.createElement('span');
    text.textContent = `${label} · ${samples.length} ejemplos`;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button quiet';
    button.textContent = 'Quitar';
    button.setAttribute('aria-label', `Quitar seña ${label}`);
    button.addEventListener('click', () => removeClass(label));
    item.append(text, button);
    list.append(item);
    datalist.append(new Option(label));
  }
  list.hidden = !profile.classes.length;
}

function updateTrainingControls() {
  const working = Boolean(capture || trainer);
  const ready = profile.classes.length >= 2 && profile.classes.every(item => item.samples.length >= MIN_SAMPLES);
  sampleLabel.disabled = working;
  $('capture').disabled = working || cameraState !== 'on';
  $('train').disabled = working || !ready;
  for (const button of $('sample-list').querySelectorAll('button')) button.disabled = working;
  customMode.disabled = !profile.model;
  if (!profile.model && mode.value === 'custom') {
    mode.value = 'lsb-alphabet';
    updateModeHelp();
  }
  $('model-status').dataset.ready = String(Boolean(profile.model));
  $('model-status').textContent = profile.model ? `Modelo listo · ${profile.model.labels.length} señas` : 'Sin modelo propio';
}

function startCapture(event) {
  event.preventDefault();
  if (cameraState !== 'on' || capture || trainer) return;
  const label = readLabel();
  if (!label) {
    feedback.textContent = 'Escribe una palabra o letra para la seña.';
    sampleLabel.focus();
    return;
  }
  const existing = profile.classes.find(item => item.label === label);
  if (!existing && profile.classes.length >= MAX_LABELS) {
    feedback.textContent = `Puedes grabar hasta ${MAX_LABELS} señas. Quita una para añadir otra.`;
    return;
  }
  const remaining = MAX_SAMPLES - (existing?.samples.length ?? 0);
  if (remaining <= 0) {
    feedback.textContent = `${label} ya tiene el máximo de ${MAX_SAMPLES} ejemplos.`;
    return;
  }
  sampleLabel.value = label;
  capture = { label, remaining, endsAt: performance.now() + 5000, lastSampleAt: -Infinity, samples: [] };
  feedback.textContent = `Grabando ${label}. Mantén la seña visible durante cinco segundos.`;
  const badge = $('capture-counter');
  badge.textContent = 'Grabando · 5 s';
  badge.hidden = false;
  resetPrediction('Grabando ejemplos…');
  updateTrainingControls();
  $('viewfinder').scrollIntoView({ block: 'nearest' });
}

function collectSample(result, now) {
  const remainingTime = Math.max(1, Math.ceil((capture.endsAt - now) / 1000));
  $('capture-counter').textContent = `Grabando · ${remainingTime} s`;
  if (!result.landmarks.length || now - capture.lastSampleAt < 95 || capture.samples.length >= capture.remaining) return;
  const features = handFeatures(result.landmarks, result.handedness, video.videoWidth / video.videoHeight);
  if (validExample(features)) {
    capture.samples.push(features.map(value => Math.round(value * 10000) / 10000));
    capture.lastSampleAt = now;
  }
}

function finishCapture() {
  const { label, samples } = capture;
  capture = undefined;
  $('capture-counter').hidden = true;
  if (!samples.length) {
    feedback.textContent = 'No se detectaron manos durante la grabación. Acércate a la cámara y vuelve a intentarlo.';
  } else {
    let item = profile.classes.find(entry => entry.label === label);
    if (!item) {
      item = { label, samples: [] };
      profile.classes.push(item);
    }
    item.samples.push(...samples);
    const next = item.samples.length < MIN_SAMPLES
      ? ` Graba hasta reunir al menos ${MIN_SAMPLES} ejemplos por seña.`
      : profile.classes.length < 2 ? ' Graba una seña diferente para poder entrenar.' : '';
    feedback.textContent = `Se guardaron ${samples.length} ejemplos de ${label}.${next}${saveProfile()}`;
    renderSamples();
  }
  resetPrediction(cameraHint());
  updateTrainingControls();
}

function removeClass(label) {
  profile.classes = profile.classes.filter(item => item.label !== label);
  if (profile.model?.labels.includes(label)) {
    profile.model = null;
  }
  feedback.textContent = `Se quitaron los ejemplos de ${label}.${saveProfile()}`;
  renderSamples();
  updateTrainingControls();
  resetPrediction(cameraHint());
}

function trainModel() {
  if ($('train').disabled) return;
  const progress = $('training-progress');
  const finish = (model, error) => {
    const succeeded = validModel(model);
    trainer?.terminate();
    trainer = undefined;
    progress.hidden = true;
    if (succeeded) {
      profile.model = model;
      feedback.textContent = `Red entrenada con ${model.labels.length} señas. Ya puedes probar «Mis señas».${saveProfile()}`;
    } else {
      console.error('No se pudo entrenar el modelo.', error);
      feedback.textContent = 'No se pudo entrenar. Vuelve a intentarlo.';
    }
    updateTrainingControls();
    if (succeeded) {
      mode.value = 'custom';
      updateModeHelp();
      resetPrediction(cameraHint());
    }
  };

  try {
    trainer = new Worker(new URL('./trainer.mjs', import.meta.url), { type: 'module' });
    progress.value = 0;
    progress.hidden = false;
    feedback.textContent = 'Entrenando con los ejemplos guardados…';
    updateTrainingControls();
    trainer.onmessage = ({ data }) => {
      if (data.progress !== undefined) progress.value = data.progress;
      else finish(data.model, data.error);
    };
    trainer.onerror = event => finish(null, event.message);
    trainer.postMessage(profile.classes);
  } catch (error) {
    finish(null, error);
  }
}

$('camera-toggle').addEventListener('click', () => cameraState === 'on' ? stopCamera() : startCamera());
window.addEventListener('pagehide', stopCamera);
mode.addEventListener('change', () => {
  updateModeHelp();
  resetPrediction(cameraHint());
});
$('sample-form').addEventListener('submit', startCapture);
$('train').addEventListener('click', trainModel);
$('append').addEventListener('click', appendPrediction);
$('space').addEventListener('click', () => {
  transcript.value += ' ';
  lastTextKind = undefined;
  updateTextButtons();
});
transcript.addEventListener('input', () => {
  lastTextKind = undefined;
  updateTextButtons();
});
$('clear').addEventListener('click', () => {
  transcript.value = '';
  lastTextKind = undefined;
  $('text-status').textContent = 'Se limpió el texto.';
  updateTextButtons();
});
$('copy').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(transcript.value);
    $('copy').textContent = 'Copiado';
    $('text-status').textContent = 'El texto se copió.';
    setTimeout(() => { $('copy').textContent = 'Copiar'; }, 1600);
  } catch {
    transcript.focus();
    transcript.select();
    $('text-status').textContent = 'Pulsa Ctrl+C para copiar el texto seleccionado.';
  }
});
