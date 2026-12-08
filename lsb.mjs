const MODEL_FRAMES = 30;
const FRAME_FEATURES = 138;
const WINDOW_MS = 1000;
const CLASS_COUNT = 58;
const LETTERS = 'A B C D E F G H I J K L LL M N Ñ P Q R S T U V W X Y Z'.split(' ');
const POSE_POINTS = [11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22];
const runtime = new URL('./assets/onnxruntime/', import.meta.url);

// Feature order from Freddy Villca Villegas's MIT-licensed LSB implementation.
// Each hand contributes its coordinates relative to the bounding box, followed
// by distances to the nose. The pose angles sit between the two hands.
export function lsbFeatures(right, left, pose) {
  const features = new Float32Array(FRAME_FEATURES);
  const origin = pose?.[0] ?? { x: 0.5, y: 0.2 };
  const shoulderWidth = pose?.length ? Math.abs(pose[11].x - pose[12].x) : 0;
  // Adjust distance-related features when the signer is near or far.
  const scale = shoulderWidth > 0.12 ? Math.min(1.6, Math.max(0.75, 0.39 / shoulderWidth)) : 1;
  for (const [hand, offset] of [[right, 0], [left, 75]]) {
    if (!hand?.length) continue;
    const minX = Math.min(...hand.map(point => point.x));
    const minY = Math.min(...hand.map(point => point.y));
    for (const [index, point] of hand.entries()) {
      features[offset + index * 2] = (point.x - minX) * scale;
      features[offset + index * 2 + 1] = (point.y - minY) * scale;
      features[offset + 42 + index] = Math.hypot(point.x - origin.x, point.y - origin.y) * scale;
    }
  }
  if (pose?.length) {
    for (const [index, landmark] of POSE_POINTS.entries()) {
      const { x, y } = pose[landmark];
      features[63 + index] = Math.atan2(y - origin.y, x - origin.x) / (2 * Math.PI);
    }
  }
  return features;
}

export function signSequence(frames, now) {
  const start = now - WINDOW_MS;
  while (frames.length > 1 && frames[1].time <= start) frames.shift();
  if (frames.length < 8 || frames[0].time > start || frames.filter(frame => frame.hasHands).length * 2 < frames.length) {
    return null;
  }

  // Resample to the ONNX input length independently of webcam frame rate.
  const input = new Float32Array(MODEL_FRAMES * FRAME_FEATURES);
  let index = 0;
  for (let frame = 0; frame < MODEL_FRAMES; frame++) {
    const time = start + frame * WINDOW_MS / (MODEL_FRAMES - 1);
    while (index + 1 < frames.length && Math.abs(frames[index + 1].time - time) < Math.abs(frames[index].time - time)) index++;
    input.set(frames[index].features, frame * FRAME_FEATURES);
  }
  return input;
}

export function lsbPrediction(logits, mode) {
  if (logits.length !== CLASS_COUNT) throw new Error('El modelo LSB no tiene las clases esperadas.');
  let top = 0;
  for (let index = 1; index < logits.length; index++) {
    if (logits[index] > logits[top]) top = index;
  }
  const score = 1 / logits.reduce((total, logit) => total + Math.exp(logit - logits[top]), 0);
  const label = mode === 'lsb-numbers'
    ? (top <= 10 ? String(top) : null)
    : (top === 0 ? 'O' : LETTERS[top - 11]);
  return label && score >= 0.50 ? { label, score } : null;
}

export async function createLsbEngine({ files, HolisticLandmarker, assets }) {
  const ort = await import(new URL('ort.wasm.min.mjs', runtime).href);
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = runtime.href;
  const model = new URL('./assets/lsb/model_transformer_enco_v4.onnx', import.meta.url);
  const session = await ort.InferenceSession.create(model.href, { executionProviders: ['wasm'] });
  let landmarker;
  try {
    landmarker = await HolisticLandmarker.createFromOptions(files, {
      baseOptions: { modelAssetPath: new URL('holistic_landmarker.task', assets).href, delegate: 'CPU' },
      runningMode: 'VIDEO',
    });
  } catch (error) {
    await session.release();
    throw error;
  }
  return {
    track(video, time) {
      const result = landmarker.detectForVideo(video, time);
      const right = result.rightHandLandmarks[0];
      const left = result.leftHandLandmarks[0];
      return { right, left, pose: result.poseLandmarks[0] };
    },
    async classify(input, mode) {
      const tensor = new ort.Tensor('float32', input, [1, MODEL_FRAMES, FRAME_FEATURES]);
      const result = await session.run({ [session.inputNames[0]]: tensor });
      return lsbPrediction(result[session.outputNames[0]].data, mode);
    },
  };
}
