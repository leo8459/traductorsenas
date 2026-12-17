"""Detección en CPU. El fotograma se descarta después de obtener los puntos."""
from dataclasses import dataclass
from threading import Lock

import cv2
import mediapipe as mp
import numpy as np
import onnxruntime as ort

from . import LETTERS, NUMBERS, ROOT
from .classifier import normalize, softmax

OUTPUTS = ['O', *NUMBERS[1:], *(letter for letter in LETTERS if letter != 'O')]


@dataclass
class Frame:
    time: int
    hands: list
    sides: list
    aspect: float
    features: np.ndarray | None
    holistic: np.ndarray | None = None


def coords(landmarks):
    return np.array([(p.x, p.y, p.z) for p in landmarks])


def body_features(result):
    # Orden de las 138 entradas del modelo de Freddy Villca Villegas (MIT).
    if not result.pose_landmarks or not (result.right_hand_landmarks or result.left_hand_landmarks):
        return None
    pose = coords(result.pose_landmarks)
    width = abs(pose[11, 0] - pose[12, 0])
    scale = np.clip(0.39 / width, 0.75, 1.6) if width > 0.12 else 1
    x = np.zeros(138, dtype=np.float32)
    for offset, hand in [(0, result.right_hand_landmarks), (75, result.left_hand_landmarks)]:
        if hand:
            xy = coords(hand)[:, :2]
            x[offset:offset+42] = ((xy - xy.min(0))*scale).ravel()
            x[offset+42:offset+63] = np.linalg.norm(xy - pose[0, :2], axis=1)*scale
    delta = pose[11:23] - pose[0]
    x[63:75] = np.arctan2(delta[:, 1], delta[:, 0]) / (2*np.pi)
    return x


class Vision:
    def __init__(self):
        vision = mp.tasks.vision
        def options(name):
            data = (ROOT / 'assets' / 'mediapipe' / name).read_bytes()
            return mp.tasks.BaseOptions(model_asset_buffer=data)
        self.hands = vision.GestureRecognizer.create_from_options(
            vision.GestureRecognizerOptions(base_options=options('gesture_recognizer.task'), num_hands=2))
        self.body = vision.HolisticLandmarker.create_from_options(
            vision.HolisticLandmarkerOptions(base_options=options('holistic_landmarker.task')))
        config = ort.SessionOptions()
        config.intra_op_num_threads = 2
        self.onnx = ort.InferenceSession(
            (ROOT / 'assets/lsb/model_transformer_enco_v4.onnx').read_bytes(),
            config, providers=['CPUExecutionProvider'])
        self.lock = Lock()

    def detect(self, data, time, read=False):
        pixels = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if pixels is None or max(pixels.shape) > 1280:
            raise ValueError('Fotograma no válido.')
        aspect = pixels.shape[1] / pixels.shape[0]
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(pixels, cv2.COLOR_BGR2RGB))
        with self.lock:
            result = self.hands.recognize(image)
            body = body_features(self.body.detect(image)) if read else None
        hands = [coords(hand) for hand in result.hand_landmarks]
        sides = [side[0].category_name for side in result.handedness]
        return Frame(time, hands, sides, aspect, normalize(hands, sides, aspect) if hands else None, body)

    def predict(self, sequence):
        if len(sequence) < 5 or sequence[-1].time - sequence[0].time < 400:
            return {}
        times = np.array([frame.time for frame in sequence])
        grid = np.linspace(max(times[0], times[-1]-1000), times[-1], 30)
        indices = abs(times[:, None] - grid).argmin(axis=0)
        tensor = np.stack([sequence[i].holistic for i in indices])[None]
        logits = self.onnx.run(None, {self.onnx.get_inputs()[0].name: tensor})[0].ravel()
        scores = softmax(logits)
        order = scores.argsort()[::-1]
        first, second = order[:2]
        if first >= len(OUTPUTS) or scores[first] < 0.15:
            return {}
        clear = scores[first]-scores[second] >= 0.04
        result = dict(label=OUTPUTS[first], score=float(scores[first])) if clear else {}
        result['alternatives'] = [dict(label=OUTPUTS[i], score=float(scores[i]))
                                  for i in order[int(clear):] if i < len(OUTPUTS) and scores[i] >= 0.01][:3]
        return result
