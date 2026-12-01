// Forward short blocks of live mono PCM. All output samples stay at zero.
class PrompterInput extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block = new Float32Array(2048);
    this.used = 0;
  }
  process(inputs) {
    const mono = inputs[0][0];
    if (mono) {
      let offset = 0;
      while (offset < mono.length) {
        const count = Math.min(mono.length - offset, this.block.length - this.used);
        this.block.set(mono.subarray(offset, offset + count), this.used);
        this.used += count;
        offset += count;
        if (this.used === this.block.length) {
          this.port.postMessage(this.block, [this.block.buffer]);
          this.block = new Float32Array(2048);
          this.used = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor('prompter-input', PrompterInput);
