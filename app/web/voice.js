// Spoken commands, recognised on this device by Vosk. No audio leaves it.
// A command is "Befehl <word>" ("Command <word>"), so answers said aloud do nothing.

const LANGUAGES = {
  de: {
    prefix: 'befehl', model: 'vendor/model-de.tar.gz',
    words: {
      reveal: ['aufdecken'], again: ['nochmal', 'noch mal'], hard: ['schwer'], good: ['gut'], easy: ['leicht'],
      repeat: ['wiederholen', 'wiederhole'], example: ['beispiel'], undo: ['zurück'], skip: ['überspringen'], flag: ['markieren'],
      explain: ['erklär mir mehr', 'erklär mir das', 'erklär mehr', 'erklär'],
      pause: ['pause'], resume: ['weiter'], stop: ['stopp', 'stop'], dark: ['dunkel'], light: ['hell'],
      help: ['hilfe', 'befehle', 'welche befehle'], random: ['zufällig', 'zufall'],
    },
  },
  en: {
    prefix: 'command', model: 'vendor/model-en.tar.gz',
    words: {
      reveal: ['show', 'reveal'], again: ['again'], hard: ['hard'], good: ['good'], easy: ['easy'],
      repeat: ['repeat'], example: ['example'], undo: ['undo'], skip: ['skip'], flag: ['flag'],
      explain: ['explain more', 'explain'], pause: ['pause'], resume: ['continue', 'resume'],
      stop: ['stop'], dark: ['dark'], light: ['light'],
      help: ['help', 'commands'], random: ['random'],
    },
  },
};

// Harmless enough to accept without the prefix, when nothing else was heard.
const ALONE = new Set(['aufdecken', 'wiederholen']);
export const ARMED_MS = 3000;   // how long "Befehl" on its own waits for the command

// Everything the recogniser may answer with: phrases, and their parts, since a pause
// or a swallowed syllable splits them.
export function grammar(language) {
  const { prefix, words } = LANGUAGES[language];
  const all = Object.values(words).flat();
  return [prefix, ...all.map((w) => `${prefix} ${w}`), ...all, '[unk]'];
}

// What an utterance means: { command }, { armed: true } for the prefix alone, or {}.
// The command may sit anywhere after the prefix, however long the rest of the utterance is.
// "[unk]" stands for anything that is not one of our words.
export function match(text, language, armed = false) {
  const { prefix, words } = LANGUAGES[language];
  const tokens = text.split(' ').filter((token) => token && token !== '[unk]');
  const at = tokens.indexOf(prefix);
  const alone = tokens.join(' ') === text && ALONE.has(text);
  if (at < 0 && !armed && !alone) return {};
  // The first command said after the (first) prefix wins.
  const after = tokens.slice(at + 1).filter((token) => token !== prefix);
  for (let start = 0; start < after.length; start += 1) {
    const rest = after.slice(start).join(' ') + ' ';
    for (const [command, list] of Object.entries(words)) {
      if (list.some((w) => rest.startsWith(w + ' '))) return { command };
    }
  }
  // Still waiting if the utterance ended on the prefix.
  return tokens.at(-1) === prefix ? { armed: true } : {};
}

let audio = null;
function context() {
  audio ||= new AudioContext();
  if (audio.state === 'suspended') audio.resume();
  return audio;
}

const TONES = { listen: [[880, .07]], ok: [[660, .05]], error: [[220, .12], [180, .18]] };

export function tone(name) {
  const ctx = context();
  let at = ctx.currentTime;
  for (const [frequency, length] of TONES[name]) {
    const oscillator = ctx.createOscillator();
    const gain = ctx.createGain();
    oscillator.frequency.value = frequency;
    gain.gain.setValueAtTime(.12, at);
    gain.gain.exponentialRampToValueAtTime(.001, at + length);
    oscillator.connect(gain).connect(ctx.destination);
    oscillator.start(at);
    oscillator.stop(at + length);
    at += length + .03;
  }
}

const models = {};   // one per language, each loaded once

export class Voice {
  constructor({ onCommand, onStatus, onHeard, onPartial = () => {}, deaf, language, text }) {
    Object.assign(this, { onCommand, onStatus, onHeard, onPartial, deaf, language, text, stream: null, nodes: [], recognizer: null, run: 0 });
  }

  // False until a tap on the page lets the browser process sound.
  get awake() { return context().state === 'running'; }

  get ready() { return Boolean(this.recognizer); }

  async start() {
    this.stop();
    this.active = true;
    const run = this.run;
    const ctx = context();
    this.onStatus(this.text('micOpening'));
    const name = this.language();
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    if (run !== this.run) return stream.getTracks().forEach((t) => t.stop());
    this.stream = stream;
    if (!models[name]) {
      this.onStatus(this.text('micLoading'));
      models[name] = window.Vosk.createModel(new URL(LANGUAGES[name].model, location.href).href, -1);
      models[name].catch(() => { delete models[name]; });
    }
    const loaded = await models[name];
    if (run !== this.run) return;

    this.recognizer = new loaded.KaldiRecognizer(ctx.sampleRate, JSON.stringify(grammar(name)));
    let armedUntil = 0;
    this.recognizer.on('result', (message) => {
      const heard = message.result.text.trim();
      if (run !== this.run || !heard) return;
      const { command, armed } = match(heard, name, performance.now() < armedUntil);
      armedUntil = armed ? performance.now() + ARMED_MS : 0;
      this.onHeard(heard, Boolean(command || armed));
      if (command) this.onCommand(command);
    });
    // Words as they are recognised, before the sentence ends: proof that the microphone works.
    this.recognizer.on('partialresult', (message) => {
      if (run === this.run && message.result.partial) this.onPartial(message.result.partial.trim());
    });
    const source = ctx.createMediaStreamSource(stream);
    const processor = ctx.createScriptProcessor(4096, 1, 1);
    const silence = new Float32Array(4096);
    processor.onaudioprocess = (event) => {
      if (run !== this.run) return;
      // While the app talks, the recogniser hears silence instead of the app.
      const samples = this.deaf() ? silence : event.inputBuffer.getChannelData(0);
      this.recognizer.acceptWaveformFloat(Float32Array.from(samples), ctx.sampleRate);
    };
    source.connect(processor);
    processor.connect(ctx.destination);   // needed for processing; it outputs silence
    this.nodes = [source, processor];
    this.onStatus(this.text('micReady'));
  }

  stop() {
    this.active = false;
    this.run += 1;
    for (const node of this.nodes) node.disconnect();
    this.stream?.getTracks().forEach((t) => t.stop());
    this.recognizer?.remove();
    Object.assign(this, { stream: null, nodes: [], recognizer: null });
    this.onStatus('');
  }
}
