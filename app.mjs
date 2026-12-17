import { isMotion, motionHints, LSB_LABELS } from './ui.mjs';
import { renderSavedSigns } from './sign-guide.mjs';
import { highlightExample, openExample } from './examples.mjs';

const MAX_MOTIONS = 20, MAX_SAMPLES = 180, MIN_SAMPLES = 20, MAX_LABELS = 39;
const $ = id => document.getElementById(id);
const workspace = $('workspace');
const fullscreenEnter = $('fullscreen-enter');
const fullscreenExit = $('fullscreen-exit');
const video = $('video');
const overlay = $('overlay');
const context = overlay.getContext('2d');
const allowedLabels = new Set(Object.values(LSB_LABELS).flat());
const transcript = $('transcript');
const sampleLabel = $('sample-label');
const feedback = $('training-feedback');
const help = $('help');
const guide = $('guide');
const guideLinks = [...guide.querySelectorAll('.guide-nav a')];
const personalPanel = $('entrenamiento');
let textStatusTimer;
const legacyStorageKey = 'traductor-de-senas-v1';
const profileIdStorageKey = 'traductor-de-senas-profile-id-v1';
// El puerto anterior conserva el identificador local del perfil.
const api = new URL('http://127.0.0.1:8001/api/');
const pixels = document.createElement('canvas');
const buffer = pixels.getContext('2d');

let profile = { classes: [], model: null };
let pretrained = [];
let pretrainingReady = false;
let profileId;
let profileReady = false;
let profileLoadedOnce = false;
let stream;
let cameraState = 'off';
let session = 0;
let animationFrame;
let lastVideoTime;
let lastFrameAt;
let lsbEngine;
let handEngine;
let reading;
let result;
let capture;
let savingExamples = false;
let trainer;
const READING_MS = 5000;

for (const [group, labels] of Object.entries(LSB_LABELS)) {
  const options = $(group === 'lsb-alphabet' ? 'alphabet-options' : 'number-options');
  for (const label of labels) options.append(new Option(isMotion(label) ? `${label} · Movimiento` : label, label));
}

function stillClasses() {
  return profile.classes.filter(item => !isMotion(item.label));
}

function exampleCount(item) {
  return item ? (isMotion(item.label) ? item.motions.length : item.samples.length) : 0;
}
renderSamples();
updateTrainingControls();
updateTextButtons();
const profileLoaded = initializeProfile();
const pretrainingLoaded = loadPretraining();
updateView();

