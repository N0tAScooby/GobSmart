import { showText } from './math.js';
import { changeYear, pickDay, renderStats } from './stats.js';
import { lang, setLanguage, t, voiceName } from './i18n.js';
import { Voice, tone } from './voice.js';

const $ = (id) => document.getElementById(id);
const views = ['login', 'decks', 'review', 'skippedView', 'settingsView'];
const player = new Audio();
// A tiny silent WAV: playing it inside a tap unlocks audio on phones.
const SILENCE = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=';

let key = localStorage.getItem('key') || '';
let card = null;
let revealed = false;
let paused = false;
let shownAt = 0;
let thinkMs = 0;
let requestId = '';
let playback = 0;          // bumping this cancels whatever is being spoken
let busy = false;
let wakeLock = null;
let phrases = {};          // name -> audio ids of the app's own announcements
let speaking = false;
let quietUntil = 0;
let explaining = false;  // one explanation is being written
let lastSpoken = null;   // what "wiederholen" repeats
let announcedDeck = '';   // the deck name is said when it changes
const blobs = new Map();   // audio id -> promise of an object URL
let reviewed = null;       // { today, goal }: counts towards the daily goal
let allDecks = [];
let root = null;           // id of the deck drilled into on the deck screen
let dueOnly = localStorage.getItem('dueOnly') === '1';

function show(view) {
  for (const name of views) $(name).hidden = name !== view;
  if (view === 'settings' || view === 'login') voice.stop();
  if (view === 'decks') { $('deckMic').textContent = startHint(); listenForStart(); }
}

const startHint = () => voice.ready ? t(voice.awake ? 'micStart' : 'micTap') : '';
const startListening = () => voice.start().catch((error) => {
  voice.stop();
  $('micStatus').textContent = $('deckMic').textContent = t('noMic') + error.message;
});

// "Befehl zufällig" on the deck list. Only where the microphone was allowed before:
// opening the list must not ask for it.
async function listenForStart() {
  const permission = await navigator.permissions?.query({ name: 'microphone' }).catch(() => null);
  if (permission?.state === 'granted' && !voice.active && !$('decks').hidden) startListening();
}

// Once per visit, on the start screen: load the recogniser and ask for the microphone from a tap,
// so the first session already listens. "Not now" leaves the old behaviour (it loads on Start).
let voiceOffered = false;
function offerVoiceSetup() {
  if (voiceOffered || (voice.ready && voice.awake) || !navigator.mediaDevices?.getUserMedia) return;
  voiceOffered = true;
  const dialog = $('voiceSetup');
  $('voiceProgress').textContent = '';
  dialog.showModal();
  $('voiceGo').disabled = false;
}
$('voiceGo').addEventListener('click', async () => {
  const go = $('voiceGo');
  go.disabled = true;
  try {
    await voice.start();   // inside the tap: the browser allows the microphone and sound
    tone('ok');
    $('voiceProgress').textContent = t('voiceReadyShort');
    setTimeout(() => $('voiceSetup').close(), 600);
  } catch (error) {
    voice.stop();
    $('voiceProgress').textContent = t('noMic') + error.message;
    go.disabled = false;
  }
});
$('voiceSetup').addEventListener('click', (event) => { if (event.target === $('voiceSetup')) $('voiceSetup').close(); });

function say(message) { $('message').textContent = message; }

// Safe to send twice: reads, starting a session, and answers (they carry a request id).
const REPEATABLE = ['answer', 'session', 'session/next'];
let studying = null;   // what this tab is reviewing: { deck_id, random }

const send = (path, body) => fetch('/api/' + path, {
  method: body === undefined ? 'GET' : 'POST',
  headers: { Authorization: 'Bearer ' + key, ...(body && { 'Content-Type': 'application/json' }) },
  body: body && JSON.stringify(body),
});

// Rides out a server restart or a dropped connection.
async function patient(path, body) {
  const tries = body === undefined || REPEATABLE.includes(path) ? [1000, 2000, 4000, 8000] : [];
  for (;;) {
    const wait = tries.shift();
    try {
      const response = await send(path, body);
      if (!wait || ![502, 503, 504].includes(response.status)) return response;
    } catch (error) {
      if (!wait) throw error;
    }
    await new Promise((resolve) => setTimeout(resolve, wait));
  }
}

async function api(path, body) {
  let response = await patient(path, body);
  // The server has forgotten the session: start it again and repeat the request.
  if (response.status === 409 && path !== 'session' && studying
      && (await response.clone().text()).includes('No session')) {
    await patient('session', { ...studying, sync: false });
    response = await patient(path, body);
  }
  if (response.status === 401) { logout(); throw new Error(t('badKey')); }
  if (!response.ok) {
    throw Object.assign(new Error(await response.text() || response.statusText), { status: response.status });
  }
  return response;
}

const json = async (path, body) => (await api(path, body)).json();
// Days end where the user is, so the server is told the time zone.
const statsPath = 'stats?tz=' + encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone);

