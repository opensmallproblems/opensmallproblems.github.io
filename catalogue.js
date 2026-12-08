'use strict';
const catalogue = document.querySelector('#catalogue');
const tools = document.querySelector('#catalogue-controls');
const field = document.querySelector('#filter');
const order = document.querySelector('#catalogue-order');
const status = document.querySelector('#count');
const empty = document.querySelector('#no-notes');
const areaFilters = [...tools.querySelectorAll('[data-filter-area]')];
const normalize = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const rows = [...catalogue.querySelectorAll('[data-note]')].map((node, index) => ({
  node, index, area: node.dataset.area,
  time: Number(node.dataset.posted), stars: Number(node.dataset.significance),
  search: normalize(node.textContent + ' ' + node.dataset.search)
}));
const params = new URL(location.href).searchParams;
let area = areaFilters.some(b => b.dataset.filterArea === params.get('area'))
  ? params.get('area') : '';
field.value = params.get('q') || '';
order.value = params.get('sort') === 'significance' ? 'significance' : 'newest';
tools.hidden = false;

function update(reorder = false) {
  if (reorder) {
    const ranked = order.value === 'significance';
    for (const r of [...rows].sort((a,b) =>
      (ranked ? b.stars-a.stars : 0) || b.time-a.time || a.index-b.index)) {
      catalogue.append(r.node);
    }
  }
  const query = normalize(field.value).trim().split(/\s+/).filter(Boolean);
  let visible = 0;
  for (const r of rows) {
    const match = (!area || area === r.area) && query.every(t => r.search.includes(t));
    r.node.hidden = !match;
    if (match) visible++;
  }
  for (const btn of areaFilters) btn.setAttribute('aria-pressed', String(btn.dataset.filterArea === area));
  status.textContent = visible + ' of ' + rows.length + ' entries';
  empty.hidden = visible > 0;
  const url = new URL(location.href);
  const prefs = {sort: order.value === 'significance' ? 'significance' : '', area, q: field.value.trim()};
  for (const [key, value] of Object.entries(prefs)) {
    if (value) url.searchParams.set(key,value); else url.searchParams.delete(key);
  }
  if (url.href !== location.href) history.replaceState(history.state, '', url);
}

tools.addEventListener('click', e => {
  const btn = e.target.closest('[data-filter-area]');
  if (btn && tools.contains(btn)) { area = btn.dataset.filterArea; update(); }
});
catalogue.addEventListener('click', e => {
  const btn = e.target.closest('[data-card-area]');
  if (!btn || !catalogue.contains(btn)) return;
  area = btn.dataset.cardArea;
  update();
  areaFilters.find(x => x.dataset.filterArea === area)?.focus();
});
order.addEventListener('change', () => update(true));
field.addEventListener('input', () => update());
update(true);