async function request(path, body) {
  const frame = body instanceof Blob;
  const response = await fetch(new URL(path, api), body === undefined ? {} : {
    method: 'POST',
    headers: { 'Content-Type': frame ? 'image/jpeg' : 'application/json' },
    body: frame ? body : JSON.stringify({ id: profileId, ...body }),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || 'Error del servidor Python.');
  return data;
}

function refreshProfile(data) {
  profile = data.profile;
  renderSamples();
  renderLibrary(profile.classes);
  updateTrainingControls();
}

function createProfileId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map(byte => byte.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

async function initializeProfile() {
  let migratedLegacyProfile = false;
  try {
    profileId = localStorage.getItem(profileIdStorageKey);
    if (!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(profileId ?? '')) {
      profileId = createProfileId();
      localStorage.setItem(profileIdStorageKey, profileId);
    }

    const result = await request('profile', {});
    if (result.profile) {
      profile = result.profile;
    } else {
      const legacy = JSON.parse(localStorage.getItem(legacyStorageKey) || 'null');
      if (legacy?.classes?.length) {
        const migrated = await request('profile', { legacy: legacy.classes });
        profile = migrated.profile;
        migratedLegacyProfile = true;
        if (profile.classes.length === legacy.classes.length) localStorage.removeItem(legacyStorageKey);
      }
    }
    profileReady = true;
    feedback.textContent = migratedLegacyProfile
      ? 'Perfil anterior migrado y guardado en MySQL.'
      : profile.classes.length
        ? 'Tus señas ya están disponibles.'
        : 'Activa la cámara para grabar tu primera seña.';
  } catch (error) {
    console.error('No se pudo cargar el perfil desde MySQL.', error);
    feedback.textContent = 'No pudimos cargar tus señas. Comprueba que Python y MySQL estén activos y recarga la página.';
  }
  profileLoadedOnce = true;
  if (profileReady) renderLibrary(profile.classes);
  else $('library-status').textContent = 'No se pudieron cargar tus señas. Comprueba la conexión a MySQL y recarga la página.';
  renderSamples();
  updateTrainingControls();
}

function renderLibrary(classes) {
  $('library-count').textContent = classes.length;
  $('library-count').hidden = !classes.length;
  renderSavedSigns($('library-signs'), $('library-status'), classes, 'h3');
}

async function loadPretraining() {
  try {
    const data = await request('references');
    const labels = data.labels.sort(new Intl.Collator('es', { numeric: true }).compare);
    const list = $('pretrained-signs');
    for (const label of labels) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = label;
      button.setAttribute('aria-label', `Ver ejemplo de ${label}`);
      button.setAttribute('aria-haspopup', 'dialog');
      button.addEventListener('click', () => openExample(label));
      list.append(button);
    }
    $('pretraining-title').textContent = `Señas precargadas (${labels.length})`;
    $('motion-references').textContent = data.motion.length
      ? `Las fotos de ${new Intl.ListFormat('es').format(data.motion)} son referencias. Puedes entrenar el movimiento de LL, J, Ñ, Z y 10 con la cámara.`
      : '';
    $('pretraining-info').hidden = false;
    pretrained = labels;
  } catch (error) {
    console.warn('No se pudo cargar el preentrenamiento desde MySQL.', error);
  }
  pretrainingReady = true;
  updateTrainingControls();
}

function updateReaderStatus() {
  const status = $('reader-sources');
  if (!profileLoadedOnce || !pretrainingReady) {
    status.textContent = 'Cargando señas…';
    return;
  }
  const sources = [];
  if (cameraState !== 'on' || lsbEngine) sources.push('Modelo LSB');
  if (cameraState !== 'on' || handEngine) {
    const count = profile.classes.filter(exampleCount).length;
    sources.push(pretrained.length ? `${pretrained.length} precargadas` : 'Sin precarga');
    if (!profileReady) sources.push('Perfil no disponible');
    else if (count) sources.push(count === 1 ? '1 personal' : `${count} personales`);
  }
  status.textContent = sources.join(' · ') || 'Sin señas disponibles';
}

function updateView() {
  const section = guideLinks.find(link => link.hash === location.hash);
  if (section) {
    showGuide(section);
    return;
  }
  if (guide.open) guide.close();
  if (location.hash === '#entrenamiento') {
    personalPanel.open = true;
    personalPanel.scrollIntoView({ block: 'nearest' });
  } else if (location.hash === '#traductor') {
    window.scrollTo(0, 0);
  }
}

function openHelp() {
  help.showModal();
  help.scrollTop = 0;
}

function showGuide(section) {
  for (const link of guideLinks) {
    $(link.getAttribute('aria-controls')).hidden = link !== section;
    if (link === section) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
  if (!guide.open) guide.showModal();
  guide.scrollTop = 0;
  if (section.hash === '#senas-guardadas') void loadSavedSigns();
}

async function loadSavedSigns() {
  const status = $('saved-status');
  const list = $('saved-signs');
  list.replaceChildren();
  status.textContent = 'Buscando las señas de tu perfil…';
  try {
    await profileLoaded;
    if (!profileId) throw new Error('Perfil no disponible');
    const result = await request('profile', {});
    if (!Object.hasOwn(result, 'profile')) throw new Error('Respuesta de perfil incompleta');
    const saved = result.profile ?? { classes: [] };
    renderSavedSigns(list, status, saved.classes);
  } catch (error) {
    console.error('No se pudieron consultar las señas guardadas.', error);
    status.textContent = 'No pudimos consultar tus señas. Revisa la conexión a MySQL y vuelve a abrir la guía.';
  }
}

function cameraHint() {
  if (cameraState !== 'on') return 'Activa la cámara para empezar.';
  if (!lsbEngine && !handEngine) return 'Vuelve a activar la cámara para cargar el detector.';
  return 'Pulsa «Leer seña» y mantén o repite el gesto durante 5 segundos.';
}

function setCameraState(state) {
  cameraState = state;
  const status = $('camera-status');
  workspace.dataset.camera = state;
  status.dataset.state = state;
  status.textContent = { off: 'Apagada', loading: 'Iniciando…', on: 'En vivo' }[state];
  $('camera-action').textContent = { off: 'Activar cámara', loading: 'Iniciando…', on: 'Detener cámara' }[state];
  $('camera-toggle').disabled = state === 'loading';
  $('camera-placeholder').hidden = state === 'on';
  video.hidden = state !== 'on';
  overlay.hidden = state !== 'on';
  updateTrainingControls();
}

function showCameraError(message) {
  $('camera-error').textContent = message;
  $('camera-error').hidden = !message;
}

function showExpandedCamera(expanded) {
  if (expanded === workspace.classList.contains('is-expanded')) return;
  workspace.classList.toggle('is-expanded', expanded);
  fullscreenEnter.hidden = expanded;
  fullscreenExit.hidden = !expanded;
  // Keep keyboard navigation in the camera when using the window-sized fallback.
  for (const element of document.querySelectorAll('.site-header, main > :not(#workspace)')) {
    element.inert = expanded;
  }
  if (expanded) fullscreenExit.focus({ preventScroll: true });
  else fullscreenEnter.focus({ preventScroll: true });
}

async function setCameraFullscreen(enabled) {
  if (enabled) {
    if (document.fullscreenEnabled && workspace.requestFullscreen) {
      try {
        await workspace.requestFullscreen();
        showExpandedCamera(document.fullscreenElement === workspace);
        return;
      } catch {
        // Some embedded browsers disallow native fullscreen. Fill the tab instead.
      }
    }
    showExpandedCamera(true);
  } else if (document.fullscreenElement === workspace) {
    try {
      await document.exitFullscreen();
    } catch {
      showCameraError('Pulsa Esc para salir de pantalla completa.');
    }
  } else {
    showExpandedCamera(false);
  }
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
  void setCameraFullscreen(false);
  resetPrediction(cameraHint());
  if (profileReady && !trainer && !profile.classes.length) feedback.textContent = 'Activa la cámara para grabar ejemplos.';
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
    await Promise.all([request('ready'), profileLoaded, pretrainingLoaded]);
    if (currentSession !== session) return;
    lsbEngine = handEngine = true;
    if (!profileReady) showCameraError('Sin perfil de MySQL. Puedes leer con el modelo LSB.');
    lastVideoTime = -1;
    lastFrameAt = -Infinity;
    setCameraState('on');
    resetPrediction(cameraHint());
    if (profileReady && handEngine && !trainer && !savingExamples) describeSelection();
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
      ? 'No se pudo conectar con Python. Ejecuta «python iniciar.py» y recarga la página.'
      : cameraErrors[error.name] || 'No se pudo activar la cámara. Revisa la configuración de cámara en Chrome y Windows.');
  }
}