function load(id) {
  if (!blobs.has(id)) {
    const promise = api('audio/' + id).then((r) => r.blob()).then((b) => URL.createObjectURL(b));
    promise.catch(() => blobs.delete(id));
    blobs.set(id, promise);
  }
  return blobs.get(id);
}

function stopAudio() { playback += 1; player.pause(); speaking = false; }

// `beep` marks "now listening" after a card side was read.
async function speak(parts, beep = true, onPart = () => {}) {
  stopAudio();
  const mine = playback;
  speaking = true;
  try {
    for (const [part, id] of parts.flatMap((p, i) => p.audio.map((id) => [i, id]))) {
      const url = await load(id);
      if (mine !== playback) return;
      onPart(part);
      player.src = url;
      await player.play();
      await new Promise((resolve) => { player.onended = player.onpause = resolve; });
      if (mine !== playback) return;
    }
    if (beep && parts.length) tone('listen');
  } catch (error) {
    say(t('noAudio') + error.message);
    tone('error');
  } finally {
    if (mine === playback) {
      speaking = false;
      quietUntil = performance.now() + 150;   // let the speaker fall silent
    }
  }
}

const announce = (name) => speak((phrases[name] ? [{ audio: phrases[name] }] : []), false);

// What the recogniser made of the last utterance. It only knows the command words,
// anything else comes out as "[unk]", shown here as "…".
let heardTimer = 0;
function showHeard(text, isCommand) {
  const words = text.replaceAll('[unk]', '…');
  $('heard').textContent = t(isCommand ? 'understood' : 'notCommand', words);
  if (!$('decks').hidden) $('deckMic').textContent = $('heard').textContent;
  $('heard').className = isCommand ? 'command' : '';
  clearTimeout(heardTimer);
  heardTimer = setTimeout(() => { $('heard').textContent = ''; $('deckMic').textContent = startHint(); }, 6000);
}

function showPartial(text) {
  const words = text.replaceAll('[unk]', '…');
  $('heard').textContent = words;
  $('heard').className = 'partial';
  if (!$('decks').hidden) $('deckMic').textContent = words;
  clearTimeout(heardTimer);
  heardTimer = setTimeout(() => { $('heard').textContent = ''; $('deckMic').textContent = startHint(); }, 6000);
}

const voice = new Voice({
  onHeard: showHeard,
  onPartial: showPartial,
  language: () => lang,
  text: t,
  deaf: () => speaking || performance.now() < quietUntil,
  onCommand: (command) => handleVoice(command),
  onStatus: (message) => {
    $('micStatus').textContent = message;
    if ($('voiceSetup').open && message) $('voiceProgress').textContent = message;
    $('deckMic').textContent = message === t('micReady') ? startHint() : message;
  },
});

async function keepAwake(on) {
  try {
    if (on && !wakeLock) wakeLock = await navigator.wakeLock?.request('screen');
    if (wakeLock) wakeLock.onrelease = () => { wakeLock = null; };
    if (!on && wakeLock) { await wakeLock.release(); wakeLock = null; }
  } catch { /* not supported or refused: the screen may turn off */ }
}

const text = (parts) => parts.map((p) => p.text).join('\n');

// `before` is an announcement to make ahead of the next question.
function render(state, before) {
  const sameCard = card && state.card && card.id === state.card.id;
  card = state.card;
  revealed = false;
  paused = false;
  lastSpoken = null;
  $('explanations').replaceChildren(...(card?.explanations || []).map(paragraph));
  requestId = crypto.randomUUID?.() || String(Date.now()) + Math.random();
  for (const [name, value] of [['new', state.counts.new], ['learn', state.counts.learn], ['due', state.counts.review]]) {
    $('counts').querySelector('.' + name).textContent = value;
  }
  document.querySelectorAll('.rating small').forEach((e, i) => { e.textContent = card ? card.intervals[i] : ''; });
  const skipped = Object.entries(state.skipped).map(([reason, n]) => `${n}× ${t('reason_' + reason.replaceAll(' ', '_'))}`);
  $('skippedInfo').textContent = skipped.length ? t('left') + skipped.join(', ') : '';
  const path = card ? card.deck.split('::') : [];
  $('deckName').textContent = path.pop() || '';
  $('deckPath').textContent = path.join(' › ');
  $('done').hidden = Boolean(card);
  $('question').hidden = !card;
  showText($('question'), card ? text(card.question) : '');
  // Large type for short cards; long ones step down so they still fit.
  const length = card ? Math.max(text(card.question).length, text(card.answer).length) : 0;
  $('card').className = length > 160 ? 'long' : length > 60 ? 'medium' : 'short';
  $('card').scrollTop = 0;
  $('deckChange').hidden = true;
  showText($('answer'), card ? text(card.answer) : '');
  showText($('example'), card ? text(card.example) : '');
  $('answer').hidden = $('example').hidden = true;
  if (!sameCard) {
    for (const promise of blobs.values()) promise.then(URL.revokeObjectURL, () => {});
    blobs.clear();
  }
  buttons();
  shownAt = performance.now();
  if (card) {
    for (const id of [...card.question, ...card.answer].flatMap((p) => p.audio)) load(id).catch(() => {});
    const changed = card.deck !== announcedDeck;
    const title = changed ? [{ audio: card.title }] : [];
    announcedDeck = card.deck;
    const lead = [...(before ? [{ audio: phrases[before] || [] }] : []), ...title];
    if (changed) showDeckChange();
    // The deck screen stays up until the question itself starts.
    speak([...lead, ...card.question], true, (part) => { if (part >= lead.length) $('deckChange').hidden = true; })
      .finally(() => { if (card && card.deck === announcedDeck && !speaking) $('deckChange').hidden = true; });
  } else {
    showDone();
    speak([before, 'done'].filter(Boolean).map((name) => ({ audio: phrases[name] || [] })), false);
  }
}

