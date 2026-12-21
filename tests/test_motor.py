import unittest
from uuid import uuid4

import numpy as np

import app
from evaluar import evaluate
from lsb.classifier import Classifier, normalize, train
from lsb.motion import recognize
from lsb.reading import choose
from lsb.storage import cargar_referencias, transaccion
from lsb.vision import Frame


PATHS = {
    'LL': ('L', [(0,0), (1,0)]),
    'J': ('I', [(0,0), (0,.9), (.18,1.15), (.48,1.1), (.64,.83)]),
    'Ñ': ('N', [(0,0), (.73,.12), (0,0)]),
    'Z': ('1', [(0,0), (1,0), (0,1), (1,1)]),
    '10': ('A', [(0,0), (.54,0), (0,0)]),
}


class MotorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with transaccion() as cursor:
            cls.photos, _ = cargar_referencias(cursor)
        cls.shapes = {item['label']: np.array(item['samples'][0]) for item in cls.photos}

    def simulate(self, label, path=None, steps=24, mirror=1, delay=70):
        shape, default = PATHS[label]
        path = np.asarray(path if path is not None else default)
        data = self.shapes[shape][1:64].reshape(21, 3)
        frames = []
        for i, pos in enumerate(np.linspace(0, len(path)-1, steps+1)):
            a = min(int(pos), len(path)-2)
            dx, dy = path[a]+(pos-a)*(path[a+1]-path[a])
            hand = (data+[dx,dy,0])*[mirror*.1, .1*4/3, .1]+[.45,.58,0]
            sides = ['Right' if mirror == 1 else 'Left']
            f = normalize([hand], sides, 4/3)
            frames.append(Frame(i*delay, [hand], sides, 4/3, f))
        return frames

    def test_motion(self):
        for label in PATHS:
            with self.subTest(label=label):
                training = recognize(self.simulate(label), [], target=label)
                self.assertEqual(np.shape(training['trace']), (16, 65))
                personal = [dict(label=label, motions=[training['trace']])]
                for count, mirror in [(14,-1), (32,1), (60,-1)]:
                    result = choose([], self.simulate(label, steps=count, mirror=mirror), personal, False)
                    self.assertEqual(result['label'], label)
                    self.assertEqual(result['source'], 'personalMotion')
                self.assertIsNone(recognize(self.simulate(label, [(0,0), (0,0)]), personal))

    def test_incomplete(self):
        for label, path in [('Z', [(0,0), (1,0), (0,1)]), ('J', [(0,0),(0,1)]),
                            ('Ñ', [(0,0), (1,0)]), ('10', [(0,0), (.5,0)])]:
            self.assertIsNone(recognize(self.simulate(label, path), []))
        self.assertIsNone(recognize(self.simulate('LL', delay=400), []))

    def test_templates_and_training(self):
        templates = Classifier(self.photos, reference=True)
        self.assertEqual(len(self.photos), 33)
        for label, shape in self.shapes.items():
            self.assertEqual(templates.predict(shape)['label'], label)
        # Datos artificiales para comprobar el formato del MLP, sin medir exactitud.
        rng = np.random.default_rng(21)
        data = [dict(label=label, samples=rng.normal(i, .03, (20, 131)).tolist())
                for i, label in enumerate('AB')]
        model = train(data)
        continued = train(data[::-1], model)
        self.assertEqual(continued['etiquetas'], ['B','A'])
        self.assertEqual(len(continued['pesos_entrada']), 131*32)
        self.assertTrue(np.isfinite(continued['pesos_salida']).all())

    def test_o_and_zero(self):
        votes = [dict(time=i*150, saved={}, template={'label':'O','score':.8},
                      lsb={'label':'O','score':.7}) for i in range(10)]
        result = choose(votes, [], [], True)
        self.assertEqual(result['label'], '0')
        self.assertAlmostEqual(result['confidence'], .8)
        self.assertEqual(choose(votes, [], [], False)['label'], 'O')

    def test_http(self):
        api = app.app.test_client()
        self.assertEqual(api.get('/database/schema.sql').status_code, 404)
        self.assertEqual(api.get('/api/references', headers={'Origin':'https://example.org'}).status_code, 403)
        self.assertEqual(api.post('/api/profile', json={'id':str(uuid4())}).json, {'profile':None})

    def test_holdout(self):
        rng = np.random.default_rng(10)
        samples = [(p, y, rng.random(63), rng.integers(0, 256, (32,32))) for p in 'abc' for y in range(2)]
        with self.assertRaises(ValueError):
            evaluate(samples[:4], list('AE'))
        report = evaluate(samples, list('AE'))
        self.assertEqual(len(report['por_persona']), 3)
        for model in report['general'].values():
            self.assertEqual(np.sum(model['matriz']), len(samples))
