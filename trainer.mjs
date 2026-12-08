import { train } from './network.mjs';

self.onmessage = ({ data }) => {
  try {
    const model = train(data, progress => self.postMessage({ progress }));
    self.postMessage({ model });
  } catch (error) {
    self.postMessage({ error: error.message });
  }
};