let changeTimer = 0;
function showDeckChange() {
  $('changeName').textContent = $('deckName').textContent;
  $('changePath').textContent = $('deckPath').textContent;
  $('deckChange').hidden = false;
  clearTimeout(changeTimer);   // without audio nothing else would take it away
  changeTimer = setTimeout(() => { $('deckChange').hidden = true; }, 2500);
}

async function showDone() {
  const stats = await json(statsPath).catch(() => null);
  if (card || !stats) return;
  reviewed = { today: stats.today, goal: stats.goal };
  $('doneTitle').textContent = t(stats.today >= stats.goal ? 'goalReached' : 'noCard');
  $('doneCount').textContent = stats.today;
  $('doneStreak').textContent = t('streakNow', stats.streak);
}

function buttons() {
  $('reveal').hidden = revealed || !card;
  $('card').classList.toggle('revealed', revealed);
  $('ratings').hidden = !revealed;
  $('reveal').disabled = !card || paused;
  for (const b of document.querySelectorAll('.rating')) b.disabled = !card || paused;
  $('exampleButton').hidden = !card || !card.example.length;
  $('exampleButton').disabled = !revealed;
  $('explainButton').hidden = !card || !revealed;
  $('explanations').hidden = !revealed;   // saved ones would give the answer away
  $('pause').querySelector('span').textContent = t(paused ? 'resume' : 'pause');
  $('pause').querySelector('use').setAttribute('href', `icons.svg#${paused ? 'play' : 'pause'}`);
}

async function rate(rating) {
  if (!card || !revealed || paused) return;
  stopAudio();
  try {
    const next = await json('answer', {
      request_id: requestId, card_id: card.id, reps: card.reps, rating, think_ms: Math.round(thinkMs),
    });
    const reached = reviewed && ++reviewed.today === reviewed.goal;
    render(next, reached ? 'goal' : undefined);
    if (reached) say(t('goalReached'));
  } catch (error) {
    if (error.status !== 409) throw error;
    // Another tab or device moved on: take this tab's deck back.
    render(await json('session', { ...studying, sync: false }), 'stale');
    say(t('stale'));
  }
}

// Every voice command of the next milestone maps onto one of these.
const paragraph = (text) => {
  const element = document.createElement('p');
  showText(element, text);
  return element;
};

// Which model does what. The samples are one fixed sentence, fetched when asked for.
// A speech role without its own label, for a language added later, gets the browser's name for it.
const roleName = (role) => role === 'explain' ? `„${t('explain')}“`
  : role.startsWith('speech_') && t(role) === role
    ? new Intl.DisplayNames([lang], { type: 'language' }).of(role.slice(7)) : t(role);
let sampleUrl = '';

async function playSample(lang, backend, button) {
  button.disabled = true;
  button.textContent = t('making');
  try {
    const response = await api('sample', { lang, backend });
    URL.revokeObjectURL(sampleUrl);
    sampleUrl = URL.createObjectURL(await response.blob());
    await new Audio(sampleUrl).play();
  } finally {
    button.disabled = false;
    button.textContent = t('listen');
  }
}

function forgetAudio() {
  for (const promise of blobs.values()) promise.then(URL.revokeObjectURL, () => {});
  blobs.clear();
}

// The detected limits of the local voice, and the owner's say over them (Automatic = detected).
function renderLimits(info) {
  $('limits').hidden = !info.running;
  if (!info.running) return;
  const { detected, using, override } = info;
  $('limitsInfo').textContent = t('limitsInfo', info.cpus, info.usable_gb, detected.workers, detected.models)
    + (override.workers || override.models ? ` → ${using.workers} / ${using.models}` : '');
  const fill = (element, count, chosen, found) => {
    element.replaceChildren(new Option(`${t('automatic')} (${found})`, 0, false, !chosen),
      ...Array.from({ length: count }, (_, i) => new Option(String(i + 1), i + 1, false, i + 1 === chosen)));
    element.onchange = () => run(async () => renderLimits(await json('speech-limits',
      { workers: Number($('limitWorkers').value), models: Number($('limitModels').value) })));
  };
  fill($('limitWorkers'), 8, override.workers, detected.workers);
  fill($('limitModels'), 3, override.models, detected.models);
}

