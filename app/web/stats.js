// Review history drawn as heatmaps, level and badges. The server does the counting.
import { lang, t } from './i18n.js';

const $ = (id) => document.getElementById(id);
const DAY = 86400000;
let data = null;
let year = null;

// Calendar days as UTC timestamps, so no daylight saving shift can lose one.
// The server says which day it is: it knows when Anki's day ends.
const today = () => Date.parse(data.date || new Date().toISOString().slice(0, 10));

const count = (at) => data.days[Math.round((today() - at) / DAY)] || 0;
const format = (at, options) => new Date(at).toLocaleDateString(lang, { ...options, timeZone: 'UTC' });
const make = (tag, properties) => Object.assign(document.createElement(tag), properties);

// Four shades, each holding about a quarter of the days with reviews.
function levels() {
  const sorted = Object.values(data.days).sort((a, b) => a - b);
  const steps = [0.25, 0.5, 0.75].map((p) => sorted[Math.floor(p * sorted.length)]);
  return (n) => (n ? 1 + steps.filter((step) => n > step).length : 0);
}

// One column per week, Monday on top, the month's name above its first week.
function heat(element, from, to) {
  const level = levels();
  const cells = [];
  let month = -1;
  let total = 0;
  let studied = 0;
  for (let at = from - ((new Date(from).getUTCDay() + 6) % 7) * DAY; at <= to;) {
    const label = make('span', { className: 'month' });
    cells.push(label);
    for (let i = 0; i < 7; i += 1, at += DAY) {
      const inside = at >= from && at <= to;
      const n = inside ? count(at) : 0;
      if (inside && new Date(at).getUTCMonth() !== month) {
        month = new Date(at).getUTCMonth();
        label.textContent = format(at, { month: 'short' });
      }
      const cell = make('span', { className: inside ? `day l${level(n)}` : 'day outside' });
      if (inside) cell.dataset.text = t('dayReviews', format(at, { dateStyle: 'medium' }), n);
      cells.push(cell);
      total += n;
      studied += n ? 1 : 0;
    }
  }
  element.replaceChildren(...cells);
  element.setAttribute('role', 'img');
  element.ariaLabel = t('heatSummary', total, studied);
}

function renderYear() {
  $('year').textContent = year;
  heat($('firstHalf'), Date.UTC(year, 0, 1), Date.UTC(year, 5, 30));
  heat($('secondHalf'), Date.UTC(year, 6, 1), Date.UTC(year, 11, 31));
  $('yearBack').disabled = year <= firstYear();
  $('yearOn').disabled = year >= new Date(today()).getUTCFullYear();
}

const firstYear = () => new Date(today() - Math.max(0, ...Object.keys(data.days).map(Number)) * DAY).getUTCFullYear();

export function changeYear(by) {
  if (!data) return;
  year = Math.min(new Date(today()).getUTCFullYear(), Math.max(firstYear(), year + by));
  renderYear();
}

export function renderStats(stats) {
  data = stats;
  year ??= new Date(today()).getUTCFullYear();
  const number = (n) => n.toLocaleString(lang);

  $('goalText').textContent = `${data.today}/${data.goal}`;
  $('goalRing').style.setProperty('--done', `${Math.min(100, (100 * data.today) / data.goal)}%`);
  $('streak').textContent = data.streak;
  const last = Math.min(...Object.keys(data.days).map(Number));
  $('streakLine').textContent = data.streak ? t('keepGoing', data.best)
    : data.total ? t('startAgain', data.best, format(today() - last * DAY, { dateStyle: 'medium' })) : t('noReviews');
  heat($('recent'), today() - 181 * DAY, today());

  $('best').textContent = data.best;
  $('share').textContent = `${Math.round((100 * data.year_days) / 365)} %`;
  $('average').textContent = number(data.average);
  $('total').textContent = number(data.total);

  const level = Math.floor(data.total / 1000);
  $('level').textContent = t('level', level);
  $('levelBar').value = (data.total % 1000) / 1000;
  $('toNext').textContent = t('toNext', number((level + 1) * 1000 - data.total), level + 1);

  const badges = [
    ...[1000, 10000, 50000, 100000].map((n) => [`${n / 1000}k`, t('reviews'), data.total >= n]),
    ...[7, 30, 100, 365].map((n) => [String(n), t('dayStreak'), data.best >= n]),
  ];
  $('badges').replaceChildren(...badges.map(([big, small, got]) => {
    const badge = make('li', { className: got ? 'got' : '' });
    badge.append(make('strong', { textContent: big }), make('span', { textContent: small }));
    badge.ariaLabel = `${big} ${small}: ${t(got ? 'earned' : 'notYet')}`;
    return badge;
  }));
  renderYear();
}

// A tap on a day says what it was.
export function pickDay(event) {
  const cell = event.target.closest('[data-text]');
  if (cell) cell.closest('.card').querySelector('.picked').textContent = cell.dataset.text;
}