function drawHands({ hands, point }, active) {
  const width = video.videoWidth, height = video.videoHeight;
  if (overlay.width !== width || overlay.height !== height) {
    overlay.width = width;
    overlay.height = height;
  }
  context.clearRect(0, 0, width, height);
  if (!$('show-landmarks').checked) return;
  const line = (points, color) => {
    context.beginPath();
    for (const [x, y] of points) context.lineTo(x*width, y*height);
    context.strokeStyle = color;
    context.lineWidth = 3;
    context.stroke();
  };
  if (active?.trail) {
    if (point) active.trail.push(point);
    else active.trail.length = 0;
    line(active.trail, '#5fffd7');
  }
  for (const hand of hands) {
    for (const path of [[0,1,2,3,4],[0,5,6,7,8],[5,9,10,11,12],[9,13,14,15,16],[13,17,18,19,20],[0,17]]) {
      line(path.map(i => hand[i]), '#ffe396');
    }
    for (const [x,y] of hand) {
      context.beginPath();
      context.arc(x*width, y*height, 4, 0, 2*Math.PI);
      context.fillStyle = '#6643d7';
      context.fill();
    }
  }
}

function newClip() {
  const start = performance.now();
  return { clip: createProfileId().replaceAll('-', ''), start, endsAt: start + READING_MS };
}