function renderCardLanguages({ default: fallback, codes, decks }) {
  const names = new Intl.DisplayNames([lang], { type: 'language' });
  const select = (deck, chosen, none) => {
    const element = document.createElement('select');
    element.ariaLabel = deck || t('cardLanguage');
    const options = (none ? [['', none]] : []).concat(codes.map((code) => [code, names.of(code)]));
    element.append(...options.map(([value, label]) => new Option(label, value, false, value === chosen)));
    element.addEventListener('change', () => run(async () => {
      renderCardLanguages(await json('card-languages', { deck, lang: element.value }));
      forgetAudio();
    }));
    return element;
  };
  $('cardLanguage').replaceChildren(select('', fallback));
  $('deckLanguages').replaceChildren(...decks.map((deck) => {
    const row = document.createElement('label');
    row.style.paddingLeft = `${deck.depth}rem`;
    row.append(deck.name.split('::').pop(), select(deck.name, deck.lang, t('asAbove')));
    return row;
  }));
}

function renderSettings(roles) {
  const make = (tag, properties) => Object.assign(document.createElement(tag), properties);
  $('settingsList').replaceChildren(...Object.entries(roles).map(([role, { choice, options }]) => {
    const speech = role.startsWith('speech_');
    const box = make('div', { className: 'setting' });
    box.append(make('label', { textContent: roleName(role) }));
    const select = make('select', { ariaLabel: roleName(role) });
    for (const { backend, label, available } of options) {
      const name = backend === 'off' ? t('off')
        : speech && backend !== 'hosted' ? `${t('local')}: ${voiceName(label)}` : `${t(backend)}: ${label}`;
      select.append(make('option', {
        value: backend, textContent: available ? name : `${name} – ${t('unavailable')}`,
        disabled: !available, selected: backend === choice,
      }));
    }
    select.addEventListener('change', () => run(async () => {
      renderSettings(await json('settings', { role, backend: select.value }));
      forgetAudio();   // the same card now has another voice
    }));
    const row = make('div', { className: 'option' });
    row.append(select);
    if (speech) {
      const button = make('button', { className: 'quiet', textContent: t('listen') });
      button.addEventListener('click', () => run(() => playSample(role.slice(7), select.value, button)));
      row.append(button);
    }
    box.append(row);
    return box;
  }));
}

let syncPoll = 0;
const percent = (p) => p?.total ? Math.floor(100 * p.done / p.total) : null;

// While images and recordings download, the bar follows along.
function showMedia(status) {
  const syncing = status.media === 'syncing';
  const done = percent(status.progress);
  $('syncBar').hidden = !syncing;
  if (done === null) $('syncBar').removeAttribute('value'); else $('syncBar').value = done / 100;
  const files = status.progress?.files.toLocaleString(lang);
  $('syncCount').textContent = !syncing ? '' : done === null ? t('mediaCount', files) : t('mediaProgress', done, files);
  if (syncing) {
    syncPoll ||= setTimeout(async () => {
      syncPoll = 0;
      if ($('settingsView').hidden) return;
      try { renderSync(await json('sync')); } catch (error) { say(error.message); }
    }, 2000);
  }
}

// A moving bar while the server is being asked: there is nothing to count yet.
async function working(request) {
  $('syncBar').removeAttribute('value');
  $('syncBar').hidden = false;
  $('syncInfo').textContent = t('syncing');
  try {
    renderSync(await request());
  } catch (error) {
    $('syncBar').hidden = true;
    renderSync(await json('sync'));
    throw error;
  }
}

function renderSync(status) {
  showMedia(status);
  $('syncLogin').hidden = status.logged_in;
  $('syncActions').hidden = !status.logged_in;
  const lines = [];
  if (status.logged_in) {
    lines.push(t('signedInAs', status.user),
      status.last ? t('lastSync', new Date(status.last * 1000).toLocaleString(lang)) : t('neverSynced'));
    if (['full_sync', 'full_download', 'new'].includes(status.state)) lines.push(t('needsDownload'));
    if (status.state === 'full_upload') lines.push(t('needsUpload'));
    if (status.media) lines.push(t(status.media === 'syncing' ? 'mediaSyncing' : 'mediaFailed'));
  }
  $('syncInfo').textContent = lines.join(' · ');
}

async function applyLanguage(next) {
  setLanguage(next);
  $('language').value = lang;
}

// The line under the start buttons: what is loaded, and whether it is in sync.
function showSync(status) {
  const time = status?.last ? new Date(status.last * 1000).toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' }) : '';
  $('syncState').textContent = !status ? t('syncBroken') : !status.logged_in ? t('syncOff')
    : status.state === 'ok' ? t('synced', time) : t('syncNeeds');
  if (status?.media === 'syncing' && percent(status.progress) !== null) {
    $('syncState').textContent += ' · ' + t('media', percent(status.progress));
  }
}

// Syncing must never keep anyone from reviewing: a failure is shown, not thrown.
async function syncShown() {
  $('syncState').textContent = t('syncing');
  try { showSync(await json('sync', {})); } catch { showSync(null); }
}

