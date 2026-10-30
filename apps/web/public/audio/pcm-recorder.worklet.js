/* Continuous mono PCM capture. Runs on the Web Audio render thread. */
class PcmRecorderProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.half = 16;
    this.buffer = Array(this.half).fill(0);
    this.position = this.half;
    this.step = sampleRate / 16000;
    this.inputSamples = 0;
    this.outputSamples = 0;
    this.packet = [];
    this.closed = false;
    // Windowed-sinc anti-alias filter, with a small precomputed phase bank.
    const cutoff = Math.min(1, 16000 / sampleRate) * 0.45;
    this.filters = Array.from({ length: 64 }, (_, phase) => {
      const weights = [];
      for (let tap = -15; tap <= 16; tap++) {
        const distance = tap - phase / 64;
        const sinc =
          distance === 0
            ? 2 * cutoff
            : Math.sin(2 * Math.PI * cutoff * distance) / (Math.PI * distance);
        weights.push(sinc * (0.5 + 0.5 * Math.cos((Math.PI * distance) / 17)));
      }
      const sum = weights.reduce((a, b) => a + b, 0);
      return weights.map((value) => value / sum);
    });
    this.port.onmessage = ({ data }) => {
      if (data.type !== "flush" || this.closed) return;
      this.closed = true;
      this.buffer.push(...Array(this.half + 1).fill(0));
      this.resample(Math.floor((this.inputSamples * 16000) / sampleRate));
      this.sendPacket();
      this.port.postMessage({ type: "flushed" });
    };
  }

  sendPacket() {
    if (!this.packet.length) return;
    const pcm = Int16Array.from(this.packet).buffer;
    this.packet = [];
    this.port.postMessage({ type: "pcm", pcm }, [pcm]);
  }

  resample(limit = Infinity) {
    while (
      this.position + this.half < this.buffer.length &&
      this.outputSamples < limit
    ) {
      const center = Math.floor(this.position);
      const phase = Math.min(63, Math.floor((this.position - center) * 64));
      const weights = this.filters[phase];
      let value = 0;
      for (let tap = 0; tap < 32; tap++)
        value += this.buffer[center - 15 + tap] * weights[tap];
      value = Math.max(-1, Math.min(1, value));
      this.packet.push(Math.round(value * (value < 0 ? 32768 : 32767)));
      this.outputSamples++;
      if (this.packet.length === 1600) this.sendPacket();
      this.position += this.step;
    }
    const remove = Math.max(0, Math.floor(this.position) - this.half);
    this.buffer.splice(0, remove);
    this.position -= remove;
  }

  process(inputs) {
    if (this.closed) return false;
    const channels = inputs[0];
    if (!channels?.length) return true;
    const length = channels[0].length;
    for (let i = 0; i < length; i++) {
      let mixed = 0;
      for (const channel of channels) mixed += channel[i];
      this.buffer.push(mixed / channels.length);
    }
    this.inputSamples += length;
    this.resample();
    return true;
  }
}

registerProcessor("pcm-recorder", PcmRecorderProcessor);
