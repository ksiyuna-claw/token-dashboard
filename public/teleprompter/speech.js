const MODEL = new URL('./assets/vosk-small-cn-0.22-5f98a09f.tar.gz', import.meta.url).href;

// One run owns one microphone, recognizer and worker, including during permission prompts.
export class SpeechSession {
  constructor({ onText, onStatus, onReady, onError }) {
    Object.assign(this, { onText, onStatus, onReady, onError });
    this.closed = false;
  }

  async start() {
    try {
      if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
        throw new Error('请用看板的 HTTPS 地址或本机 127.0.0.1 打开，才能使用麦克风。');
      }
      const Context = window.AudioContext || window.webkitAudioContext;
      if (!Context || !window.AudioWorkletNode) throw new Error('当前浏览器缺少实时音频支持，请用系统浏览器打开看板。');
      this.context = new Context();
      this.onStatus('正在加载本机普通话模型，首次约 50 MB…');
      // Resume in the original click so Safari can unlock the audio context.
      await Promise.all([this.context.resume(), this.context.audioWorklet.addModule('./pcm-worklet.js?v=1'), import('./assets/vosk-0.0.8.js')]);
      if (this.closed) return;
      this.model = new window.Vosk.Model(MODEL, -2);
      await new Promise((resolve, reject) => {
        this.cancelLoad = () => reject(new Error('已取消'));
        const fail = () => reject(new Error('普通话模型加载失败。请检查网络及浏览器存储空间，或切到匀速滚动。'));
        this.loadTimer = setTimeout(fail, 150000);
        this.model.on('load', event => event.result ? resolve() : fail());
        this.model.on('error', fail);
      });
      clearTimeout(this.loadTimer);
      this.cancelLoad = null;
      if (this.closed) return;
      this.onStatus('请允许使用麦克风。');
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
        video: false,
      });
      if (this.closed) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      this.stream = stream;
      stream.getAudioTracks()[0].onended = () => this.fail('麦克风已断开。接好设备后可以继续。');
      this.reset();
      this.input = this.context.createMediaStreamSource(stream);
      this.node = new AudioWorkletNode(this.context, 'prompter-input', { channelCount: 1, channelCountMode: 'explicit' });
      this.node.port.onmessage = event => {
        if (!this.closed) this.recognizer.acceptWaveformFloat(event.data, this.context.sampleRate);
      };
      this.node.onprocessorerror = () => this.fail('麦克风音频中断。可以重新开始跟随。');
      this.input.connect(this.node).connect(this.context.destination);
      this.onReady();
    } catch (error) {
      const reasons = {
        NotAllowedError: '麦克风权限未开启。请在浏览器的网站设置里允许麦克风，再点继续。',
        NotFoundError: '没有找到麦克风。接好麦克风后再点继续。',
        NotReadableError: '暂时读不到麦克风。请检查设备连接及系统麦克风权限。',
      };
      this.fail(reasons[error?.name] || error?.message || '语音识别启动失败，请重试。');
    }
  }

  reset() {
    if (this.closed || !this.model?.ready || !this.stream) return;
    const previous = this.recognizer;
    this.recognizer = null;
    previous?.remove();
    const recognizer = new this.model.KaldiRecognizer(this.context.sampleRate);
    this.recognizer = recognizer;
    const hear = (value, final) => {
      if (!this.closed && this.recognizer === recognizer && value) this.onText(value, final);
    };
    recognizer.on('partialresult', message => hear(message.result.partial, false));
    recognizer.on('result', message => hear(message.result.text, true));
    recognizer.on('error', () => {
      if (this.recognizer === recognizer) this.fail('本机识别中断。可以点继续重试。');
    });
  }

  fail(message) {
    if (this.closed) return;
    this.close();
    this.onError(message);
  }

  close() {
    if (this.closed) return;
    this.closed = true;
    clearTimeout(this.loadTimer);
    this.cancelLoad?.();
    this.stream?.getTracks().forEach(track => { track.onended = null; track.stop(); });
    this.input?.disconnect();
    if (this.node) {
      this.node.port.onmessage = null;
      this.node.disconnect();
    }
    this.recognizer?.remove();
    // vosk-browser 0.0.8's graceful shutdown assumes a fully constructed model.
    // During download or initialization, cancel its dedicated Worker directly.
    if (this.model?.ready) this.model.terminate();
    else this.model?.worker.terminate();
    if (this.context && this.context.state !== 'closed') this.context.close().catch(() => {});
  }
}