let watching = 0;
function showPregen(status) {
  const running = !!status.running && !status.dry_run;
  $('pregenStart').hidden = running;
  $('pregenStop').hidden = $('pregenBar').hidden = !running;
  $('pregenBar').value = status.total ? status.done / status.total : 0;
  if (running) {
    // Before the first card come the app's own messages and the deck names.
    $('pregenInfo').textContent = status.done ? t('progress', status.done, status.total, status.files)
      : t('announcements', status.files || 0);
    watching ||= setTimeout(async () => {
      watching = 0;
      try { showPregen(await json('pregen')); } catch (error) { say(error.message); }
    }, 1500);
  } else if (status.files !== undefined && !status.dry_run) {
    $('pregenInfo').textContent = status.stopped === 'cancelled' ? t('cancelled', status.files)
      : status.stopped ? t('limited', status.stopped, status.files) : t('finished', status.files);
  }
}

// The app's own yes/no question. Cancel has the focus; Escape and a tap outside say no.
function ask(title, text, yes, danger = false) {
  const dialog = $('ask');
  $('askTitle').textContent = title;
  $('askText').textContent = text;
  $('askYes').textContent = yes;
  $('askYes').className = danger ? 'danger' : 'primary';
  dialog.returnValue = '';
  dialog.showModal();
  return new Promise((resolve) => dialog.addEventListener('close', () => resolve(dialog.returnValue === 'yes'), { once: true }));
}
$('ask').addEventListener('click', (event) => { if (event.target === $('ask')) $('ask').close(); });