async function processFrame(now) {
  const currentSession = session;
  try {
    const active = capture || reading;
    if (active && now >= active.endsAt) {
      if (capture) await finishCapture();
      else await finishReading(currentSession);
      return;
    }
    if (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || video.currentTime === lastVideoTime ||
        now - lastFrameAt < (active ? 48 : 110)) return;
    lastVideoTime = video.currentTime;
    lastFrameAt = now;
    let path = 'frame';
    if (active) {
      const seconds = Math.ceil((active.endsAt - now) / 1000);
      $('capture-counter').textContent = (capture ? `Grabando ${capture.label}` : 'Leyendo seña') + ` · ${seconds} s`;
      const params = new URLSearchParams({ clip: active.clip, mode: capture?.label || 'read',
        t: Math.max(0, Math.round(now - active.start)) });
      path += '?' + params;
    }
    const ratio = Math.min(1, 640 / Math.max(video.videoWidth, video.videoHeight));
    pixels.width = Math.round(video.videoWidth*ratio);
    pixels.height = Math.round(video.videoHeight*ratio);
    buffer.drawImage(video, 0, 0, pixels.width, pixels.height);
    const image = await new Promise(resolve => pixels.toBlob(resolve, 'image/jpeg', 0.88));
    if (session !== currentSession) return;
    if (!image) throw new Error('No se pudo obtener la imagen.');
    const data = await request(path, image);
    if (session !== currentSession || active !== (capture || reading)) return;
    drawHands(data, active);
    if (reading) $('prediction-hint').textContent = !data.hands.length ? 'Muestra la mano frente a la cámara.'
      : data.pose ? 'Mantén la posición o completa el movimiento.' : 'Incluye también tu cara y hombros.';
  } catch (error) {
    if (currentSession !== session) return;
    console.error(error);
    stopCamera();
    showCameraError('Se interrumpió la conexión con Python. Activa la cámara de nuevo.');
  } finally {
    if (currentSession === session && cameraState === 'on') animationFrame = requestAnimationFrame(processFrame);
  }
}

function startReading() {
  if ($('read-image').disabled || reading || capture || trainer) return;
  reading = newClip();
  result = undefined;
  $('capture-counter').textContent = 'Leyendo seña · 5 s';
  $('capture-counter').hidden = false;
  showPrediction('Leyendo tu seña…', 'Mantén la posición o repite el movimiento.');
  updateTrainingControls();
  $('viewfinder').scrollIntoView({ block: 'nearest' });
}

function speakLsbConfirmation(message) {
  if (!$('speak-result').checked || !('speechSynthesis' in window)) return;
  const utterance = new SpeechSynthesisUtterance(message);
  utterance.lang = 'es-BO';
  utterance.rate = 0.95;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}

async function finishReading(currentSession) {
  const active = reading;
  $('capture-counter').textContent = 'Analizando en Python…';
  const data = await request('finish', { clip: active.clip, afterDigit: /\d$/.test(transcript.value) });
  if (session !== currentSession || reading !== active) return;
  result = data.result;
  reading = undefined;
  $('capture-counter').hidden = true;
  updateTrainingControls();
  if (!result?.label) {
    if (result?.alternatives.length) {
      showPrediction('Lectura dudosa', 'Elige la seña que mostraste o repite la lectura.', true);
    } else {
      showPrediction('Inténtalo de nuevo', 'No pude distinguir la seña. Encuadra bien tu mano y pulsa «Leer seña».', true);
    }
    return;
  }
  const { label, source } = result;
  const origin = {
    both: 'Coincide con tus señas y el modelo LSB.',
    personalMotion: 'Coincide con un movimiento que entrenaste.',
    motion: 'Reconocí la postura y el recorrido de tu mano.',
    saved: 'Coincide con una de tus señas guardadas.',
    pretrained: 'Coincide con una seña precargada.',
    lsb: 'Coincide con el modelo LSB.',
  };
  const number = LSB_LABELS['lsb-numbers'].includes(label);
  showPrediction(number ? 'Número reconocido' : 'Letra reconocida', origin[source]);
  speakLsbConfirmation(number ? `El número es ${label}.` : `La letra es ${label}.`);
  if ($('auto-add').checked) appendPrediction();
}

