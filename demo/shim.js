// The demo's stand-in for the GobSmart server. Loaded before app.js, which then runs unchanged: every
// request to /api/ is answered here from demo.json, with pretend cards, a pretend review history and
// speech that was made in advance (audio/<id>.mp3). Nothing is sent anywhere and nothing is saved.
(() => {
  'use strict';
  const realFetch = window.fetch.bind(window);
  const DAY = 86400000;
  const GOAL = 50;

  // No login and no service worker. The microphone works as in the app: Vosk recognises "Command ..." in the browser.
  localStorage.setItem('key', 'demo');
  Object.defineProperty(navigator, 'serviceWorker', { value: undefined, configurable: true });

  const loaded = realFetch('demo.json').then((r) => r.json());
  const leaf = (deck) => deck.split('::').pop();
  const inDeck = (name, deck) => !name || deck === name || deck.startsWith(name + '::');
  let uiLang = localStorage.getItem('lang') === 'de' ? 'de' : 'en';

  // --- the pretend collection -------------------------------------------------------------------
  let data = null;
  const state = new Map();     // card id -> 'new' | 'learn' | 'review' | 'done'
  const skipped = new Set();
  const flagged = new Set();
  const shown = new Map();     // card id -> explanations already asked for
  const undo = [];
  let queue = [];
  let reviewedToday = 0;

  const json = (body, status = 200) => new Response(JSON.stringify(body), {
    status, headers: { 'Content-Type': 'application/json' } });
  const fail = (message, status) => new Response(message, { status, headers: { 'Content-Type': 'text/plain' } });

  function setup(loadedData) {
    data = loadedData;
    // A third of the cards are reviews that fell due, the rest are new.
    data.cards.forEach((card, i) => state.set(card.id, i % 3 === 0 ? 'review' : 'new'));
  }

  const open = (card) => state.get(card.id) !== 'done' && !skipped.has(card.id);
  const counts = (cards) => {
    const result = { new: 0, learn: 0, review: 0 };
    for (const card of cards) if (state.get(card.id) in result) result[state.get(card.id)] += 1;
    return result;
  };

  function decks() {
    return data.decks.map((deck, i) => {
      const { new: fresh, learn, review } = counts(data.cards.filter((c) => open(c) && inDeck(deck.name, c.deck)));
      return { id: deck.id, name: deck.name, depth: deck.name.split('::').length - 1,
        new: fresh, learn, review, collapsed: false, order: i };
    });
  }

  const byId = (id) => data.cards.find((c) => c.id === id);

  function shuffle(list) {
    for (let i = list.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [list[i], list[j]] = [list[j], list[i]];
    }
    return list;
  }

  let sessionStarted = false;
  function startSession({ deck_id: deckId, random, grouped }) {
    const deck = data.decks.find((d) => d.id === deckId);
    if (deckId && !deck) return fail('Unknown deck', 404);
    const cards = data.cards.filter((c) => open(c) && inDeck(deck?.name, c.deck));
    // Reviews first, then new cards, as in Anki; or all mixed up.
    const order = (c) => ({ learn: 0, review: 1, new: 2 })[state.get(c.id)];
    const mixed = random ? shuffle(cards) : cards.slice().sort((a, b) => order(a) - order(b));
    if (grouped) {   // one deck after the other, the decks in the order their first card came up
      const decks = [...new Set(mixed.map((c) => c.deck))];
      mixed.sort((a, b) => decks.indexOf(a.deck) - decks.indexOf(b.deck));
    }
    queue = mixed.map((c) => c.id);
    undo.length = 0;
    sessionStarted = true;
    return next();
  }

  const INTERVALS = {
    new: ['1m', '6m', '10m', '4d'], learn: ['1m', '6m', '10m', '1d'], review: ['10m', '2d', '4d', '7d'],
  };

  const next = () => json(position());

  function position() {
    const c = queue.length ? byId(queue[0]) : null;
    const body = { counts: counts(queue.map(byId)), skipped: {} };
    if (!c) return { card: null, ...body };
    return {
      card: {
        id: c.id, reps: 0, deck: c.deck, question: c.q, answer: c.a, example: c.ex,
        intervals: INTERVALS[state.get(c.id)], explanations: shown.get(c.id) || [],
        title: data.titles[uiLang][leaf(c.deck)],
      },
      ...body,
    };
  }

  function remember() {
    undo.push(JSON.stringify({ queue, state: [...state], skipped: [...skipped], reviewedToday }));
  }

  function answer({ card_id: id, rating }) {
    if (queue[0] !== id) return fail('This card was already rated or is no longer due.', 409);
    remember();
    queue.shift();
    reviewedToday += 1;
    if (rating === 1) {
      state.set(id, 'learn');
      queue.splice(Math.min(3, queue.length), 0, id);   // not straight back
    } else {
      state.set(id, 'done');
    }
    return next();
  }

  function back() {
    const before = undo.pop();
    if (!before) return json({ undone: false, ...position() });
    const saved = JSON.parse(before);
    const rated = saved.reviewedToday !== reviewedToday;
    queue = saved.queue;
    state.clear();
    saved.state.forEach(([id, value]) => state.set(id, value));
    skipped.clear();
    saved.skipped.forEach((id) => skipped.add(id));
    reviewedToday = saved.reviewedToday;
    return json({ undone: true, rated, ...position() });
  }

  function skip({ card_id: id }) {
    remember();
    skipped.add(id);
    queue = queue.filter((c) => c !== id);
    return next();
  }

  function explain({ card_id: id }) {
    const c = byId(id);
    const given = shown.get(id) || [];
    const part = c.explain[given.length];
    if (!part) {
      return fail(given.length ? 'That is all the demo has for this card.'
        : 'The real app writes an explanation here. In the demo only some cards have one: try a Cockney card.', 409);
    }
    shown.set(id, [...given, part.text]);
    return json(part);
  }

  // --- the pretend review history: a streak of 14 days, a few gaps before it, quieter weekends ---
  const noise = (n) => (((Math.sin(n * 12.9898) * 43758.5453) % 1) + 1) % 1;
  const past = (() => {
    const days = {};
    for (let ago = 1; ago <= 400; ago += 1) {
      if (ago === 15) continue;                       // the day the streak began
      const weekend = [0, 6].includes(new Date(Date.now() - ago * DAY).getDay());
      if (ago > 14 && noise(ago) > (weekend ? 0.55 : 0.82)) continue;
      days[ago] = 6 + Math.floor(noise(ago + 1000) ** 2 * 70);
    }
    return days;
  })();

  function stats() {
    const days = { ...past };
    if (reviewedToday) days[0] = reviewedToday;
    const ago = Object.keys(days).map(Number).sort((a, b) => a - b);
    let best = 0;
    let run = 0;
    let previous = null;
    for (const n of ago) {
      run = previous === n - 1 ? run + 1 : 1;
      previous = n;
      best = Math.max(best, run);
    }
    let streak = 0;
    const start = 0 in days ? 0 : 1;
    while (start + streak in days) streak += 1;
    const total = ago.reduce((sum, n) => sum + days[n], 0);
    const now = new Date();
    const date = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
    return { days, today: days[0] || 0, streak, best, total, date, goal: GOAL,
      year_days: ago.filter((n) => n < 365).length, average: Math.round(total / ago.length) };
  }

  // --- settings page: the voices that were chosen when the audio was made ---
  function settings() {
    const role = (lang) => ({
      choice: data.voices[lang].backend,
      options: [{ backend: data.voices[lang].backend, label: data.voices[lang].label, available: true }],
    });
    return {
      speech_de: role('de'), speech_en: role('en'), speech_es: role('es'),
      rewrite: { choice: 'off', options: [{ backend: 'off', label: 'off', available: true }] },
      explain: { choice: 'local', options: [{ backend: 'local', label: 'written ahead for the demo', available: true }] },
    };
  }

  // Pretend: the line on the deck screen says what a synced collection looks like. Signing in is not offered.
  const SYNC = () => ({ logged_in: true, user: 'demo', last: Math.floor(Date.now() / 1000), state: 'ok', media: null, progress: null });
  const clip = (id) => realFetch(new URL(`audio/${id}.mp3`, document.baseURI));

  async function route(path, method, body) {
    if (!data) setup(await loaded);
    const [name] = path.split('?');
    if (name.startsWith('audio/')) {
      const id = name.slice(6);
      return /^[0-9a-f]{32}$/.test(id) ? clip(id) : fail('Unknown audio', 404);
    }
    switch (name) {
      case 'missing-audio': return json({ cards: 0, checked: 0 });
      case 'status': return json({ collection: true, speech: true, lang: uiLang });
      case 'language': uiLang = body.lang === 'de' ? 'de' : 'en'; return json({ collection: true, speech: true, lang: uiLang });
      case 'phrases': return json(data.phrases[uiLang]);
      case 'decks': return json(decks());
      case 'stats': return json(stats());
      case 'session': return startSession(body);
      case 'session/ahead': return json({ audio: [] });
      // As the server: without a session the app is told so, and starts it again (after a reload).
      case 'session/next': return sessionStarted ? next() : fail('No session', 409);
      case 'answer': return answer(body);
      case 'undo': return back();
      case 'skip': return skip(body);
      case 'flag': if (!flagged.delete(body.card_id)) flagged.add(body.card_id); return json({ flagged: flagged.has(body.card_id) });
      case 'unflag': flagged.delete(body.card_id); // and the list as it is now
      case 'flagged': return json([...flagged].map((id) => ({ card_id: id, label: byId(id).q[0].text })));
      case 'skipped': return json([...skipped].map((id) => ({ card_id: id, label: byId(id).q[0].text })));
      case 'unskip': skipped.delete(body.card_id); return json([...skipped].map((id) => ({ card_id: id, label: byId(id).q[0].text })));
      case 'explain': return explain(body);
      case 'settings': return json(settings());
      case 'sample': return clip(data.voices[body.lang].sample[0]);
      case 'card-languages':
        return json({ default: 'en', codes: ['de', 'en', 'es'],
          decks: data.decks.map((d) => ({ name: d.name, depth: d.name.split('::').length - 1, lang: '' })) });
      case 'pregen': return json({ running: false, cards: 0, new_chars: 0, local_chars: 0 });
      case 'pregen/cancel': return json({ running: false });
      case 'speech-limits': return json({ running: false });
      case 'sync': case 'sync/logout': return json(SYNC());
      // A password typed into a demo must not go anywhere: signing in is simply not offered.
      case 'sync/login': case 'sync/download': return fail('Signing in to AnkiWeb is switched off in the demo.', 409);
      default: return fail(`Not part of the demo: ${name}`, 404);
    }
  }

  // The upload goes through XMLHttpRequest, for its progress: refuse that too, and do not offer the panel.
  const realOpen = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (method, url, ...rest) {
    if (String(url).includes('/api/')) throw new Error('Nothing is sent anywhere from the demo.');
    return realOpen.call(this, method, url, ...rest);
  };
  document.addEventListener('DOMContentLoaded', () => { document.getElementById('transfer').hidden = true; document.getElementById('saveRow').hidden = true; });

  window.fetch = (input, init = {}) => {
    const url = new URL(typeof input === 'string' ? input : input.url, document.baseURI);
    const at = url.pathname.indexOf('/api/');
    if (at < 0) return realFetch(input, init);
    // Moving audio would send files: not in the demo.
    if (url.pathname.includes('/api/transfer/')) return Promise.resolve(new Response('Moving audio is switched off in the demo.', { status: 409 }));
    const body = init.body ? JSON.parse(init.body) : undefined;
    return route(url.pathname.slice(at + 5) + url.search, init.method || 'GET', body);
  };
})();