const actions = {
  async pregen() {
    const days = Number($('pregenDays').value);
    $('pregenStart').disabled = true;
    try {
      $('pregenInfo').textContent = t('counting');
      const plan = await json('pregen', { days, max_chars: 1e9, dry_run: true });
      if (!plan.new_chars && !plan.local_chars) { $('pregenInfo').textContent = t('nothingToMake'); return; }
      const question = t('confirmMake', plan.cards, plan.new_chars.toLocaleString(lang), plan.local_chars.toLocaleString(lang));
      $('pregenInfo').textContent = '';
      // Rewriting makes texts longer; the cap stays a little above what was counted.
      if (await ask(t('confirmMakeTitle'), question, t('start'))) showPregen(await json('pregen', { days, max_chars: Math.ceil(plan.new_chars * 1.3) + 1000 }));
    } finally {
      $('pregenStart').disabled = false;
    }
  },
  // The archive is kept in memory while it arrives: fine for a few hundred MB, use --since for less.
  async transferExport() {
    const info = $('transferInfo');
    info.textContent = t('transferPreparing');
    const response = await api('transfer/export?since=' + Number($('transferSince').value));
    const reader = response.body.getReader();
    const parts = [];
    let got = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      parts.push(value);
      got += value.length;
      info.textContent = t('transferReceived', Math.round(got / 1e6));
    }
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob(parts, { type: 'application/x-tar' }));
    link.download = 'gobsmart-audio.tar';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    info.textContent = t('transferReceived', Math.round(got / 1e6)).replace(' …', '');
  },
  async transferImport() {
    const file = $('transferFile').files[0];
    const info = $('transferInfo');
    if (!file) { info.textContent = t('transferPick'); return; }
    $('transferBar').hidden = false;
    $('transferBar').value = 0;
    const reply = await new Promise((resolve) => {
      const request = new XMLHttpRequest();   // fetch cannot report how much has been sent
      request.open('POST', '/api/transfer/import?use_settings=' + ($('transferSettings').checked ? 1 : 0));
      request.setRequestHeader('Authorization', 'Bearer ' + key);
      request.upload.onprogress = (event) => {
        $('transferBar').value = event.loaded / event.total;
        info.textContent = t('transferSent', Math.round(100 * event.loaded / event.total));
      };
      request.onload = () => resolve({ status: request.status, text: request.responseText });
      request.onerror = () => resolve({ status: 0, text: '' });
      request.send(file);
    });
    $('transferBar').hidden = true;
    if (reply.status === 401) { logout(); throw new Error(t('badKey')); }
    if (reply.status !== 200) {
      let why = reply.text;
      try { why = JSON.parse(reply.text).detail; } catch { /* not JSON: show it as it is */ }
      throw new Error(t('transferFailed') + (why || 'no connection'));
    }
    const result = JSON.parse(reply.text);
    info.textContent = t('transferDone', result.files, result.skipped, result.rewrites) + (result.choices ? t('transferDoneChoices') : '');
    $('transferFile').value = '';
    forgetAudio();   // the same card may now have another voice
    renderSettings(await json('settings'));
    renderLimits(await json('speech-limits'));
  },
  async pregenStop() { showPregen(await json('pregen/cancel', {})); },
  async showSettings() {
    renderSettings(await json('settings'));
    renderSync(await json('sync'));
    renderCardLanguages(await json('card-languages'));
    showPregen(await json('pregen'));
    renderLimits(await json('speech-limits'));
    show('settingsView');
  },
  async syncNow() { await working(() => json('sync', {})); },
  async syncDownload() {
    if (await ask(t('confirmDownloadTitle'), t('confirmDownload'), t('replace'), true)) await working(() => json('sync/download', {}));
  },
  async syncLogout() { renderSync(await json('sync/logout', {})); },
  reveal() {
    if (!card || revealed || paused) return;
    revealed = true;
    thinkMs = performance.now() - shownAt;
    $('answer').hidden = false;
    buttons();
    $('card').scrollTop = $('answer').offsetTop - 40;   // a long question must not hide the answer
    speak(card.answer);
  },
  again: () => rate(1),
  hard: () => rate(2),
  good: () => rate(3),
  easy: () => rate(4),
  async explain() {
    if (!card || !revealed || paused || explaining) return tone('error');
    explaining = true;
    tone('ok');   // heard: writing one takes a moment
    const asked = card;
    try {
      const part = await json('explain', { card_id: card.id });
      if (card !== asked) return;   // rated in the meantime; it is saved for next time
      $('explanations').append(paragraph(part.text));
      $('explanations').lastChild.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      lastSpoken = [part];
      speak(lastSpoken);
    } finally {
      explaining = false;
    }
  },
  help() { return announce('help'); },
  repeat() { if (card) speak(lastSpoken || (revealed ? card.answer : card.question)); },
  example() {
    if (!card || !revealed) return tone('error');
    if (!card.example.length) return announce('noexample');
    $('example').hidden = false;
    speak(card.example);
  },
  async undo() {
    stopAudio();
    const state = await json('undo', {});
    if (state.undone && reviewed) reviewed.today -= 1;
    render(state, state.undone ? 'undone' : 'nothing');
    say(t(state.undone ? 'undone' : 'nothing'));
  },
  async skip() {
    if (!card) return;
    stopAudio();
    render(await json('skip', { card_id: card.id }), 'skipped');
  },
  pause() {
    paused = !paused;
    buttons();
    if (paused) announce('paused');
    else actions.repeat();
  },
  async stop() {
    const reviewing = !$('review').hidden;
    stopAudio();   // the microphone stays on: the deck list listens for "zufällig"
    $('deckChange').hidden = true;
    keepAwake(false);
    actions.light();
    await showDecks();
    if (reviewing) {
      announce('stopped');
      syncShown().then(() => showDecks(true));   // counts may have changed with the sync
    }
  },
  dark() {
    $('blackout').hidden = false;
    document.documentElement.requestFullscreen?.().catch(() => {});  // only allowed after a tap
  },
  light() {
    $('blackout').hidden = true;
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  },
  async resumeDeck() {
    const id = Number(localStorage.getItem('deck'));
    if (id) await startSession({ deck_id: id });
  },
  random: () => startSession({ random: true }),
  randomHere: () => startSession(root ? { random: true, deck_id: root } : { random: true }),
  dueOnly() {
    dueOnly = !dueOnly;
    localStorage.setItem('dueOnly', dueOnly ? '1' : '');
    renderDecks();
  },
  pagePrev: () => turn(-1),
  pageNext: () => turn(1),
  goHome: () => goTo(0),
  goDecks: () => goTo(1),
  goStats: () => goTo(2),
  yearBack: () => changeYear(-1),
  yearOn: () => changeYear(1),
  async showSkipped() { renderSkipped(await json('skipped')); show('skippedView'); },
  logout,
};

function listButton(list, parts, onClick) {
  const button = document.createElement('button');
  button.append(...parts.map((part) => Object.assign(document.createElement('span'), { textContent: part })));
  button.onclick = () => run(onClick);
  const item = document.createElement('li');
  item.append(button);
  list.append(item);
}

function renderSkipped(entries) {
  $('skippedList').replaceChildren();
  for (const entry of entries) {
    listButton($('skippedList'), [entry.label, t('askAgain')],
      async () => renderSkipped(await json('unskip', { card_id: entry.card_id })));
  }
  say(entries.length ? '' : t('noSkipped'));
}

// Runs from a tap: that is what browsers require to open the mic and play audio.
async function startSession(body) {
  player.src = SILENCE;
  player.play().catch(() => {});
  // Not awaited: loading the recogniser takes a while, and taps must work meanwhile.
  if (!voice.active) voice.start().catch((error) => {
    voice.stop();
    $('micStatus').textContent = t('noMic') + error.message;
    tone('error');
  });
  await keepAwake(true);
  say(t('syncing'));
  await syncShown();
  say(t('loadingCard'));
  phrases = await json('phrases');
  studying = body;
  const state = await json('session', { ...body, sync: false });
  say('');
  announcedDeck = '';
  if (body.deck_id && !body.random) localStorage.setItem('deck', body.deck_id);
  const stats = await json(statsPath).catch(() => null);
  reviewed = stats && { today: stats.today, goal: stats.goal };
  show('review');
  render(state);
}