function showConfidence() {
  const confidence = result?.confidence;
  $('confidence').hidden = !Number.isFinite(confidence);
  if (Number.isFinite(confidence)) {
    const percent = Math.round(confidence * 100);
    $('confidence-value').textContent = `${percent} %`;
    $('confidence-meter').value = percent;
  }

  const options = result?.alternatives ?? [];
  const list = $('alternative-list');
  list.replaceChildren();
  $('alternatives').hidden = !result;
  $('alternatives-title').textContent = !options.length ? 'Sin otras coincidencias claras.'
    : !result.label ? 'Posibles señas' : result.addedText ? 'Corregir con otra opción' : 'Otras posibilidades';
  for (const option of options) {
    const button = document.createElement('button');
    button.type = 'button';
    const label = document.createElement('strong');
    label.textContent = option.label;
    const detail = option.confidence === null ? 'Misma seña' : `${Math.round(option.confidence * 100)} %`;
    button.append(label, detail);
    button.setAttribute('aria-label', `Elegir ${option.label}, ${detail}`);
    button.addEventListener('click', () => selectAlternative(option));
    list.append(button);
  }
}

function selectAlternative(option) {
  const previous = result.label;
  const alternatives = result.alternatives.filter(item => item !== option);
  if (previous) alternatives.unshift({ label: previous, confidence: result.confidence });
  const addedText = result.addedText;
  const replace = addedText && transcript.value === addedText;
  result = { ...option, alternatives };
  if (replace) {
    transcript.value = addedText.slice(0, -previous.length) + option.label;
    result.addedText = transcript.value;
    transcript.scrollTop = transcript.scrollHeight;
    showTextStatus(`Se cambió «${previous}» por «${option.label}».`);
    updateTextButtons();
  }
  const hint = replace ? 'Se corrigió la seña en tu texto.'
    : addedText ? 'Editaste el texto. Pulsa «Añadir seña» si quieres agregarla.'
      : 'Elegiste esta opción de la última lectura.';
  showPrediction('Seña seleccionada', hint);
  if (!previous && $('auto-add').checked) appendPrediction();
  const focus = $('append').disabled ? $('read-image') : $('append');
  focus.focus({ preventScroll: true });
}

function showPrediction(title, hint, retry = false) {
  $('translation-panel').classList.toggle('retry', retry);
  $('prediction-title').textContent = title;
  $('prediction-hint').textContent = hint;
  $('prediction').textContent = result?.label ?? '';
  $('append').disabled = !result?.label || Boolean(result.addedText);
  showConfidence();
  highlightExample(result?.label);
}

function resetPrediction(hint) {
  if (reading) $('capture-counter').hidden = true;
  reading = undefined;
  result = undefined;
  showPrediction('Esperando una seña', hint);
  updateTrainingControls();
}

function appendPrediction() {
  if (!result || result.addedText || !allowedLabels.has(result.label)) return;
  transcript.value += result.label;
  result.addedText = transcript.value;
  $('append').disabled = true;
  showConfidence();
  transcript.scrollTop = transcript.scrollHeight;
  showTextStatus(`Se añadió «${result.label}».`);
  updateTextButtons();
}

function showTextStatus(message) {
  clearTimeout(textStatusTimer);
  $('text-status').textContent = message;
  textStatusTimer = setTimeout(() => { $('text-status').textContent = ''; }, 2700);
}

function updateTextButtons() {
  const hasText = Boolean(transcript.value.trim());
  $('copy').disabled = !hasText;
  $('clear').disabled = !transcript.value;
  $('space').disabled = !hasText || /\s$/.test(transcript.value);
}

function describeSelection() {
  const label = sampleLabel.value;
  const count = exampleCount(profile.classes.find(item => item.label === label));
  if (!label) {
    feedback.textContent = 'Elige una letra o un número para grabar.';
  } else if (isMotion(label)) {
    const hint = count >= MAX_MOTIONS ? 'Alcanzaste el límite de grabaciones.'
      : `${motionHints[label]} Hazlo una vez en 5 s con una sola mano.`;
    feedback.textContent = `${label} · ${count} de ${MAX_MOTIONS} movimientos. ${hint}`;
  } else if (count >= MAX_SAMPLES) {
    feedback.textContent = `${label} ya tiene el máximo de ${MAX_SAMPLES} ejemplos.`;
  } else {
    const next = cameraState !== 'on' ? 'Activa la cámara para grabar.'
      : !handEngine ? 'El detector de manos no está disponible. Vuelve a activar la cámara.'
        : count ? 'Pulsa «Añadir ejemplos · 5 s» para sumar otra grabación.' : 'Pulsa «Grabar 5 s» para empezar.';
    feedback.textContent = `${label} · ${count} de ${MAX_SAMPLES} ejemplos. ${next}`;
  }
}

