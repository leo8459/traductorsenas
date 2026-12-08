const HAND_SIZE = 1 + 21 * 3;
const INPUT_SIZE = 2 * HAND_SIZE + 3;
const HIDDEN_SIZE = 32;
const EPOCHS = 60;

export const MIN_SAMPLES = 20;
export const MAX_SAMPLES = 180;
export const MAX_LABELS = 12;

export function handFeatures(landmarks, handedness, aspect) {
  const hands = landmarks.slice(0, 2).map((points, index) => {
    const wrist = points[0];
    const palm = points[9];
    const side = handedness[index]?.[0]?.categoryName ?? '';
    const scale = Math.max(0.01, Math.hypot(
      palm.x - wrist.x, (palm.y - wrist.y) / aspect, palm.z - wrist.z,
    ));
    return { points, wrist, side, scale };
  });
  if (!hands.length) return null;

  // Keep the same order in every frame, even if the detector swaps its results.
  hands.sort((a, b) => a.side.localeCompare(b.side) || a.wrist.x - b.wrist.x);
  const features = new Array(INPUT_SIZE).fill(0);
  for (const [index, hand] of hands.entries()) {
    const start = index * HAND_SIZE;
    const mirror = hands.length === 1 && hand.side === 'Left' ? -1 : 1;
    features[start] = 1;
    for (const [pointIndex, point] of hand.points.entries()) {
      const offset = start + 1 + pointIndex * 3;
      features[offset] = (point.x - hand.wrist.x) * mirror / hand.scale;
      features[offset + 1] = (point.y - hand.wrist.y) / (aspect * hand.scale);
      features[offset + 2] = (point.z - hand.wrist.z) / hand.scale;
    }
  }
  if (hands.length === 2) {
    const [first, second] = hands;
    const scale = (first.scale + second.scale) / 2;
    features[2 * HAND_SIZE] = (second.wrist.x - first.wrist.x) / scale;
    features[2 * HAND_SIZE + 1] = (second.wrist.y - first.wrist.y) / (aspect * scale);
    features[2 * HAND_SIZE + 2] = Math.log(second.scale / first.scale);
  }
  return features.map(value => Math.max(-5, Math.min(5, value)));
}

export function validExample(example) {
  return Array.isArray(example) && example.length === INPUT_SIZE && example.every(Number.isFinite);
}

export function validModel(model) {
  if (!Array.isArray(model?.labels) || model.labels.length < 2 || model.labels.length > MAX_LABELS) return false;
  if (!model.labels.every(label => typeof label === 'string' && label.length > 0 && label.length <= 32)) return false;
  if (new Set(model.labels).size !== model.labels.length) return false;
  return [
    [model.inputWeights, HIDDEN_SIZE * INPUT_SIZE],
    [model.hiddenBiases, HIDDEN_SIZE],
    [model.outputWeights, model.labels.length * HIDDEN_SIZE],
    [model.outputBiases, model.labels.length],
  ].every(([weights, length]) => Array.isArray(weights) && weights.length === length && weights.every(Number.isFinite));
}

function randomWeights(rows, columns) {
  const limit = Math.sqrt(6 / (rows + columns));
  return Array.from({ length: rows * columns }, () => (2 * Math.random() - 1) * limit);
}

function forward(model, input, hidden, probabilities) {
  for (let row = 0; row < HIDDEN_SIZE; row++) {
    let sum = model.hiddenBiases[row];
    const offset = row * INPUT_SIZE;
    for (let col = 0; col < INPUT_SIZE; col++) sum += model.inputWeights[offset + col] * input[col];
    hidden[row] = Math.tanh(sum);
  }
  for (let row = 0; row < probabilities.length; row++) {
    let sum = model.outputBiases[row];
    const offset = row * HIDDEN_SIZE;
    for (let col = 0; col < HIDDEN_SIZE; col++) sum += model.outputWeights[offset + col] * hidden[col];
    probabilities[row] = sum;
  }
  const maxLogit = Math.max(...probabilities);
  let total = 0;
  for (let index = 0; index < probabilities.length; index++) {
    probabilities[index] = Math.exp(probabilities[index] - maxLogit);
    total += probabilities[index];
  }
  for (let index = 0; index < probabilities.length; index++) probabilities[index] /= total;
}

export function predict(model, features) {
  const hidden = new Float64Array(HIDDEN_SIZE);
  const scores = new Float64Array(model.labels.length);
  forward(model, features, hidden, scores);
  let winner = 0;
  let second = 0;
  for (let index = 1; index < scores.length; index++) {
    if (scores[index] > scores[winner]) {
      second = scores[winner];
      winner = index;
    } else {
      second = Math.max(second, scores[index]);
    }
  }
  return { label: model.labels[winner], score: scores[winner], margin: scores[winner] - second };
}

export function train(classes, onProgress) {
  const labels = classes.map(item => item.label);
  const model = {
    labels,
    inputWeights: randomWeights(HIDDEN_SIZE, INPUT_SIZE),
    hiddenBiases: new Array(HIDDEN_SIZE).fill(0),
    outputWeights: randomWeights(labels.length, HIDDEN_SIZE),
    outputBiases: new Array(labels.length).fill(0),
  };
  const hidden = new Float64Array(HIDDEN_SIZE);
  const probabilities = new Float64Array(labels.length);
  const hiddenError = new Float64Array(HIDDEN_SIZE);
  const perClass = Math.min(70, Math.max(...classes.map(item => item.samples.length)));
  const order = Array.from({ length: perClass * classes.length }, (_, index) => index % classes.length);

  for (let epoch = 0; epoch < EPOCHS; epoch++) {
    // Each label contributes equally, regardless of how many clips were recorded.
    for (let index = order.length - 1; index > 0; index--) {
      const other = Math.floor(Math.random() * (index + 1));
      [order[index], order[other]] = [order[other], order[index]];
    }
    const rate = 0.035 / (1 + epoch / 35);
    for (const labelIndex of order) {
      const { samples } = classes[labelIndex];
      const input = samples[Math.floor(Math.random() * samples.length)];
      forward(model, input, hidden, probabilities);
      hiddenError.fill(0);

      // Softmax cross-entropy gradient, backpropagated through the tanh layer.
      for (let row = 0; row < labels.length; row++) {
        const error = probabilities[row] - Number(row === labelIndex);
        const offset = row * HIDDEN_SIZE;
        for (let col = 0; col < HIDDEN_SIZE; col++) {
          hiddenError[col] += error * model.outputWeights[offset + col];
          model.outputWeights[offset + col] -= rate * error * hidden[col];
        }
        model.outputBiases[row] -= rate * error;
      }
      for (let row = 0; row < HIDDEN_SIZE; row++) {
        const error = hiddenError[row] * (1 - hidden[row] ** 2);
        const offset = row * INPUT_SIZE;
        for (let col = 0; col < INPUT_SIZE; col++) model.inputWeights[offset + col] -= rate * error * input[col];
        model.hiddenBiases[row] -= rate * error;
      }
    }
    onProgress(Math.round((epoch + 1) / EPOCHS * 100));
  }
  return model;
}