// Spoken commands arrive here. Each one does what its button does.
function handleVoice(command) {
  if (!$('decks').hidden && command === 'random') return run(actions.random, true);
  if ($('review').hidden || command === 'random') return;
  if (paused && !['resume', 'stop', 'dark', 'light', 'help'].includes(command)) return;
  if (['again', 'hard', 'good', 'easy'].includes(command) && !revealed) return tone('error');
  if (command === 'reveal' && revealed) return tone('error');
  if (command === 'pause' && paused) return;
  if (command === 'help') return run(actions.help, true);
  if (command === 'resume') {
    if (!paused) return;
    command = 'pause';   // the same toggle
  }
  run(actions[command], true);
}

// Which decks are open. Starts from Anki's own state, then remembers your choice.
function openState() {
  try { return JSON.parse(localStorage.getItem('open')) || {}; } catch { return {}; }
}

const LEVELS = 3;   // shown indented; anything deeper is opened as its own screen

function renderDecks() {
  const open = openState();
  const isOpen = (deck) => open[deck.id] ?? !deck.collapsed;
  const span = (value, kind) => Object.assign(document.createElement('span'),
    { textContent: value, className: value ? kind : 'zero' });
  const leaf = (deck) => deck.name.split('::').pop();
  let top = allDecks.find((d) => d.id === root);
  if (!top) root = null;
  const base = top ? top.depth + 1 : 0;
  const shown = top ? allDecks.filter((d) => d.name.startsWith(top.name + '::')) : allDecks;
  renderCrumbs(top);
  $('dueOnly').textContent = t(dueOnly ? 'showAll' : 'onlyDue');
  $('dueOnly').setAttribute('aria-pressed', dueOnly);
  $('randomHere').textContent = top ? t('randomFrom', leaf(top)) : t('random');
  $('deckList').replaceChildren();
  let hiddenBelow = Infinity;            // depth of the closed deck we are inside
  shown.forEach((deck, i) => {
    if (deck.depth > hiddenBelow) return;
    const level = deck.depth - base;
    const hasChildren = shown[i + 1]?.depth > deck.depth;
    const drill = hasChildren && level === LEVELS - 1;
    const expanded = hasChildren && !drill && isOpen(deck);
    hiddenBelow = expanded ? Infinity : deck.depth;
    if (dueOnly && !(deck.new + deck.learn + deck.review)) return;
    const toggle = Object.assign(document.createElement('button'), {
      className: 'toggle', textContent: !hasChildren ? '' : drill ? '›' : expanded ? '▾' : '▸', disabled: !hasChildren,
      ariaLabel: t(drill ? 'open' : expanded ? 'collapse' : 'expand'),
    });
    toggle.onclick = () => {
      if (drill) root = deck.id;
      else localStorage.setItem('open', JSON.stringify({ ...openState(), [deck.id]: !expanded }));
      renderDecks();
    };
    const start = Object.assign(document.createElement('button'), { className: 'deck', textContent: leaf(deck) });
    start.onclick = () => run(() => startSession({ deck_id: deck.id }));
    const name = document.createElement('div');
    name.className = 'name';
    name.style.paddingLeft = `${level * 0.8}rem`;
    name.append(toggle, start);
    const row = document.createElement('li');
    row.className = 'deckrow';
    row.append(name, span(deck.new, 'new'), span(deck.learn, 'learn'), span(deck.review, 'due'));
    $('deckList').append(row);
  });
}

// The way back up. Long paths keep only the start, the parent and the current deck.
function renderCrumbs(top) {
  const parts = top ? top.name.split('::') : [];
  const crumbs = [{ label: t('allDecks'), id: null }, ...parts.map((label, i) => ({
    label, id: allDecks.find((d) => d.name === parts.slice(0, i + 1).join('::'))?.id,
  }))];
  const short = crumbs.length > 4 ? [crumbs[0], { ...crumbs.at(-3), label: '…' }, ...crumbs.slice(-2)] : crumbs;
  $('crumbs').replaceChildren(...(top ? short : []).map((crumb) => {
    const button = Object.assign(document.createElement('button'), { className: 'quiet', textContent: crumb.label });
    if (crumb.id === root) button.ariaCurrent = 'page';
    button.onclick = () => { root = crumb.id; renderDecks(); };
    return button;
  }));
}

// The three screens side by side: swipe, or tap a dot.
function goTo(page, instant) {
  heading = instant ? null : page;
  $('pages').scrollTo({ left: page * $('pages').clientWidth, behavior: instant ? 'instant' : 'smooth' });
  markDot(page);
}

let heading = null;   // the page being scrolled to, so that two quick presses go two pages
function turn(by) {
  const shown = [...$('dots').children].findIndex((dot) => dot.hasAttribute('aria-current'));
  goTo(Math.max(0, Math.min(2, (heading ?? Math.max(0, shown)) + by)));
}

function markDot(page) {
  $('pagePrev').hidden = page <= 0;
  $('pageNext').hidden = page >= 2;
  [...$('dots').children].forEach((dot, i) => {
    if (i === page) dot.setAttribute('aria-current', 'page'); else dot.removeAttribute('aria-current');
  });
}