function continueTraining(label) {
  sampleLabel.value = label;
  updateTrainingControls();
  describeSelection();
  const target = cameraState === 'off' ? $('camera-toggle') : $('capture').disabled ? sampleLabel : $('capture');
  target.focus({ preventScroll: true });
  target.scrollIntoView({ block: 'center' });
}

function renderSamples() {
  const list = $('sample-list');
  const scroll = list.scrollTop;
  list.replaceChildren();
  for (const { label, samples, motions } of profile.classes) {
    const item = document.createElement('li');
    item.dataset.label = label;
    const text = document.createElement('span');
    text.textContent = isMotion(label)
      ? `${label} · ${motions.length} ${motions.length === 1 ? 'movimiento' : 'movimientos'}`
      : `${label} · ${samples.length} ejemplos`;
    const more = document.createElement('button');
    more.type = 'button';
    more.className = 'button secondary';
    more.textContent = 'Seguir entrenando';
    more.setAttribute('aria-label', `Seguir entrenando la seña ${label}`);
    more.addEventListener('click', () => continueTraining(label));
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'button outline';
    remove.textContent = 'Quitar';
    remove.setAttribute('aria-label', `Quitar seña ${label}`);
    remove.addEventListener('click', () => removeClass(label));
    item.append(text, more, remove);
    list.append(item);
  }
  list.hidden = !profile.classes.length;
  list.scrollTop = scroll;
}

function updateTrainingControls() {
  const busy = Boolean(capture || savingExamples || trainer || reading);
  const selected = profile.classes.find(item => item.label === sampleLabel.value);
  const moving = isMotion(sampleLabel.value);
  const full = exampleCount(selected) >= (moving ? MAX_MOTIONS : MAX_SAMPLES);
  const still = stillClasses();
  const ready = still.length >= 2 && still.every(item => item.samples.length >= MIN_SAMPLES);
  sampleLabel.disabled = busy || !profileReady;
  $('capture').disabled = busy || full || cameraState !== 'on' || !profileReady || !handEngine;
  $('capture-label').textContent = capture ? 'Grabando…' : savingExamples ? 'Guardando…'
    : full ? 'Límite alcanzado' : moving ? 'Grabar movimiento · 5 s' : selected ? 'Añadir ejemplos · 5 s' : 'Grabar 5 s';
  $('training-actions').hidden = still.length < 2;
  $('train').disabled = busy || !ready || !profileReady;
  for (const row of $('sample-list').children) {
    row.classList.toggle('is-selected', row.dataset.label === sampleLabel.value);
    for (const button of row.querySelectorAll('button')) button.disabled = busy || !profileReady;
  }
  $('train').textContent = trainer ? 'Entrenando…' : profile.model ? 'Seguir entrenando el modelo' : 'Entrenar mis señas';
  $('read-label').textContent = reading ? 'Leyendo…' : 'Leer seña';
  const hasSource = lsbEngine || handEngine;
  $('read-image').disabled = cameraState !== 'on' || busy || !hasSource;
  updateReaderStatus();
}

function startCapture(event) {
  event.preventDefault();
  if ($('capture').disabled) return;
  const label = sampleLabel.value;
  if (!allowedLabels.has(label)) {
    feedback.textContent = 'Elige una letra o un número para grabar.';
    sampleLabel.focus();
    return;
  }
  const existing = profile.classes.find(item => item.label === label);
  if (!existing && profile.classes.length >= MAX_LABELS) {
    feedback.textContent = `Puedes grabar hasta ${MAX_LABELS} señas. Quita una para añadir otra.`;
    return;
  }
  const limit = isMotion(label) ? MAX_MOTIONS : MAX_SAMPLES;
  const remaining = limit - exampleCount(existing);
  if (remaining <= 0) {
    feedback.textContent = `${label} ya tiene el máximo de ${limit} ejemplos.`;
    return;
  }
  capture = { ...newClip(), label, trail: [] };
  feedback.textContent = isMotion(label) ? motionHints[label] : `Grabando ${label}. Mantén la seña visible durante cinco segundos.`;
  const badge = $('capture-counter');
  badge.textContent = `Grabando ${label} · 5 s`;
  badge.hidden = false;
  resetPrediction(isMotion(label) ? motionHints[label] : 'Grabando tus ejemplos…');
  $('viewfinder').scrollIntoView({ block: 'nearest' });
}

