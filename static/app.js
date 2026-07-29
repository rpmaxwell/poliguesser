// PoliGuesser — SPA
'use strict';

// ── API ───────────────────────────────────────────────────────────────────────

const api = {
  async get(path) {
    const res = await fetch(`/api${path}`);
    if (!res.ok) throw new Error(`GET /api${path} → ${res.status}`);
    return res.json();
  },
  async post(path, body) {
    const res = await fetch(`/api${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(`POST /api${path} → ${res.status}`);
    return res.json();
  },
};


// ── Router ────────────────────────────────────────────────────────────────────

const appEl = document.getElementById('app');

const router = {
  go(name, props = {}) {
    const render = views[name];
    if (!render) { console.error(`Unknown view: ${name}`); return; }
    if (name !== 'game') _clearMapState();
    appEl.innerHTML = '';
    appEl.appendChild(render(props));
  },
};


// ── DOM helper ────────────────────────────────────────────────────────────────

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class')           node.className = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else                          node.setAttribute(k, v);
  }
  for (const child of children) {
    if (child == null) continue;
    node.append(typeof child === 'string' ? document.createTextNode(child) : child);
  }
  return node;
}

function detectDeviceType() {
  const w = window.innerWidth;
  if (w < 768) return 'mobile';
  if (w < 1200) return 'tablet';
  return 'desktop';
}


// ── SVG fetch & cache ─────────────────────────────────────────────────────────

const _svgCache = {};

async function fetchSVG(region) {
  if (!_svgCache[region]) {
    const res = await fetch(`/static/maps/${region}.svg`);
    if (!res.ok) throw new Error(`Failed to fetch map: ${region} (${res.status})`);
    _svgCache[region] = await res.text();
  }
  return _svgCache[region];
}

function parseSVG(text) {
  return new DOMParser()
    .parseFromString(text, 'image/svg+xml')
    .documentElement;
}


// ── MapPanZoom ────────────────────────────────────────────────────────────────

class MapPanZoom {
  constructor(svgEl, containerEl) {
    this.svg = svgEl;
    this.container = containerEl;

    const vb = svgEl.viewBox.baseVal;
    const mx = vb.width  * 0.04;
    const my = vb.height * 0.04;
    this._initial = { x: vb.x - mx, y: vb.y - my, w: vb.width + mx * 2, h: vb.height + my * 2 };
    this._cur     = { ...this._initial };
    this._ptrs    = new Map();
    this._lastDist = null;
    this._lastPos  = null;

    this._apply();
    this._bindEvents();
  }

  _apply() {
    const { x, y, w, h } = this._cur;
    this.svg.setAttribute('viewBox', `${x} ${y} ${w} ${h}`);
  }

  _toSVG(cx, cy) {
    const r = this.container.getBoundingClientRect();
    return {
      x: this._cur.x + ((cx - r.left) / r.width)  * this._cur.w,
      y: this._cur.y + ((cy - r.top)  / r.height) * this._cur.h,
    };
  }

  zoomAt(factor, cx, cy) {
    const newW = this._cur.w * factor;
    if (newW < this._initial.w * 0.08 || newW > this._initial.w * 1.6) return;
    const p = this._toSVG(cx, cy);
    this._cur.x = p.x - (p.x - this._cur.x) * factor;
    this._cur.y = p.y - (p.y - this._cur.y) * factor;
    this._cur.w = newW;
    this._cur.h = this._cur.h * factor;
    this._apply();
  }

  panBy(dx, dy) {
    const r = this.container.getBoundingClientRect();
    this._cur.x -= dx * (this._cur.w / r.width);
    this._cur.y -= dy * (this._cur.h / r.height);
    this._apply();
  }

  reset() { this._cur = { ...this._initial }; this._apply(); }

  _pinchDist() {
    const [a, b] = [...this._ptrs.values()];
    return Math.hypot(b.x - a.x, b.y - a.y);
  }
  _pinchMid() {
    const [a, b] = [...this._ptrs.values()];
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  }

  _bindEvents() {
    const c = this.container;
    c.addEventListener('wheel', e => {
      e.preventDefault();
      this.zoomAt(e.deltaY > 0 ? 1.12 : 1 / 1.12, e.clientX, e.clientY);
    }, { passive: false });

    c.addEventListener('pointerdown', e => {
      c.setPointerCapture(e.pointerId);
      this._ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (this._ptrs.size === 1)      this._lastPos  = { x: e.clientX, y: e.clientY };
      else if (this._ptrs.size === 2) { this._lastPos = null; this._lastDist = this._pinchDist(); }
    });

    c.addEventListener('pointermove', e => {
      if (!this._ptrs.has(e.pointerId)) return;
      this._ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (this._ptrs.size === 2) {
        const d = this._pinchDist();
        if (this._lastDist) this.zoomAt(this._lastDist / d, this._pinchMid().x, this._pinchMid().y);
        this._lastDist = d;
      } else if (this._ptrs.size === 1 && this._lastPos) {
        this.panBy(e.clientX - this._lastPos.x, e.clientY - this._lastPos.y);
        this._lastPos = { x: e.clientX, y: e.clientY };
      }
    });

    const end = e => {
      this._ptrs.delete(e.pointerId);
      this._lastDist = null;
      this._lastPos = this._ptrs.size === 1 ? { ...this._ptrs.values().next().value } : null;
    };
    c.addEventListener('pointerup',     end);
    c.addEventListener('pointercancel', end);
  }
}


// ── Map state & highlight ─────────────────────────────────────────────────────

let _mapSvgEl    = null;
let _highlightEl = null;

function _clearMapState() {
  _mapSvgEl = _highlightEl = null;
}

function highlightTerritory(svgPathId) {
  if (_highlightEl) {
    _highlightEl.classList.remove('highlighted', 'flash-correct', 'flash-wrong');
    _highlightEl = null;
  }
  if (!svgPathId || !_mapSvgEl) return;
  const path = _mapSvgEl.querySelector(`[data-territory-id="${svgPathId}"]`);
  if (!path) { console.warn(`Territory not found in SVG: ${svgPathId}`); return; }
  path.classList.add('highlighted');
  _highlightEl = path;
}


// ── Game utilities ────────────────────────────────────────────────────────────

/** Strip diacritics, apostrophes, hyphens; lowercase, trim. */
function normalize(str) {
  return str.normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/['\u2018\u2019\-]/g, '')
    .toLowerCase().trim();
}

/** Return true if the player's typed input matches the territory. */
function checkGuess(input, territory) {
  const norm = normalize(input);
  if (!norm) return false;
  const candidates = [territory.territory_name, ...territory.alternate_names];
  return candidates.some(name => normalize(name) === norm);
}

/** In-place Fisher-Yates shuffle; returns the same array. */
function shuffle(arr) {
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr;
}

/**
 * Flash the currently highlighted path green (correct) or pulse red (wrong),
 * and show a brief banner message over the map.
 */
function showFeedback(mapArea, isCorrect) {
  // Remove stale banner
  mapArea.querySelector('.feedback-banner')?.remove();

  const banner = el('div', { class: `feedback-banner ${isCorrect ? 'correct' : 'wrong'}` },
    isCorrect ? '✓ Correct!' : '✗ Incorrect');
  mapArea.appendChild(banner);
  setTimeout(() => banner.remove(), 900);

  if (_highlightEl) {
    if (isCorrect) {
      _highlightEl.classList.remove('highlighted');
      _highlightEl.classList.add('flash-correct');
      // highlightTerritory() will clean up flash-correct when it runs
    } else {
      _highlightEl.classList.add('flash-wrong');
      setTimeout(() => _highlightEl?.classList.remove('flash-wrong'), 700);
    }
  }
}

/** Toggle the score-history overlay inside the map area. */
function toggleScorePanel(mapArea, history) {
  const existing = mapArea.querySelector('.score-panel');
  if (existing) { existing.remove(); return; }

  const panel = el('div', { class: 'score-panel' });
  const hdr   = el('div', { class: 'score-panel-header' });
  hdr.append(
    el('h2', {}, 'History'),
    el('button', { class: 'btn btn-ghost', onclick: () => panel.remove() }, '✕'),
  );
  panel.appendChild(hdr);

  if (history.length === 0) {
    panel.append(el('p', { style: 'color:var(--color-text-muted);font-size:.9rem;padding:8px 0' },
      'No guesses yet.'));
  } else {
    for (const { territory, isCorrect } of [...history].reverse()) {
      const row = el('div', { class: `score-panel-row ${isCorrect ? 'correct' : 'wrong'}` });
      row.append(
        el('span', { class: 'result-icon' }, isCorrect ? '✓' : '✗'),
        el('span', {}, territory.territory_name),
      );
      panel.appendChild(row);
    }
  }

  mapArea.appendChild(panel);
}


// ── Views registry ────────────────────────────────────────────────────────────

const views = {
  home:       renderHome,
  mapPicker:  renderMapPicker,
  addPlayers: renderAddPlayers,
  game:       renderGame,
  summary:    renderSummary,
};


// ── Home ──────────────────────────────────────────────────────────────────────

function renderHome() {
  const root = el('div', { class: 'view-home' });
  const logo = el('div', { class: 'home-logo' });
  logo.append(
    el('h1', { class: 'home-title' }, 'PoliGuesser'),
    el('p',  { class: 'home-subtitle' }, 'Geography quiz'),
  );
  const buttons = el('div', { class: 'home-buttons' });
  const btnPractice  = el('button', { class: 'btn btn-primary'   }, 'Practice');
  const btnChallenge = el('button', { class: 'btn btn-secondary' }, 'Challenge');
  btnPractice.addEventListener( 'click', () => router.go('mapPicker', { mode: 'practice' }));
  btnChallenge.addEventListener('click', () => router.go('addPlayers'));
  buttons.append(btnPractice, btnChallenge);
  root.append(logo, buttons);
  return root;
}


// ── Map Picker ────────────────────────────────────────────────────────────────

function renderMapPicker({ mode = 'practice', players = [] } = {}) {
  const root   = el('div', { class: 'view-map-picker' });
  const header = el('div', { class: 'map-picker-header' });
  header.append(el('h2', {}, 'Choose a Region'));

  const grid    = el('div', { class: 'region-grid' });
  const footer  = el('div', { class: 'map-picker-footer' });
  const backBtn  = el('button', { class: 'btn btn-ghost' }, '← Back');
  backBtn.addEventListener('click', () =>
    router.go(mode === 'challenge' ? 'addPlayers' : 'home',
              mode === 'challenge' ? { players } : {}));
  footer.append(backBtn);
  root.append(header, grid, footer);

  (async () => {
    let regions;
    try { regions = await api.get('/regions'); }
    catch { grid.innerHTML = `<p style="color:var(--color-accent)">Failed to load regions.</p>`; return; }

    const thumbSVGs = await Promise.all(regions.map(r => fetchSVG(r.id).catch(() => null)));

    for (const [i, region] of regions.entries()) {
      const card  = el('div', { class: 'region-card' });
      const thumb = el('div', { class: 'region-card-thumb' });
      if (thumbSVGs[i]) {
        const svgEl = parseSVG(thumbSVGs[i]);
        svgEl.removeAttribute('width');
        svgEl.removeAttribute('height');
        thumb.appendChild(svgEl);
      }
      card.append(
        thumb,
        el('div', { class: 'region-card-name'  }, region.name),
        el('div', { class: 'region-card-count' }, `${region.territory_count} territories`),
      );
      card.addEventListener('click', () => {
        router.go('game', { mode, region: region.id, players });
      });
      grid.appendChild(card);
    }
  })();

  return root;
}


// ── Add Players ───────────────────────────────────────────────────────────────

function renderAddPlayers({ players: initial = [] } = {}) {
  const root      = el('div', { class: 'view-add-players' });
  const header    = el('div', { class: 'add-players-header' });
  header.append(el('h2', {}, 'Add Players'));

  const inputRow  = el('div', { class: 'add-player-row' });
  const nameInput = el('input', {
    class: 'player-name-input', type: 'text',
    placeholder: 'Player name…',
    autocomplete: 'off', autocorrect: 'off', autocapitalize: 'words',
  });
  const addBtn = el('button', { class: 'btn btn-primary' }, 'Add');
  inputRow.append(nameInput, addBtn);

  const playerList = el('div', { class: 'player-list' });

  const footer  = el('div', { class: 'add-players-footer' });
  const hint    = el('span', { class: 'add-players-hint' }, '');
  const backBtn = el('button', { class: 'btn btn-ghost' }, '← Back');
  const nextBtn = el('button', { class: 'btn btn-primary', disabled: '' }, 'Next →');
  backBtn.addEventListener('click', () => router.go('home'));
  footer.append(hint, backBtn, nextBtn);

  root.append(header, inputRow, playerList, footer);

  const players = [...initial];

  function refreshList() {
    playerList.innerHTML = '';
    for (const [i, name] of players.entries()) {
      const item   = el('div', { class: 'player-list-item' });
      const remove = el('button', { class: 'player-remove-btn' }, '×');
      remove.addEventListener('click', () => { players.splice(i, 1); refreshList(); });
      item.append(el('span', {}, name), remove);
      playerList.appendChild(item);
    }
    // Update hint and Next button state
    const need = 2 - players.length;
    if (need > 0) {
      hint.textContent = `Add ${need} more player${need !== 1 ? 's' : ''}`;
      nextBtn.setAttribute('disabled', '');
    } else {
      hint.textContent = `${players.length} players`;
      nextBtn.removeAttribute('disabled');
    }
  }

  function addPlayer() {
    const name = nameInput.value.trim();
    if (!name) return;
    players.push(name);
    nameInput.value = '';
    nameInput.focus();
    refreshList();
  }

  addBtn.addEventListener('click', addPlayer);
  nameInput.addEventListener('keydown', e => { if (e.key === 'Enter') addPlayer(); });
  nextBtn.addEventListener('click', () => {
    if (players.length >= 2) router.go('mapPicker', { mode: 'challenge', players: [...players] });
  });

  refreshList();
  nameInput.focus();
  return root;
}


// ── Game screen ───────────────────────────────────────────────────────────────

function renderGame({ mode = 'practice', region = 'europe', players = [] } = {}) {
  const root   = el('div', { class: 'game-screen' });
  const topBar = el('div', { class: 'top-bar' });

  // Score chip (practice) or player chips (challenge)
  let scoreChipEl = null;
  const playerChips = [];
  const showAnswersRef = { value: false };
  if (mode === 'practice') {
    scoreChipEl = el('div', { class: 'score-chip' });
    scoreChipEl.innerHTML = `<span class="correct">✓ 0</span><span class="wrong">✗ 0</span>`;
    const showAnswersBtn = el('button', { class: 'btn-show-answer' }, 'Show answers: OFF');
    showAnswersBtn.addEventListener('click', () => {
      showAnswersRef.value = !showAnswersRef.value;
      showAnswersBtn.textContent = showAnswersRef.value ? 'Show answers: ON' : 'Show answers: OFF';
      showAnswersBtn.classList.toggle('active', showAnswersRef.value);
    });
    topBar.append(scoreChipEl, showAnswersBtn);
  } else {
    for (const [i, name] of players.entries()) {
      const scoreSpan = el('span', { class: 'chip-score' }, '0');
      const chip = el('div', { class: `player-chip${i === 0 ? ' active' : ''}` },
        name, ' ', scoreSpan);
      topBar.append(chip);
      playerChips.push(chip);
    }
  }

  // Quit — behaviour updated once sessionId is known
  const gameState = { sessionId: null };
  const quitBtn = el('button', { class: 'btn-quit' }, 'Quit');
  quitBtn.addEventListener('click', () => {
    if (gameState.sessionId) router.go('summary', { mode, sessionId: gameState.sessionId });
    else router.go('home');
  });
  topBar.append(quitBtn);

  const mapArea = el('div', { class: 'map-area' });
  mapArea.style.cursor = 'grab';
  mapArea.appendChild(el('p', { class: 'map-load-msg' }, 'Loading map…'));

  const bottomBar  = el('div', { class: 'bottom-bar' });
  const guessInput = el('input', {
    class: 'guess-input', type: 'text',
    placeholder: 'Type country name and press Enter…',
    disabled: '', autocomplete: 'off', autocorrect: 'off',
    autocapitalize: 'off', spellcheck: 'false',
  });
  bottomBar.append(guessInput);
  root.append(topBar, mapArea, bottomBar);

  // ── Async: load SVG then start game ──────────────────────────────────────
  (async () => {
    try {
      const svgEl = parseSVG(await fetchSVG(region));
      svgEl.removeAttribute('width');
      svgEl.removeAttribute('height');
      mapArea.innerHTML = '';
      mapArea.appendChild(svgEl);
      _mapSvgEl = svgEl;
      new MapPanZoom(svgEl, mapArea);

      mapArea.addEventListener('pointerdown',  () => mapArea.style.cursor = 'grabbing');
      mapArea.addEventListener('pointerup',    () => mapArea.style.cursor = 'grab');
      mapArea.addEventListener('pointercancel',() => mapArea.style.cursor = 'grab');

      if (mode === 'practice') {
        await startPractice({ region, guessInput, scoreChipEl, topBar, showAnswersRef, mapArea, gameState });
      } else {
        await startChallenge({ region, players, playerChips, guessInput, mapArea, gameState });
      }

    } catch (e) {
      console.error(e);
      mapArea.innerHTML = `<p class="map-load-msg map-load-error">Failed to load map.</p>`;
    }
  })();

  return root;
}


// ── Practice game loop ────────────────────────────────────────────────────────

async function startPractice({ region, guessInput, scoreChipEl, topBar, showAnswersRef, mapArea, gameState }) {
  // Create session and fetch territories in parallel
  const [{ session_id }, territories] = await Promise.all([
    api.post('/sessions', {
      session_type: 'practice',
      map_region: region,
      device_type: detectDeviceType(),
    }),
    api.get(`/territories?region=${region}`),
  ]);

  gameState.sessionId = session_id;

  if (!territories.length) return;

  // ── Shuffle queue ─────────────────────────────────────────────────────────
  let queue    = shuffle([...territories]);
  let queueIdx = 0;
  let correct  = 0;
  let wrong    = 0;
  let history  = [];
  let busy     = false;

  function currentTerritory() { return queue[queueIdx]; }

  function advance() {
    queueIdx++;
    if (queueIdx >= queue.length) {
      // Reshuffle; avoid repeating last territory at front
      const lastId = queue[queue.length - 1].territory_id;
      shuffle(queue);
      if (queue.length > 1 && queue[0].territory_id === lastId) {
        [queue[0], queue[1]] = [queue[1], queue[0]];
      }
      queueIdx = 0;
    }
    highlightTerritory(currentTerritory().svg_path_id);
  }

  // ── Score chip: click to toggle history panel ─────────────────────────────
  scoreChipEl.addEventListener('click', () => toggleScorePanel(mapArea, history));

  // ── Start ─────────────────────────────────────────────────────────────────
  highlightTerritory(currentTerritory().svg_path_id);
  guessInput.disabled = false;
  guessInput.focus();

  // ── Guess handler ─────────────────────────────────────────────────────────
  guessInput.addEventListener('keydown', async e => {
    if (e.key !== 'Enter' || busy || !guessInput.value.trim()) return;

    busy = true;
    const territory  = currentTerritory();
    const isCorrect  = checkGuess(guessInput.value, territory);

    // Update local state immediately
    if (isCorrect) {
      correct++;
    } else {
      wrong++;
      if (showAnswersRef.value) {
        const banner = el('div', { class: 'correct-answer-banner' }, `→ ${territory.territory_name}`);
        topBar.appendChild(banner);
        setTimeout(() => banner.remove(), 2500);
      }
    }
    history.push({ territory, isCorrect });

    // Update score chip
    scoreChipEl.innerHTML =
      `<span class="correct">✓ ${correct}</span><span class="wrong">✗ ${wrong}</span>`;

    // Visual feedback
    showFeedback(mapArea, isCorrect);

    // Clear input right away so player can pre-type
    guessInput.value = '';

    // Fire-and-forget to DB — don't await so it doesn't block next territory
    api.post('/guesses', {
      session_id,
      player: 'solo',
      quiz_territory_id: territory.territory_id,
      guessed_territory_id: isCorrect ? territory.territory_id : null,
    }).catch(err => console.warn('Guess not saved:', err));

    // Advance to next territory after feedback animation
    setTimeout(() => {
      advance();
      guessInput.focus();
      busy = false;
    }, 800);
  });
}


// ── Challenge game loop ───────────────────────────────────────────────────────

async function startChallenge({ region, players, playerChips, guessInput, mapArea, gameState }) {
  const [{ session_id }, territories] = await Promise.all([
    api.post('/sessions', {
      session_type: 'challenge',
      map_region: region,
      device_type: detectDeviceType(),
    }),
    api.get(`/territories?region=${region}`),
  ]);

  gameState.sessionId = session_id;

  if (!territories.length) return;

  let queue      = shuffle([...territories]);
  let queueIdx   = 0;
  let currentIdx = 0;
  const scores   = new Array(players.length).fill(0);
  let busy       = false;

  function currentTerritory() { return queue[queueIdx]; }

  function updateRoster() {
    for (const [i, chip] of playerChips.entries()) {
      chip.classList.toggle('active', i === currentIdx);
      chip.querySelector('.chip-score').textContent = String(scores[i]);
    }
  }

  function advance() {
    queueIdx++;
    if (queueIdx >= queue.length) {
      const lastId = queue[queue.length - 1].territory_id;
      shuffle(queue);
      if (queue.length > 1 && queue[0].territory_id === lastId) {
        [queue[0], queue[1]] = [queue[1], queue[0]];
      }
      queueIdx = 0;
    }
    currentIdx = (currentIdx + 1) % players.length;
    updateRoster();
    highlightTerritory(currentTerritory().svg_path_id);
  }

  highlightTerritory(currentTerritory().svg_path_id);
  updateRoster();
  guessInput.disabled = false;
  guessInput.focus();

  guessInput.addEventListener('keydown', e => {
    if (e.key !== 'Enter' || busy || !guessInput.value.trim()) return;

    busy = true;
    const territory = currentTerritory();
    const isCorrect = checkGuess(guessInput.value, territory);

    if (isCorrect) scores[currentIdx]++;
    updateRoster();

    showFeedback(mapArea, isCorrect);
    guessInput.value = '';

    api.post('/guesses', {
      session_id,
      player: players[currentIdx],
      quiz_territory_id: territory.territory_id,
      guessed_territory_id: isCorrect ? territory.territory_id : null,
    }).catch(err => console.warn('Guess not saved:', err));

    setTimeout(() => {
      advance();
      guessInput.focus();
      busy = false;
    }, 800);
  });
}


// ── Summary ───────────────────────────────────────────────────────────────────

function renderSummary({ mode = 'practice', sessionId = null } = {}) {
  const root = el('div', { class: 'view-summary' });

  // Header placeholder while loading
  const hdr = el('div', { class: 'summary-header' });
  hdr.append(
    el('h2', {}, mode === 'practice' ? 'Practice Complete' : 'Game Over'),
    el('p',  { class: 'summary-sub' }, 'Loading results…'),
  );
  root.appendChild(hdr);

  (async () => {
    if (!sessionId) {
      hdr.querySelector('p').textContent = 'No session data available.';
      root.append(el('div', { class: 'summary-footer' },
        el('button', { class: 'btn btn-primary', onclick: () => router.go('home') }, 'Home')));
      return;
    }

    let data;
    try { data = await api.get(`/sessions/${sessionId}/summary`); }
    catch {
      hdr.querySelector('p').textContent = 'Failed to load results.';
      root.append(el('div', { class: 'summary-footer' },
        el('button', { class: 'btn btn-primary', onclick: () => router.go('home') }, 'Home')));
      return;
    }

    const total   = data.guesses.length;
    const correct = data.guesses.filter(g => g.is_correct).length;
    const wrong   = total - correct;

    hdr.querySelector('p').textContent =
      `${total} guess${total !== 1 ? 'es' : ''} · ${data.map_region.replace('_', ' ')}`;

    // ── Stats row ─────────────────────────────────────────────────────────
    const stats = el('div', { class: 'summary-stats' });

    const mkStat = (value, label, extra = '') => {
      const box = el('div', { class: `stat-box ${extra}` });
      box.innerHTML = `<div class="stat-value">${value}</div><div class="stat-label">${label}</div>`;
      return box;
    };
    stats.append(
      mkStat(correct, 'Correct',   'correct'),
      mkStat(wrong,   'Incorrect', 'wrong'),
      mkStat(total,   'Total'),
    );
    root.appendChild(stats);

    // ── Practice: missed countries list ──────────────────────────────────
    if (mode === 'practice') {
      // Collect unique missed territory names (preserve first-miss order)
      const seen   = new Set();
      const missed = [];
      for (const g of data.guesses) {
        if (!g.is_correct && !seen.has(g.quiz_territory_name)) {
          seen.add(g.quiz_territory_name);
          missed.push(g.quiz_territory_name);
        }
      }

      if (missed.length > 0) {
        const section = el('div', {});
        section.append(el('div', { class: 'summary-section-title' }, 'Missed Countries'));
        const list = el('div', { class: 'summary-missed-list' });
        for (const name of missed) {
          list.append(el('span', { class: 'missed-tag' }, name));
        }
        section.appendChild(list);
        root.appendChild(section);
      }
    }

    // ── Challenge: ranked leaderboard ────────────────────────────────────
    if (mode === 'challenge') {
      const scores = {};
      for (const g of data.guesses) {
        scores[g.player] = (scores[g.player] ?? 0) + (g.is_correct ? 1 : 0);
      }
      const ranked = Object.entries(scores).sort(([, a], [, b]) => b - a);

      const section = el('div', {});
      section.append(el('div', { class: 'summary-section-title' }, 'Final Scores'));
      const board = el('div', { class: 'leaderboard' });
      const medals = ['🥇', '🥈', '🥉'];
      for (const [i, [name, score]] of ranked.entries()) {
        const row = el('div', { class: `leaderboard-row${i === 0 ? ' first' : ''}` });
        row.append(
          el('span', { class: 'lb-rank'  }, medals[i] ?? `${i + 1}`),
          el('span', { class: 'lb-name'  }, name),
          el('span', { class: 'lb-score' }, String(score)),
        );
        board.appendChild(row);
      }
      section.appendChild(board);
      root.appendChild(section);
    }

    // ── Footer ────────────────────────────────────────────────────────────
    const footer = el('div', { class: 'summary-footer' });
    if (mode === 'challenge') {
      footer.append(
        el('button', { class: 'btn btn-secondary', onclick: () => router.go('home') }, 'Home'),
        el('button', { class: 'btn btn-primary',
          onclick: () => router.go('addPlayers') }, 'Play Again'),
      );
    } else {
      footer.append(
        el('button', { class: 'btn btn-primary', onclick: () => router.go('home') }, 'Home'),
      );
    }
    root.appendChild(footer);
  })();

  return root;
}


// ── Boot ──────────────────────────────────────────────────────────────────────

router.go('home');
