/* ==========================================================================
   SmartRead AI · settings.js
   Working controls for language, voice, reading speed, volume,
   notifications, camera, display preferences and a voice preview.
   Everything is saved to localStorage (through SR.saveSettings, in try/catch).
   ========================================================================== */
(function () {
  'use strict';

  const SR = window.SR;
  if (!SR) return;

  const VOICE_SAMPLE = {
    'en-IN': 'This is how your reading voice will sound in SmartRead AI. Clear, calm and easy to follow.',
    'ml-IN': 'സ്മാർട്ട്റീഡ് AI-യിൽ നിങ്ങളുടെ വായനാ ശബ്ദം ഇങ്ങനെയായിരിക്കും. വ്യക്തവും ശാന്തവുമായ വായന.',
    'hi-IN': 'स्मार्टरीड AI में आपकी पढ़ने की आवाज़ ऐसी होगी। साफ़, शांत और आसान।'
  };

  function initSettings() {
    if (document.body.dataset.page !== 'settings') return;

    const $ = (id) => document.getElementById(id);
    const languageSelect = $('languageSelect');
    const voiceSelect = $('voiceSelect');
    const voiceHint = $('voiceHint');
    const speedSelect = $('speedSelect');
    const volumeRange = $('volumeRange');
    const volumeValue = $('volumeValue');
    const notificationsToggle = $('notificationsToggle');
    const cameraSelect = $('cameraSelect');
    const cameraHint = $('cameraHint');
    const refreshCamerasBtn = $('refreshCamerasBtn');
    const textSizeInputs = Array.from(document.querySelectorAll('input[name="textSize"]'));
    const highlightToggle = $('highlightToggle');
    const reduceMotionToggle = $('reduceMotionToggle');
    const savedIndicator = $('savedIndicator');
    const resetBtn = $('resetSettingsBtn');
    const previewText = $('previewVoiceText');
    const previewStatus = $('previewStatus');
    const previewBtn = $('previewVoiceBtn');

    let settings = SR.getSettings();
    let savedTimer = null;

    function showSaved(message) {
      if (savedIndicator) {
        const label = savedIndicator.querySelector('span');
        if (label) label.textContent = message || 'Saved';
        savedIndicator.classList.add('is-visible');
      }
      if (savedTimer !== null) window.clearTimeout(savedTimer);
      savedTimer = window.setTimeout(() => {
        if (savedIndicator) savedIndicator.classList.remove('is-visible');
        savedTimer = null;
      }, 2200);
    }

    function commit(patch, message) {
      settings = SR.saveSettings(patch);
      showSaved(message || 'Saved');
      return settings;
    }

    /* ---------- Preview player ---------- */
    const previewPlayer = SR.speech.createPlayer({
      onStateChange: (state) => {
        if (!previewBtn) return;
        if (state === 'playing') {
          previewBtn.dataset.playing = 'true';
          previewBtn.innerHTML = '<i data-lucide="square"></i><span>Stop preview</span>';
          if (previewStatus && !previewPlayer.getFallback()) {
            previewStatus.textContent = `Playing a preview in ${SR.languageName(settings.language)} at ${settings.readingSpeed}× speed.`;
          }
        } else if (['ended', 'stopped', 'loaded', 'idle'].includes(state)) {
          previewBtn.dataset.playing = 'false';
          previewBtn.innerHTML = '<i data-lucide="play"></i><span>Preview voice</span>';
          if (state === 'ended' && previewStatus) previewStatus.textContent = 'Preview finished.';
        }
        SR.refreshIcons(previewBtn);
      },
      onFallback: (simulated) => {
        if (!simulated) return;
        if (previewStatus) previewStatus.textContent = 'No matching voice was found. The preview uses simulated timing instead of real speech.';
        SR.toast(`No ${SR.languageName(settings.language)} voice is installed on this device. The preview uses simulated timing.`, 'warning', { force: true });
      }
    });

    function stopPreview(resetStatus) {
      if (previewPlayer.getState() !== 'idle') previewPlayer.stop();
      if (previewBtn) previewBtn.dataset.playing = 'false';
      if (previewStatus && resetStatus) previewStatus.textContent = 'Preview updated. Press “Preview voice” to hear the new settings.';
    }

    function updatePreviewText() {
      if (!previewText) return;
      const lang = SR.LANGUAGES[settings.language] || SR.LANGUAGES['en-IN'];
      previewText.textContent = VOICE_SAMPLE[settings.language] || VOICE_SAMPLE['en-IN'];
      previewText.className = `preview-voice__text ${lang.fontClass}`.trim();
      previewText.setAttribute('lang', lang.speechLang);
    }

    /* ---------- Voices (filtered by the selected language) ---------- */
    function populateVoices() {
      if (!voiceSelect) return;
      const base = SR.speech.normalizeLang(settings.language).split('-')[0];
      const voices = SR.speech.getVoices()
        .filter((voice) => SR.speech.normalizeLang(voice.lang).split('-')[0] === base)
        .sort((a, b) => (a.name || '').localeCompare(b.name || ''));

      const current = settings.voice;
      voiceSelect.innerHTML = '';
      const defaultOption = document.createElement('option');
      defaultOption.value = '';
      defaultOption.textContent = voices.length ? 'System default (match language)' : 'System default (no matching voice)';
      voiceSelect.appendChild(defaultOption);
      voices.forEach((voice) => {
        const option = document.createElement('option');
        option.value = voice.name;
        option.textContent = `${voice.name} (${voice.lang})`;
        voiceSelect.appendChild(option);
      });

      const available = voices.some((voice) => voice.name === current || voice.voiceURI === current);
      if (current && available) {
        voiceSelect.value = current;
      } else {
        voiceSelect.value = '';
        if (current) {
          // Saved voice belongs to another language or is no longer installed.
          settings = SR.saveSettings({ voice: '' });
        }
      }
      voiceSelect.disabled = voices.length === 0;
      if (voiceHint) {
        const name = SR.languageName(settings.language);
        voiceHint.textContent = voices.length
          ? `${voices.length} installed ${name} voice${voices.length === 1 ? '' : 's'} found. If none sound right, choose the system default. Live Reading uses simulated timing when no matching voice exists.`
          : `No ${name} voice is installed in this browser. Live Reading will use simulated timing instead of real speech.`;
      }
    }

    if (voiceSelect) {
      voiceSelect.addEventListener('change', () => {
        commit({ voice: voiceSelect.value }, 'Voice saved');
        stopPreview(true);
      });
    }
    document.addEventListener('sr:voiceschanged', () => {
      populateVoices();
    });

    /* ---------- Cameras ---------- */
    async function populateCameras(announce) {
      if (!cameraSelect) return;
      let devices = [];
      try {
        if (navigator.mediaDevices && typeof navigator.mediaDevices.enumerateDevices === 'function') {
          devices = (await navigator.mediaDevices.enumerateDevices()).filter((device) => device.kind === 'videoinput');
        }
      } catch (error) {
        devices = [];
      }

      cameraSelect.innerHTML = '';
      const defaultOption = document.createElement('option');
      defaultOption.value = '';
      defaultOption.textContent = 'Default camera (automatic)';
      cameraSelect.appendChild(defaultOption);
      devices.forEach((device, index) => {
        const option = document.createElement('option');
        option.value = device.deviceId || '';
        const label = device.label || `Camera ${index + 1} (name appears after camera permission)`;
        option.textContent = label;
        cameraSelect.appendChild(option);
      });

      const exists = devices.some((device) => device.deviceId === settings.cameraId);
      if (settings.cameraId && exists) cameraSelect.value = settings.cameraId;
      else {
        cameraSelect.value = '';
        if (settings.cameraId) settings = SR.saveSettings({ cameraId: '' });
      }
      cameraSelect.disabled = devices.length === 0;
      if (cameraHint) {
        cameraHint.textContent = devices.length
          ? 'Camera names may be hidden until you allow camera access in Live Reading. The default camera uses the rear camera when available.'
          : 'No camera list is available here. Live Reading uses the default camera, or the simulated page preview if access fails.';
      }
      if (announce) SR.toast('Camera list refreshed.', 'info', { force: true });
    }

    if (cameraSelect) {
      cameraSelect.addEventListener('change', () => {
        commit({ cameraId: cameraSelect.value }, 'Camera saved');
      });
    }
    if (refreshCamerasBtn) refreshCamerasBtn.addEventListener('click', () => populateCameras(true));

    /* ---------- Language ---------- */
    if (languageSelect) {
      languageSelect.addEventListener('change', () => {
        const previous = settings.voice;
        settings = SR.saveSettings({ language: languageSelect.value, voice: '' });
        if (previous) SR.toast('Language changed. The voice was reset to the system default for the new language.', 'info', { force: true });
        populateVoices();
        updatePreviewText();
        stopPreview(true);
        showSaved('Language saved');
      });
    }

    /* ---------- Speed, volume, notifications ---------- */
    if (speedSelect) {
      speedSelect.addEventListener('change', () => {
        commit({ readingSpeed: parseFloat(speedSelect.value) || 1 }, 'Speed saved');
        stopPreview(true);
      });
    }

    if (volumeRange) {
      volumeRange.addEventListener('input', () => {
        const volume = SR.clamp(Number(volumeRange.value) / 100, 0, 1);
        if (volumeValue) volumeValue.textContent = `${Math.round(volume * 100)}%`;
        settings = SR.saveSettings({ volume });
        previewPlayer.setVolume(volume);
        showSaved('Volume saved');
      });
      volumeRange.addEventListener('change', () => stopPreview(true));
    }

    if (notificationsToggle) {
      notificationsToggle.addEventListener('change', () => {
        commit({ notifications: notificationsToggle.checked }, notificationsToggle.checked ? 'Notifications on' : 'Notifications off');
      });
    }

    /* ---------- Display preferences ---------- */
    textSizeInputs.forEach((input) => {
      input.addEventListener('change', () => {
        if (!input.checked) return;
        commit({ textSize: input.value }, 'Text size saved');
      });
    });

    if (highlightToggle) {
      highlightToggle.addEventListener('change', () => {
        commit({ highlightUncertain: highlightToggle.checked }, 'Highlight setting saved');
      });
    }

    if (reduceMotionToggle) {
      reduceMotionToggle.addEventListener('change', () => {
        commit({ reduceMotion: reduceMotionToggle.checked }, 'Motion setting saved');
      });
    }

    /* ---------- Sync UI from current settings ---------- */
    function syncControls() {
      settings = SR.getSettings();
      if (languageSelect) languageSelect.value = settings.language;
      if (speedSelect) speedSelect.value = String(settings.readingSpeed);
      if (volumeRange) volumeRange.value = String(Math.round(settings.volume * 100));
      if (volumeValue) volumeValue.textContent = `${Math.round(settings.volume * 100)}%`;
      SR.syncRangeFill(volumeRange);
      if (notificationsToggle) notificationsToggle.checked = settings.notifications;
      textSizeInputs.forEach((input) => { input.checked = input.value === settings.textSize; });
      if (highlightToggle) highlightToggle.checked = settings.highlightUncertain;
      if (reduceMotionToggle) reduceMotionToggle.checked = settings.reduceMotion;
      updatePreviewText();
      populateVoices();
    }

    /* ---------- Preview button ---------- */
    if (previewBtn) {
      previewBtn.addEventListener('click', () => {
        if (previewPlayer.getState() === 'playing') {
          previewPlayer.stop();
          if (previewStatus) previewStatus.textContent = 'Preview stopped.';
          return;
        }
        settings = SR.getSettings();
        const lang = SR.LANGUAGES[settings.language] || SR.LANGUAGES['en-IN'];
        previewPlayer.load(VOICE_SAMPLE[settings.language] || VOICE_SAMPLE['en-IN'], {
          lang: lang.speechLang,
          voiceName: settings.voice,
          rate: settings.readingSpeed,
          volume: settings.volume
        });
        if (previewStatus) {
          previewStatus.textContent = settings.voice
            ? `Using “${settings.voice}” at ${settings.readingSpeed}× speed.`
            : `Using the system default ${lang.name} voice at ${settings.readingSpeed}× speed.`;
        }
        previewPlayer.play();
      });
    }

    /* ---------- Reset ---------- */
    if (resetBtn) {
      resetBtn.addEventListener('click', () => {
        previewPlayer.stop();
        SR.resetSettings();
        syncControls();
        SR.toast('Settings restored to defaults.', 'success', { force: true });
        showSaved('Defaults restored');
        if (previewStatus) previewStatus.textContent = 'Defaults restored. Press “Preview voice” to hear the new settings.';
      });
    }

    /* ---------- Init ---------- */
    syncControls();
    populateCameras(false);
    updatePreviewText();

    window.addEventListener('pagehide', () => {
      previewPlayer.destroy();
    });
  }

  document.addEventListener('DOMContentLoaded', initSettings);
})();
