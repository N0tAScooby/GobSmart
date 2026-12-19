// Network first, so updates apply at once; the cache only covers a flaky connection.
const CACHE = 'gobsmart-v86';
const SHELL = ['./', 'app.js', 'i18n.js', 'voice.js', 'vendor/vosk.js', 'vendor/katex.min.js', 'math.js', 'stats.js', 'mic.svg', 'shuffle.svg', 'icons.svg', 'fonts/LilitaOne-Regular.ttf', 'icon.svg', 'logo.svg', 'slogan.svg', 'sticker-loaf.svg', 'style.css', 'manifest.webmanifest', 'sounds/noaudio-de.mp3', 'sounds/noaudio-en.mp3', 'sounds/again-de.mp3', 'sounds/hard-de.mp3', 'sounds/good-de.mp3', 'sounds/easy-de.mp3', 'sounds/again-en.mp3', 'sounds/hard-en.mp3', 'sounds/good-en.mp3', 'sounds/easy-en.mp3', 'icon-192.png', 'icon-512.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.pathname.startsWith('/api/')) return;
  event.respondWith(fetch(event.request).catch(() => caches.match(event.request, { ignoreSearch: true })));
});