async function showDecks(quiet) {
  if (quiet && $('decks').hidden) return;   // a review has started meanwhile
  if (!quiet) { show('decks'); $('deckState').textContent = t('loadingDecks'); }
  const status = await json('status');
  applyLanguage(status.lang);
  allDecks = status.collection ? await json('decks') : [];
  renderDecks();
  $('deckState').textContent = t('decksLoaded', allDecks.length);
  const open = allDecks.filter((d) => d.depth === 0).reduce((sum, d) => sum + d.new + d.learn + d.review, 0);
  $('openCards').textContent = t('openCards', open.toLocaleString(lang));
  renderStats(await json(statsPath));
  const last = allDecks.find((d) => d.id === Number(localStorage.getItem('deck')));
  $('resume').hidden = !last;
  if (last) $('resume').textContent = t('continueWith') + last.name.split('::').pop();
  say(!status.collection ? t('noCollection') : status.speech ? '' : t('noSpeech'));
  show('decks');
  markDot(Math.round($('pages').scrollLeft / ($('pages').clientWidth || 1)));
  if (!quiet) { json('sync').then(showSync, () => showSync(null)); offerVoiceSetup(); }
}

function logout() {
  localStorage.removeItem('key');
  key = '';
  stopAudio();
  show('login');
}

// One action at a time, so a double tap cannot rate two cards.
async function run(action, spoken = false) {
  if (busy) return;
  busy = true;
  say('');
  try {
    await action();
  } catch (error) {
    say(error.message.replace(/^\{"detail":"(.*)"\}$/, '$1'));
    if (spoken) tone('error');
  } finally {
    busy = false;
  }
}

document.addEventListener('click', (event) => {
  const name = event.target.closest('[data-action]')?.dataset.action;
  if (name) run(actions[name]);
});
$('login').addEventListener('submit', (event) => {
  event.preventDefault();
  key = $('key').value.trim();
  run(async () => {
    await showDecks();
    localStorage.setItem('key', key);
    $('key').value = '';
  });
});
// Keyboard, as in desktop Anki.
const RATING_KEYS = { 1: 'again', 2: 'hard', 3: 'good', 4: 'easy' };

async function toPage(page) {
  const elsewhere = $('decks').hidden;
  if (elsewhere) await actions.stop();
  goTo(page, elsewhere);
}

function shortcut(key) {
  const reviewing = !$('review').hidden;
  if (key === 'd') return () => toPage(1);
  if (!$('decks').hidden && key === 'arrowleft') return actions.pagePrev;
  if (!$('decks').hidden && key === 'arrowright') return actions.pageNext;
  if (key === 't') return () => toPage(2);
  if (key === 'o') return reviewing || !$('settingsView').hidden ? null : actions.showSettings;
  if (key === 'y') return async () => { await syncShown(); if (!$('decks').hidden) await showDecks(true); };
  if (key === 'escape') return !$('blackout').hidden ? actions.light : $('decks').hidden ? actions.stop : null;
  if (!reviewing) {
    // "Study now": the deck you were in last, or any card if there is none yet.
    if (key === 's' && !$('decks').hidden) return localStorage.getItem('deck') ? actions.resumeDeck : actions.random;
    return null;
  }
  const name = key === ' ' || key === 'enter' ? (revealed ? 'good' : 'reveal')
    : { e: 'explain', r: 'repeat', z: 'undo', '@': 'skip' }[key] || RATING_KEYS[key];
  return name ? actions[name] : null;
}

document.addEventListener('keydown', (event) => {
  const key = event.key.toLowerCase();
  const undo = key === 'z' && (event.ctrlKey || event.metaKey);
  if (event.repeat || event.altKey || ((event.ctrlKey || event.metaKey) && !undo)) return;
  if ($('ask').open || !$('login').hidden || event.target.closest('input, select, textarea')) return;
  if (key === 'enter' && event.target.closest('button, summary')) return;   // Enter presses what has focus
  const action = shortcut(key);
  if (!action) return;
  event.preventDefault();
  run(action);
});
$('language').addEventListener('change', (event) => run(async () => {
  applyLanguage((await json('language', { lang: event.target.value })).lang);
  forgetAudio();
  await actions.showSettings();
}));
$('syncLogin').addEventListener('submit', (event) => {
  event.preventDefault();
  const user = $('syncUser').value.trim();
  const password = $('syncPassword').value;
  $('syncPassword').value = '';
  run(async () => renderSync(await json('sync/login', { user, password })));
});
$('blackout').addEventListener('click', () => actions.light());
$('pages').addEventListener('scroll', () => markDot(Math.round($('pages').scrollLeft / $('pages').clientWidth)), { passive: true });
$('pages').addEventListener('click', pickDay);
$('pages').addEventListener('scrollend', () => { heading = null; });
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible' && !$('review').hidden && !paused) keepAwake(true);
});

applyLanguage(lang);
navigator.serviceWorker?.register('sw.js');
if (key) run(showDecks); else show('login');