async function finishCapture() {
  const { label, clip } = capture;
  capture = undefined;
  savingExamples = true;
  $('capture-counter').hidden = true;
  resetPrediction(cameraHint());
  feedback.textContent = 'Procesando en Python…';
  try {
    const data = await request('finish', { clip });
    refreshProfile(data);
    const total = exampleCount(profile.classes.find(item => item.label === label));
    feedback.textContent = isMotion(label)
      ? `${label} · Movimiento guardado (${total} de ${MAX_MOTIONS}). Ya puedes pulsar «Leer seña».`
      : `${label} · Se añadieron ${data.added} ejemplos. Tienes ${total} de ${MAX_SAMPLES}.`;
  } catch (error) {
    feedback.textContent = `${label} · ${error.message}`;
  } finally {
    savingExamples = false;
    updateTrainingControls();
  }
}

async function removeClass(label) {
  savingExamples = true;
  resetPrediction(cameraHint());
  try {
    refreshProfile(await request('remove', { label }));
    feedback.textContent = `Se quitaron los ejemplos de ${label}.`;
  } catch (error) {
    feedback.textContent = error.message;
  } finally {
    savingExamples = false;
    updateTrainingControls();
  }
}

async function trainModel() {
  if ($('train').disabled) return;
  const progress = $('training-progress');
  progress.removeAttribute('value');
  progress.hidden = false;
  trainer = true;
  feedback.textContent = 'Entrenando la red en Python…';
  updateTrainingControls();
  try {
    const data = await request('train', {});
    refreshProfile(data);
    feedback.textContent = `Entrenamiento guardado. «Leer seña» ya usa tus ${data.count} posturas.`;
  } catch (error) {
    feedback.textContent = error.message;
  } finally {
    trainer = false;
    progress.hidden = true;
    updateTrainingControls();
  }
}

window.addEventListener('hashchange', updateView);
$('library-manage').addEventListener('click', () => {
  personalPanel.open = true;
  personalPanel.querySelector('summary').focus({ preventScroll: true });
  personalPanel.scrollIntoView({ block: 'center' });
});
$('help-open').addEventListener('click', openHelp);
for (const link of guideLinks) {
  link.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    history.replaceState(null, '', link.hash);
    showGuide(link);
  });
}
guide.addEventListener('close', () => {
  if (guideLinks.some(link => link.hash === location.hash)) {
    history.replaceState(null, '', '#traductor');
  }
});
$('camera-toggle').addEventListener('click', () => cameraState === 'on' ? stopCamera() : startCamera());
$('read-image').addEventListener('click', startReading);
fullscreenEnter.addEventListener('click', () => void setCameraFullscreen(true));
fullscreenExit.addEventListener('click', () => void setCameraFullscreen(false));
document.addEventListener('fullscreenchange', () => showExpandedCamera(document.fullscreenElement === workspace));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !fullscreenExit.hidden && !document.fullscreenElement) showExpandedCamera(false);
});
window.addEventListener('pagehide', stopCamera);
sampleLabel.addEventListener('change', () => {
  updateTrainingControls();
  describeSelection();
});
$('sample-form').addEventListener('submit', startCapture);
$('train').addEventListener('click', trainModel);
$('append').addEventListener('click', appendPrediction);
$('space').addEventListener('click', () => {
  transcript.value += ' ';
  updateTextButtons();
});
transcript.addEventListener('input', updateTextButtons);
$('clear').addEventListener('click', () => {
  transcript.value = '';
  showTextStatus('Se limpió el texto.');
  updateTextButtons();
});
$('copy').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(transcript.value);
    $('copy-action').textContent = 'Copiado';
    showTextStatus('El texto se copió.');
    setTimeout(() => { $('copy-action').textContent = 'Copiar'; }, 1600);
  } catch {
    transcript.focus();
    transcript.select();
    showTextStatus('Pulsa Ctrl+C para copiar el texto seleccionado.');
  }
});
