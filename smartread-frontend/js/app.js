/* ==========================================================================
   SmartRead AI · app.js
   Shared core: storage (try/catch everywhere), demo session, settings,
   toasts, speech playback, boot sequence and the readiness check.
   Exposes a single global namespace: window.SR
   ========================================================================== */
(function () {
  'use strict';

  const SR = (window.SR = window.SR || {});

  /* ---------- Constants ---------- */
  const STORAGE_KEYS = {
    settings: 'smartread.settings',
    session: 'smartread.session',
    remember: 'smartread.remember'
  };

  const DEFAULT_SETTINGS = Object.freeze({
    language: 'en-IN',
    voice: '',
    readingSpeed: 1,
    volume: 0.8,
    notifications: true,
    cameraId: '',
    textSize: 'md',
    highlightUncertain: true,
    reduceMotion: false
  });

  const LANGUAGES = Object.freeze({
    'en-IN': { name: 'English', native: 'English', fontClass: '', speechLang: 'en-IN' },
    'ml-IN': { name: 'Malayalam', native: 'മലയാളം', fontClass: 'lang-ml', speechLang: 'ml-IN' },
    'hi-IN': { name: 'Hindi', native: 'हिन्दी', fontClass: 'lang-hi', speechLang: 'hi-IN' }
  });

  const FLAGS = Object.freeze({ 'en-IN': 'EN', 'ml-IN': 'ML', 'hi-IN': 'HI' });

  /* ---------- Safe storage helpers ---------- */
  const storage = {
    get(key, fallback) {
      try {
        const raw = window.localStorage.getItem(key);
        if (raw === null) return fallback;
        return JSON.parse(raw);
      } catch (error) {
        return fallback;
      }
    },
    set(key, value) {
      try {
        window.localStorage.setItem(key, JSON.stringify(value));
        return true;
      } catch (error) {
        return false;
      }
    },
    remove(key) {
      try {
        window.localStorage.removeItem(key);
      } catch (error) { /* storage can be blocked; the demo keeps working in memory */ }
    },
    sessionGet(key, fallback) {
      try {
        const raw = window.sessionStorage.getItem(key);
        return raw === null ? fallback : JSON.parse(raw);
      } catch (error) {
        return fallback;
      }
    },
    sessionSet(key, value) {
      try {
        window.sessionStorage.setItem(key, JSON.stringify(value));
        return true;
      } catch (error) {
        return false;
      }
    },
    sessionRemove(key) {
      try { window.sessionStorage.removeItem(key); } catch (error) { /* ignore */ }
    }
  };

  /* ---------- Settings ---------- */
  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, Number(value)));
  }

  function normalizeSettings(raw) {
    const input = raw && typeof raw === 'object' ? raw : {};
    const merged = Object.assign({}, DEFAULT_SETTINGS, input);
    merged.language = LANGUAGES[merged.language] ? merged.language : DEFAULT_SETTINGS.language;
    merged.readingSpeed = [0.75, 1, 1.25, 1.5, 2].includes(Number(merged.readingSpeed))
      ? Number(merged.readingSpeed) : DEFAULT_SETTINGS.readingSpeed;
    merged.volume = clamp(isFinite(Number(merged.volume)) ? Number(merged.volume) : DEFAULT_SETTINGS.volume, 0, 1);
    merged.notifications = Boolean(merged.notifications);
    merged.highlightUncertain = Boolean(merged.highlightUncertain);
    merged.reduceMotion = Boolean(merged.reduceMotion);
    merged.textSize = ['sm', 'md', 'lg'].includes(merged.textSize) ? merged.textSize : 'md';
    merged.voice = typeof merged.voice === 'string' ? merged.voice : '';
    merged.cameraId = typeof merged.cameraId === 'string' ? merged.cameraId : '';
    return merged;
  }

  function getSettings() {
    return normalizeSettings(storage.get(STORAGE_KEYS.settings, {}));
  }

  function applySettings(settings) {
    const s = settings || getSettings();
    const root = document.documentElement;
    root.dataset.textSize = s.textSize;
    root.dataset.highlightUncertain = String(s.highlightUncertain);
    root.dataset.reduceMotion = String(s.reduceMotion);
    root.dataset.language = s.language;
    root.lang = s.language;
    return s;
  }

  function saveSettings(patch) {
    const next = normalizeSettings(Object.assign({}, getSettings(), patch || {}));
    storage.set(STORAGE_KEYS.settings, next);
    applySettings(next);
    return next;
  }

  function resetSettings() {
    storage.remove(STORAGE_KEYS.settings);
    return applySettings(normalizeSettings({}));
  }

  function prefersReducedMotion() {
    const s = getSettings();
    if (s.reduceMotion) return true;
    try {
      return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    } catch (error) {
      return false;
    }
  }

  /* ---------- Session (demo only) ---------- */
  function getSession() {
    const session = storage.get(STORAGE_KEYS.session, null);
    if (!session || typeof session !== 'object' || !session.name) return null;
    return session;
  }

  function saveSession(session) {
    const safe = Object.assign({ createdAt: new Date().toISOString() }, session);
    storage.set(STORAGE_KEYS.session, safe);
    return safe;
  }

  function clearSession() {
    storage.remove(STORAGE_KEYS.session);
  }

  const ALLOWED_NEXT = ['readiness.html', 'dashboard.html', 'live-reading.html', 'about.html', 'faq.html', 'settings.html'];

  function safeNextPage() {
    try {
      const params = new URLSearchParams(window.location.search);
      const next = params.get('next') || '';
      return ALLOWED_NEXT.includes(next) ? next : '';
    } catch (error) {
      return '';
    }
  }

  function requireSession() {
    if (getSession()) return true;
    const current = window.location.pathname.split('/').pop() || 'dashboard.html';
    const next = ALLOWED_NEXT.includes(current) ? current : '';
    const query = next ? `?next=${encodeURIComponent(next)}&reason=auth` : '?reason=auth';
    window.location.replace(`login.html${query}`);
    return false;
  }

  /* ---------- Small utilities ---------- */
  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function countWords(text) {
    const trimmed = String(text || '').trim();
    if (!trimmed) return 0;
    return trimmed.split(/\s+/).filter(Boolean).length;
  }

  function estimateDuration(text, rate) {
    const words = countWords(text);
    const speed = clamp(rate || 1, 0.5, 3);
    return Math.max(3, Math.round((words / (150 * speed)) * 60));
  }

  function formatDuration(seconds) {
    const total = Math.max(0, Math.round(Number(seconds) || 0));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${m}:${String(s).padStart(2, '0')}`;
  }

  function titleFromText(text, maxLength) {
    const limit = maxLength || 56;
    const clean = String(text || '').replace(/\s+/g, ' ').trim();
    if (!clean) return 'Untitled text';
    if (clean.length <= limit) return clean;
    return `${clean.slice(0, limit).trim()}…`;
  }

  function formatBytes(bytes) {
    const n = Number(bytes) || 0;
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    return `${(n / (1024 * 1024)).toFixed(2)} MB`;
  }

  function debounce(fn, wait) {
    let timer = null;
    return function debounced() {
      const args = arguments;
      const context = this;
      window.clearTimeout(timer);
      timer = window.setTimeout(() => fn.apply(context, args), wait || 150);
    };
  }

  function uid(prefix) {
    return `${prefix || 'id'}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
  }

  function languageName(code) {
    return (LANGUAGES[code] || LANGUAGES['en-IN']).name;
  }

  function refreshIcons(root) {
    if (!window.lucide || typeof window.lucide.createIcons !== 'function') return;
    try {
      window.lucide.createIcons({
        root: root || document,
        attrs: { 'stroke-width': 1.8, 'aria-hidden': 'true' }
      });
    } catch (error) {
      try { window.lucide.createIcons(); } catch (e) { /* icons are decorative; ignore */ }
    }
  }

  /* ---------- Toasts ---------- */
  const TOAST_ICONS = { success: 'circle-check', error: 'circle-x', warning: 'triangle-alert', info: 'info' };

  function getToastRegion() {
    let region = document.getElementById('toastRegion');
    if (!region) {
      region = document.createElement('div');
      region.id = 'toastRegion';
      region.className = 'toast-region';
      region.setAttribute('aria-live', 'polite');
      region.setAttribute('aria-atomic', 'false');
      document.body.appendChild(region);
    }
    return region;
  }

  function dismissToast(node) {
    if (!node || !node.parentNode) return;
    node.classList.add('is-leaving');
    window.setTimeout(() => { if (node.parentNode) node.parentNode.removeChild(node); }, 220);
  }

  /**
   * Show a toast. Non-error toasts respect the "Notifications" setting unless
   * options.force is true (used for direct replies to a user action).
   */
  function toast(message, type, options) {
    const opts = options || {};
    const kind = type || 'info';
    if (!opts.force && kind !== 'error') {
      const settings = getSettings();
      if (!settings.notifications && !opts.always) return null;
    }
    if (!document.body) return null;

    const region = getToastRegion();
    while (region.children.length >= 4) region.removeChild(region.firstElementChild);

    const node = document.createElement('div');
    node.className = `toast toast--${kind}`;
    node.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    node.innerHTML =
      `<span class="toast__icon"><i data-lucide="${TOAST_ICONS[kind] || TOAST_ICONS.info}"></i></span>` +
      `<div class="toast__body"></div>` +
      `<button type="button" class="toast__close" aria-label="Dismiss notification"><i data-lucide="x"></i></button>`;
    node.querySelector('.toast__body').textContent = message;
    region.appendChild(node);
    refreshIcons(node);

    let timer = window.setTimeout(() => dismissToast(node), kind === 'error' ? 6500 : 4200);
    const hold = () => window.clearTimeout(timer);
    const release = () => { timer = window.setTimeout(() => dismissToast(node), 1800); };
    node.addEventListener('mouseenter', hold);
    node.addEventListener('mouseleave', release);
    node.addEventListener('focusin', hold);
    node.addEventListener('focusout', release);
    node.querySelector('.toast__close').addEventListener('click', () => {
      window.clearTimeout(timer);
      dismissToast(node);
    });
    return node;
  }

  /* ---------- Range input visual fill ---------- */
  function syncRangeFill(input) {
    if (!input) return;
    const min = Number(input.min || 0);
    const max = Number(input.max || 100);
    const value = Number(input.value || 0);
    const percent = max === min ? 0 : ((value - min) / (max - min)) * 100;
    input.style.setProperty('--range-fill', `${clamp(percent, 0, 100)}%`);
  }

  function initRanges(root) {
    (root || document).querySelectorAll('input[type="range"]').forEach((input) => {
      syncRangeFill(input);
      if (input.dataset.rangeBound === 'true') return;
      input.dataset.rangeBound = 'true';
      input.addEventListener('input', () => syncRangeFill(input));
    });
  }

  /* ---------- Web Speech API helpers ---------- */
  function getSynth() {
    try {
      return ('speechSynthesis' in window) ? window.speechSynthesis : null;
    } catch (error) {
      return null;
    }
  }

  function speechAvailable() {
    return Boolean(getSynth() && typeof window.SpeechSynthesisUtterance !== 'undefined');
  }

  function getVoices() {
    const synth = getSynth();
    if (!synth) return [];
    try { return Array.from(synth.getVoices() || []); } catch (error) { return []; }
  }

  function normalizeLang(lang) {
    return String(lang || '').toLowerCase().replace('_', '-');
  }

  /** Voice name/URI first, then best match for the language prefix. */
  function findVoice(voiceName, lang) {
    const voices = getVoices();
    if (voiceName) {
      const exact = voices.find((v) => v.name === voiceName || v.voiceURI === voiceName);
      if (exact) return exact;
    }
    const base = normalizeLang(lang).split('-')[0];
    if (!base) return null;
    return voices.find((v) => normalizeLang(v.lang).split('-')[0] === base) || null;
  }

  function cancelSpeech() {
    const synth = getSynth();
    if (!synth) return;
    try { synth.cancel(); } catch (error) { /* ignore */ }
  }

  /**
   * Speech player used by the dashboard and Live Reading.
   * Uses the Web Speech API when a usable voice exists. Otherwise it runs a
   * clearly-reported simulated timing fallback and calls onFallback(true).
   */
  function createSpeechPlayer(handlers) {
    const cb = handlers || {};
    let state = 'idle';
    let text = '';
    let options = { lang: 'en-IN', voiceName: '', rate: 1, volume: 0.8 };
    let duration = 0;
    let accumulated = 0;
    let segmentStart = 0;
    let timerId = null;
    let token = 0;
    let fallback = false;

    function emitState(next) {
      state = next;
      if (typeof cb.onStateChange === 'function') cb.onStateChange(next);
    }

    function emitProgress(percent, elapsed) {
      if (typeof cb.onProgress === 'function') {
        cb.onProgress({ percent, elapsed, duration });
      }
    }

    function stopTimer() {
      if (timerId !== null) {
        window.clearInterval(timerId);
        timerId = null;
      }
    }

    function cancelUtterance() {
      token += 1;
      cancelSpeech();
    }

    function currentElapsed() {
      if (state === 'playing') return accumulated + (performance.now() - segmentStart);
      return accumulated;
    }

    function finish(fromSpeech) {
      if (state !== 'playing') return;
      stopTimer();
      token += 1;
      accumulated = duration * 1000;
      if (!fromSpeech) cancelSpeech();
      emitProgress(100, duration);
      emitState('ended');
      if (typeof cb.onEnd === 'function') cb.onEnd({ simulated: fallback });
    }

    function tick() {
      if (state !== 'playing') return;
      const elapsedMs = Math.min(currentElapsed(), duration * 1000);
      const percent = duration > 0 ? (elapsedMs / (duration * 1000)) * 100 : 0;
      emitProgress(Math.min(99, percent), elapsedMs / 1000);
      if (elapsedMs >= duration * 1000) finish(false);
    }

    function startTimer() {
      stopTimer();
      timerId = window.setInterval(tick, 100);
    }

    function speakNow() {
      const synth = getSynth();
      if (!synth || typeof window.SpeechSynthesisUtterance === 'undefined') {
        fallback = true;
        if (typeof cb.onFallback === 'function') cb.onFallback(true);
        return;
      }
      const voices = getVoices();
      const voice = findVoice(options.voiceName, options.lang);
      const base = normalizeLang(options.lang).split('-')[0];
      // Use real speech only when a matching voice exists, or when the browser
      // reports no voices yet and English can use the default system voice.
      const canSpeak = Boolean(voice) || (base === 'en' && voices.length === 0);
      fallback = !canSpeak;
      if (typeof cb.onFallback === 'function') cb.onFallback(fallback);
      if (!canSpeak) return;

      const myToken = token;
      window.setTimeout(() => {
        if (myToken !== token || state !== 'playing') return;
        try {
          synth.cancel();
          const utterance = new window.SpeechSynthesisUtterance(text);
          utterance.lang = options.lang;
          if (voice) utterance.voice = voice;
          utterance.rate = clamp(options.rate, 0.5, 2);
          utterance.volume = clamp(options.volume, 0, 1);
          utterance.onend = () => { if (myToken === token && state === 'playing') finish(true); };
          utterance.onerror = () => {
            // A real error (for example "not-allowed") switches to the simulated timer.
            if (myToken === token && state === 'playing') {
              fallback = true;
              if (typeof cb.onFallback === 'function') cb.onFallback(true);
            }
          };
          synth.speak(utterance);
        } catch (error) {
          fallback = true;
          if (typeof cb.onFallback === 'function') cb.onFallback(true);
        }
      }, 40);
    }

    const player = {
      load(newText, opts) {
        stopTimer();
        cancelUtterance();
        text = String(newText || '');
        fallback = false;
        accumulated = 0;
        const o = opts || {};
        options = {
          lang: o.lang || options.lang,
          voiceName: typeof o.voiceName === 'string' ? o.voiceName : options.voiceName,
          rate: clamp(o.rate || options.rate || 1, 0.5, 2),
          volume: clamp(typeof o.volume === 'number' ? o.volume : options.volume, 0, 1)
        };
        duration = estimateDuration(text, options.rate);
        emitProgress(0, 0);
        emitState(text ? 'loaded' : 'idle');
        return duration;
      },
      play() {
        if (!text) return false;
        if (state === 'playing') return true;
        if (state === 'paused') return player.resume();
        cancelUtterance();
        accumulated = 0;
        segmentStart = performance.now();
        emitState('playing');
        speakNow();
        startTimer();
        emitProgress(0, 0);
        return true;
      },
      pause() {
        if (state !== 'playing') return;
        accumulated += performance.now() - segmentStart;
        stopTimer();
        const synth = getSynth();
        if (synth) { try { synth.pause(); } catch (error) { /* ignore */ } }
        emitState('paused');
        if (duration > 0) emitProgress((accumulated / (duration * 1000)) * 100, accumulated / 1000);
      },
      resume() {
        if (state !== 'paused') return false;
        segmentStart = performance.now();
        const synth = getSynth();
        if (synth) { try { synth.resume(); } catch (error) { /* ignore */ } }
        emitState('playing');
        startTimer();
        return true;
      },
      stop() {
        stopTimer();
        cancelUtterance();
        accumulated = 0;
        emitProgress(0, 0);
        if (text) emitState('stopped');
        return true;
      },
      setRate(rate) {
        options.rate = clamp(rate, 0.5, 2);
        if (state === 'loaded' || state === 'stopped' || state === 'ended') {
          duration = estimateDuration(text, options.rate);
          accumulated = 0;
          emitProgress(0, 0);
        }
        return options.rate;
      },
      setVolume(volume) {
        options.volume = clamp(volume, 0, 1);
        return options.volume;
      },
      getState() { return state; },
      getFallback() { return fallback; },
      getDuration() { return duration; },
      getOptions() { return Object.assign({}, options); },
      getProgress() { return { percent: duration ? clamp((currentElapsed() / (duration * 1000)) * 100, 0, 100) : 0, elapsed: currentElapsed() / 1000, duration }; },
      destroy() { stopTimer(); cancelUtterance(); text = ''; }
    };

    return player;
  }

  /* ---------- Boot sequence (index.html) ---------- */
  function initBoot() {
    const msgEl = document.getElementById('bootMessage');
    const barEl = document.getElementById('bootBar');
    const pctEl = document.getElementById('bootPercent');
    const stepEl = document.getElementById('bootStep');
    if (!msgEl || !barEl || !pctEl) return;

    const steps = [
      { message: 'Initializing application.', progress: 18, at: 0 },
      { message: 'Loading interface assets.', progress: 44, at: 330 },
      { message: 'Preparing reading environment.', progress: 76, at: 660 },
      { message: 'Application ready.', progress: 100, at: 990 }
    ];

    // Total boot time stays under 1.5s, including the redirect.
    steps.forEach((step, index) => {
      window.setTimeout(() => {
        msgEl.textContent = step.message;
        barEl.style.width = `${step.progress}%`;
        pctEl.textContent = `${step.progress}%`;
        if (stepEl) stepEl.textContent = `Step ${Math.min(index + 1, 4)} of 4`;
        barEl.parentElement.setAttribute('aria-valuenow', String(step.progress));
      }, step.at);
    });

    window.setTimeout(() => {
      window.location.replace('login.html');
    }, 1320);
  }

  /* ---------- System readiness (readiness.html) ---------- */
  function initReadiness() {
    const grid = document.getElementById('checkGrid');
    if (!grid) return;

    const bar = document.getElementById('overallBar');
    const percentEl = document.getElementById('overallPercent');
    const statusEl = document.getElementById('overallStatus');
    const progressEl = document.getElementById('overallProgress');
    const retryBtn = document.getElementById('retryBtn');
    const continueBtn = document.getElementById('continueBtn');
    const messageEl = document.getElementById('readinessMessage');

    function cameraCheck() {
      const api = Boolean(navigator.mediaDevices && typeof navigator.mediaDevices.getUserMedia === 'function');
      if (api) {
        return {
          status: 'success', label: 'Available',
          result: 'Camera API is available in this browser. Access is requested later in Live Reading.'
        };
      }
      return {
        status: 'failure', label: 'Not available',
        result: 'getUserMedia is not available. Live Reading will use the simulated page preview.'
      };
    }

    function speechCheck() {
      if (speechAvailable()) {
        return {
          status: 'success', label: 'Available',
          result: 'Web Speech API is available. Voice quality depends on the voices installed on this device.'
        };
      }
      return {
        status: 'warning', label: 'Limited',
        result: 'No speech API found. Audio controls will use a simulated timer instead of real speech.'
      };
    }

    // Only camera and speech use browser feature detection. All other results
    // are simulated demo data and are labelled as such in each card.
    const checks = [
      {
        id: 'camera', name: 'Camera', icon: 'camera', tag: 'Browser check', delay: 60, duration: 640,
        desc: 'Checks whether this browser can ask for camera access.',
        run: cameraCheck
      },
      {
        id: 'ocr', name: 'OCR engine', icon: 'scan-text', tag: 'Simulated', delay: 200, duration: 680,
        desc: 'Recognizes printed text from a captured page.',
        run: () => ({ status: 'success', label: 'Ready', result: 'Simulated OCR engine is ready. Demo pages are used for text results.' })
      },
      {
        id: 'malayalam', name: 'Malayalam', icon: 'languages', tag: 'Simulated', delay: 340, duration: 660,
        desc: 'Reads Malayalam pages with the Noto Sans Malayalam typeface.',
        run: () => ({ status: 'success', label: 'Ready', result: 'Malayalam demo profile is ready. A system Malayalam voice is checked in Live Reading.' })
      },
      {
        id: 'english', name: 'English', icon: 'type', tag: 'Simulated', delay: 480, duration: 640,
        desc: 'Reads English pages with the default Latin typeface.',
        run: () => ({ status: 'success', label: 'Ready', result: 'English demo profile is ready. Audio depends on installed browser voices.' })
      },
      {
        id: 'hindi', name: 'Hindi', icon: 'languages', tag: 'Simulated', delay: 620, duration: 680,
        desc: 'Reads Hindi pages with the Noto Sans Devanagari typeface.',
        run: () => ({ status: 'warning', label: 'Ready with note', result: 'Hindi demo data is ready. A Hindi system voice may not be installed on this device.' })
      },
      {
        id: 'speech', name: 'Text-to-speech', icon: 'volume-2', tag: 'Browser check', delay: 760, duration: 660,
        desc: 'Turns recognized text into spoken audio.',
        run: speechCheck
      }
    ];

    const STATE_ICON = { success: 'circle-check', warning: 'triangle-alert', failure: 'circle-x' };
    let runId = 0;
    let finished = 0;
    let results = [];

    function cardMarkup(check) {
      return (
        `<article class="card check-card is-running" data-check="${check.id}" aria-labelledby="check-${check.id}-name">` +
          `<div class="check-card__top">` +
            `<span class="check-card__icon"><i data-lucide="${check.icon}"></i></span>` +
            `<span class="badge badge--outline">${escapeHtml(check.tag)}</span>` +
          `</div>` +
          `<div>` +
            `<h2 class="check-card__name" id="check-${check.id}-name">${escapeHtml(check.name)}</h2>` +
            `<p class="check-card__desc">${escapeHtml(check.desc)}</p>` +
          `</div>` +
          `<div class="check-card__foot">` +
            `<div class="check-state" data-state="running" role="status"><span class="spinner"></span><span class="check-state__label">Checking…</span></div>` +
            `<p class="check-result">Running simulated check…</p>` +
          `</div>` +
        `</article>`
      );
    }

    function build() {
      grid.innerHTML = checks.map(cardMarkup).join('');
      refreshIcons(grid);
    }

    function setOverall(doneCount, allDone) {
      const percent = Math.round((doneCount / checks.length) * 100);
      bar.style.width = `${percent}%`;
      percentEl.textContent = `${percent}%`;
      if (progressEl) progressEl.setAttribute('aria-valuenow', String(percent));
      if (!allDone) {
        statusEl.textContent = `Running checks… ${doneCount} of ${checks.length} complete.`;
      } else {
        const warnings = results.filter((r) => r.status === 'warning').length;
        const failures = results.filter((r) => r.status === 'failure').length;
        if (failures > 0) {
          statusEl.textContent = `Complete with ${failures} issue${failures === 1 ? '' : 's'}${warnings ? ` and ${warnings} warning${warnings === 1 ? '' : 's'}` : ''}. Live Reading falls back to the simulated preview.`;
        } else if (warnings > 0) {
          statusEl.textContent = `Complete with ${warnings} note${warnings === 1 ? '' : 's'}. You can continue to the dashboard.`;
        } else {
          statusEl.textContent = 'All checks complete. You can continue to the dashboard.';
        }
      }
    }

    function runChecks() {
      runId += 1;
      const myRun = runId;
      finished = 0;
      results = [];
      build();
      setOverall(0, false);
      if (retryBtn) { retryBtn.disabled = true; retryBtn.classList.add('is-loading'); }
      if (continueBtn) continueBtn.disabled = true;
      if (messageEl) messageEl.textContent = '';

      checks.forEach((check) => {
        window.setTimeout(() => {
          if (myRun !== runId) return;
          window.setTimeout(() => {
            if (myRun !== runId) return;
            let outcome;
            try {
              outcome = check.run();
            } catch (error) {
              outcome = { status: 'failure', label: 'Check failed', result: 'This check could not run in the current browser.' };
            }
            const card = grid.querySelector(`[data-check="${check.id}"]`);
            if (!card) return;
            card.classList.remove('is-running');
            card.classList.add(`is-${outcome.status}`);
            const stateEl = card.querySelector('.check-state');
            stateEl.dataset.state = outcome.status;
            stateEl.innerHTML = `<i data-lucide="${STATE_ICON[outcome.status]}"></i><span class="check-state__label">${escapeHtml(outcome.label)}</span>`;
            card.querySelector('.check-result').textContent = outcome.result;
            refreshIcons(card);

            finished += 1;
            results.push(outcome);
            const allDone = finished === checks.length;
            setOverall(finished, allDone);
            if (allDone) {
              if (retryBtn) { retryBtn.disabled = false; retryBtn.classList.remove('is-loading'); }
              if (continueBtn) continueBtn.disabled = false;
              if (messageEl) {
                const issues = results.filter((r) => r.status !== 'success').length;
                messageEl.textContent = issues
                  ? 'Some checks need attention. You can still continue; the demo labels any fallback.'
                  : 'Everything is ready. Continue to the dashboard to start reading.';
              }
            }
          }, check.duration);
        }, check.delay);
      });
    }

    if (retryBtn) retryBtn.addEventListener('click', runChecks);
    if (continueBtn) continueBtn.addEventListener('click', () => { window.location.href = 'dashboard.html'; });

    runChecks();
  }

  /* ---------- Exports ---------- */
  Object.assign(SR, {
    STORAGE_KEYS, DEFAULT_SETTINGS, LANGUAGES, FLAGS,
    storage,
    clamp, escapeHtml, countWords, estimateDuration, formatDuration, titleFromText, formatBytes, debounce, uid,
    languageName,
    getSettings, saveSettings, resetSettings, applySettings, prefersReducedMotion,
    getSession, saveSession, clearSession, safeNextPage, requireSession,
    refreshIcons, toast, dismissToast,
    syncRangeFill, initRanges,
    initBoot, initReadiness
  });

  SR.speech = {
    available: speechAvailable,
    getVoices,
    findVoice,
    cancelAll: cancelSpeech,
    normalizeLang,
    createPlayer: createSpeechPlayer
  };

  /* Apply display preferences as early as possible. */
  applySettings();

  document.addEventListener('DOMContentLoaded', () => {
    refreshIcons();
    initRanges();

    const page = document.body.dataset.page;
    if (page === 'boot') initBoot();
    if (page === 'readiness') initReadiness();

    // Some browsers fill the voice list asynchronously.
    const synth = getSynth();
    if (synth && typeof synth.addEventListener === 'function') {
      synth.addEventListener('voiceschanged', () => {
        document.dispatchEvent(new CustomEvent('sr:voiceschanged'));
      });
    }

    window.addEventListener('pagehide', cancelSpeech);
    window.addEventListener('beforeunload', cancelSpeech);
  });
})();
