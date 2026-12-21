/* ==========================================================================
   SmartRead AI · dashboard.js
   Upload Text (TXT/MD) and paste-to-audio preview, simulated Photo OCR with
   preview and read-aloud, plus small dashboard labels. No network requests.
   ========================================================================== */
(function () {
  'use strict';

  const SR = window.SR;
  if (!SR) return;

  /* Sample passages for the simulated OCR. `uncertain: true` segments are
     rendered as highlighted low-confidence words. */
  const OCR_SAMPLES = {
    'en-IN': [
      { text: 'Reading aloud helps us slow down and notice the shape of a sentence. When a page is clear and well lit, every line becomes easier to follow. ' },
      { text: 'some library shelves', uncertain: true },
      { text: ' hold stories that travel across languages, and a patient reader can hear the rhythm of each one. This passage is demo text from the simulated OCR.' }
    ],
    'ml-IN': [
      { text: 'വായന നമ്മെ ശാന്തരാക്കുന്നു. ഒരു പേജിലെ വാക്കുകൾ വ്യക്തമായി കാണുമ്പോൾ, അർത്ഥം എളുപ്പത്തിൽ മനസ്സിലാകും. ' },
      { text: 'ചില വരികൾ', uncertain: true },
      { text: ' മങ്ങിയിരിക്കാം; അവ പരിശോധിക്കാൻ ഈ ഡെമോ ഉപയോഗിക്കുന്നു. ഇത് സിമുലേറ്റ് ചെയ്ത OCR ഫലമാണ്.' }
    ],
    'hi-IN': [
      { text: 'पढ़ना हमें धीमा होकर सोचना सिखाता है। जब पृष्ठ साफ़ और रोशन होता है, तो हर पंक्ति समझना आसान हो जाता है। ' },
      { text: 'कुछ शब्द', uncertain: true },
      { text: ' धुंधले हो सकते हैं; इस डेमो में उन्हें जाँच के लिए चिह्नित किया जाता है। यह सिम्युलेटेड OCR परिणाम है।' }
    ]
  };

  const OCR_STATUS = { loaded: 'Ready', playing: 'Reading', paused: 'Paused', stopped: 'Stopped', ended: 'Finished', idle: 'Ready' };

  function initDashboard() {
    if (document.body.dataset.page !== 'dashboard') return;

    const settings = SR.getSettings();
    const language = SR.LANGUAGES[settings.language] || SR.LANGUAGES['en-IN'];

    const dashLanguage = document.getElementById('dashLanguage');
    if (dashLanguage) dashLanguage.textContent = language.name;

    /* ======================================================================
       Upload Text + paste-to-audio
       ====================================================================== */
    const textDropzone = document.getElementById('textDropzone');
    const textFileInput = document.getElementById('textFileInput');
    const textFileStatus = document.getElementById('textFileStatus');
    const pasteInput = document.getElementById('pasteInput');
    const pasteCount = document.getElementById('pasteCount');
    const textPreview = document.getElementById('textPreview');
    const textPreviewEmpty = document.getElementById('textPreviewEmpty');
    const previewWords = document.getElementById('previewWords');
    const convertEstimate = document.getElementById('convertEstimate');
    const convertBtn = document.getElementById('convertBtn');
    const audioResult = document.getElementById('audioResult');
    const audioTitle = document.getElementById('audioTitle');
    const audioLangBadge = document.getElementById('audioLangBadge');
    const audioDurationBadge = document.getElementById('audioDurationBadge');
    const dashAudioBar = document.getElementById('dashAudioBar');
    const dashAudioStatus = document.getElementById('dashAudioStatus');
    const dashAudioPlay = document.getElementById('dashAudioPlay');
    const dashAudioPause = document.getElementById('dashAudioPause');
    const dashAudioResume = document.getElementById('dashAudioResume');
    const dashAudioStop = document.getElementById('dashAudioStop');
    const audioCloseBtn = document.getElementById('audioCloseBtn');

    const dashPlayer = SR.speech.createPlayer({
      onStateChange: handleDashState,
      onProgress: ({ percent }) => { if (dashAudioBar) dashAudioBar.style.width = `${SR.clamp(percent, 0, 100)}%`; },
      onFallback: (simulated) => {
        if (simulated && dashPlayer.getState() === 'playing') {
          dashAudioStatus.textContent = 'Playing with simulated timing — no matching voice was found for this language.';
          SR.toast('No matching speech voice was found. The demo uses simulated timing instead of real audio.', 'warning', { force: true });
        }
      }
    });

    function setDashButtons(state) {
      if (!dashAudioPlay) return;
      dashAudioPlay.disabled = !['loaded', 'stopped', 'ended'].includes(state);
      dashAudioPause.disabled = state !== 'playing';
      dashAudioResume.disabled = state !== 'paused';
      dashAudioStop.disabled = !['playing', 'paused'].includes(state);
    }

    function handleDashState(state) {
      if (!dashAudioStatus) return;
      setDashButtons(state);
      if (state === 'loaded') dashAudioStatus.textContent = 'Ready to play.';
      else if (state === 'playing') dashAudioStatus.textContent = 'Reading aloud…';
      else if (state === 'paused') dashAudioStatus.textContent = `Paused at ${Math.round(dashPlayer.getProgress().percent)}%.`;
      else if (state === 'stopped') dashAudioStatus.textContent = 'Stopped. Press Play to start again.';
      else if (state === 'ended') dashAudioStatus.textContent = 'Finished. Press Play to listen again.';
    }

    function stopDashAudio() {
      if (dashPlayer.getState() !== 'idle') dashPlayer.stop();
    }

    function resetDashAudio() {
      stopDashAudio();
      if (audioResult) {
        audioResult.hidden = true;
        dashAudioBar.style.width = '0%';
        dashAudioStatus.textContent = 'Ready to play.';
      }
      setDashButtons('idle');
    }

    function setTextStatus(kind, html) {
      if (!textFileStatus) return;
      textFileStatus.className = `file-status${kind ? ` is-${kind}` : ''}`;
      if (!html) { textFileStatus.innerHTML = ''; return; }
      const icon = kind === 'warning' ? 'triangle-alert' : kind === 'error' ? 'circle-x' : 'circle-check';
      textFileStatus.innerHTML = `<i data-lucide="${icon}"></i><div>${html}</div>`;
      SR.refreshIcons(textFileStatus);
    }

    function setPreviewFromText(text, stopAudio) {
      const value = String(text || '');
      const trimmed = value.trim();
      const words = SR.countWords(trimmed);
      const chars = value.length;
      if (pasteCount) pasteCount.textContent = `${chars.toLocaleString()} / 12,000`;
      if (previewWords) previewWords.textContent = `${words.toLocaleString()} word${words === 1 ? '' : 's'}`;

      if (trimmed) {
        if (textPreviewEmpty) textPreviewEmpty.hidden = true;
        if (textPreview) { textPreview.hidden = false; textPreview.textContent = value; }
      } else {
        if (textPreviewEmpty) textPreviewEmpty.hidden = false;
        if (textPreview) { textPreview.hidden = true; textPreview.textContent = ''; }
      }

      const enough = trimmed.length >= 20;
      if (convertBtn) convertBtn.disabled = !enough;
      if (convertEstimate) {
        if (!trimmed) {
          convertEstimate.textContent = 'No text yet';
          convertEstimate.nextElementSibling.textContent = 'Paste text or load a TXT file to begin.';
        } else if (!enough) {
          convertEstimate.textContent = 'Add a little more text';
          convertEstimate.nextElementSibling.textContent = 'At least 20 characters are needed to convert.';
        } else {
          const seconds = SR.estimateDuration(trimmed, settings.readingSpeed);
          convertEstimate.textContent = `About ${SR.formatDuration(seconds)} of audio at ${settings.readingSpeed}× speed`;
          convertEstimate.nextElementSibling.textContent = `${words.toLocaleString()} word${words === 1 ? '' : 's'} · estimate uses 150 words per minute.`;
        }
      }
      if (stopAudio && audioResult && !audioResult.hidden) resetDashAudio();
    }

    function handleTextFile(file) {
      if (!file) return;
      const name = file.name || 'file';
      const ext = (name.split('.').pop() || '').toLowerCase();
      setTextStatus('', '');

      if (['pdf', 'docx'].includes(ext)) {
        setTextStatus('warning', `<strong>${SR.escapeHtml(name)}</strong> · PDF and DOCX reading is planned but not available in this demo. Paste the text below instead.`);
        SR.toast(`${ext.toUpperCase()} extraction is planned. Paste the text instead.`, 'warning', { force: true });
        return;
      }
      if (!['txt', 'md'].includes(ext) && !(file.type || '').startsWith('text/')) {
        setTextStatus('error', `<strong>${SR.escapeHtml(name)}</strong> is not a supported file. Use TXT or MD in this demo.`);
        SR.toast('Unsupported file type. Use TXT or MD.', 'error');
        return;
      }
      if (file.size > 1024 * 1024) {
        setTextStatus('error', `<strong>${SR.escapeHtml(name)}</strong> is ${SR.formatBytes(file.size)}. The limit is 1 MB for this demo.`);
        SR.toast('That file is larger than 1 MB. Use a smaller text file.', 'error');
        return;
      }

      const reader = new FileReader();
      reader.onload = () => {
        const content = String(reader.result || '').replace(/\r\n/g, '\n').trim();
        if (!content) {
          setTextStatus('error', `<strong>${SR.escapeHtml(name)}</strong> is empty. Add some text and try again.`);
          return;
        }
        pasteInput.value = content.slice(0, 12000);
        setPreviewFromText(pasteInput.value, true);
        setTextStatus('', `<span class="file-status__name">${SR.escapeHtml(name)}</span> loaded · ${SR.formatBytes(file.size)} · ${SR.countWords(content)} words ready below.`);
        SR.toast('Text file loaded into the preview.', 'success');
      };
      reader.onerror = () => {
        setTextStatus('error', `<strong>${SR.escapeHtml(name)}</strong> could not be read. Check the file and try again.`);
        SR.toast('The file could not be read.', 'error');
      };
      reader.readAsText(file);
    }

    if (textDropzone && textFileInput) {
      textFileInput.addEventListener('change', () => {
        const file = textFileInput.files && textFileInput.files[0];
        handleTextFile(file);
        textFileInput.value = '';
      });
      ['dragenter', 'dragover'].forEach((type) => {
        textDropzone.addEventListener(type, (event) => {
          event.preventDefault();
          textDropzone.classList.add('is-dragging');
        });
      });
      ['dragleave', 'dragend'].forEach((type) => {
        textDropzone.addEventListener(type, () => textDropzone.classList.remove('is-dragging'));
      });
      textDropzone.addEventListener('drop', (event) => {
        event.preventDefault();
        textDropzone.classList.remove('is-dragging');
        const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
        handleTextFile(file);
      });
    }

    if (pasteInput) {
      pasteInput.addEventListener('input', () => setPreviewFromText(pasteInput.value, true));
    }

    if (convertBtn) {
      convertBtn.addEventListener('click', () => {
        const text = pasteInput.value.trim();
        if (text.length < 20) {
          setPreviewFromText(pasteInput.value, false);
          pasteInput.focus();
          return;
        }
        // Only one audio source at a time.
        stopPhotoReading();
        const duration = dashPlayer.load(text, {
          lang: language.speechLang,
          voiceName: settings.voice,
          rate: settings.readingSpeed,
          volume: settings.volume
        });
        if (audioTitle) audioTitle.textContent = SR.titleFromText(text);
        if (audioLangBadge) audioLangBadge.textContent = language.name;
        if (audioDurationBadge) audioDurationBadge.innerHTML = `<i data-lucide="clock"></i>~${SR.formatDuration(duration)}`;
        const badges = audioResult.querySelector('.audio-result__meta');
        if (badges) SR.refreshIcons(badges);
        if (audioResult) audioResult.hidden = false;
        if (dashAudioBar) dashAudioBar.style.width = '0%';
        SR.toast('Audio preview prepared. Press Play to listen.', 'success');
      });
    }

    if (dashAudioPlay) dashAudioPlay.addEventListener('click', () => dashPlayer.play());
    if (dashAudioPause) dashAudioPause.addEventListener('click', () => dashPlayer.pause());
    if (dashAudioResume) dashAudioResume.addEventListener('click', () => dashPlayer.resume());
    if (dashAudioStop) dashAudioStop.addEventListener('click', () => dashPlayer.stop());
    if (audioCloseBtn) audioCloseBtn.addEventListener('click', resetDashAudio);

    /* ======================================================================
       Photo OCR (simulated) + Read Aloud
       ====================================================================== */
    const imageDropzone = document.getElementById('imageDropzone');
    const imageFileInput = document.getElementById('imageFileInput');
    const imagePreview = document.getElementById('imagePreview');
    const imagePreviewImg = document.getElementById('imagePreviewImg');
    const imageName = document.getElementById('imageName');
    const imageMeta = document.getElementById('imageMeta');
    const replaceImageBtn = document.getElementById('replaceImageBtn');
    const removeImageBtn = document.getElementById('removeImageBtn');
    const imageStatus = document.getElementById('imageStatus');
    const extractBtn = document.getElementById('extractBtn');
    const photoReadBtn = document.getElementById('photoReadBtn');
    const ocrOutput = document.getElementById('ocrOutput');
    const ocrBody = document.getElementById('ocrBody');

    let imageReady = false;
    let ocrPlainText = '';
    let ocrToken = 0;
    let ocrBusy = false;

    function setPhotoReadButton(mode) {
      if (!photoReadBtn) return;
      if (mode === 'reading') {
        // Keep the button clickable so the same control can stop the reading.
        photoReadBtn.disabled = false;
        photoReadBtn.innerHTML = '<i data-lucide="square"></i><span>Stop Reading</span>';
      } else {
        photoReadBtn.disabled = !ocrPlainText;
        photoReadBtn.innerHTML = '<i data-lucide="volume-2"></i><span>Read Aloud</span>';
      }
      SR.refreshIcons(photoReadBtn);
    }

    const photoPlayer = SR.speech.createPlayer({
      onStateChange: (state) => {
        if (!photoReadBtn) return;
        if (state === 'playing') setPhotoReadButton('reading');
        else if (['ended', 'stopped', 'loaded', 'idle'].includes(state)) setPhotoReadButton('idle');
      },
      onFallback: (simulated) => {
        if (simulated) {
          SR.toast('No matching speech voice was found. Read Aloud uses simulated timing instead of real audio.', 'warning', { force: true });
        }
      }
    });

    function stopPhotoReading() {
      if (photoPlayer.getState() !== 'idle') photoPlayer.stop();
    }

    function setImageStatus(kind, html) {
      if (!imageStatus) return;
      imageStatus.className = `file-status${kind ? ` is-${kind}` : ''}`;
      if (!html) { imageStatus.innerHTML = ''; return; }
      const icon = kind === 'error' ? 'circle-x' : kind === 'warning' ? 'triangle-alert' : 'circle-check';
      imageStatus.innerHTML = `<i data-lucide="${icon}"></i><div>${html}</div>`;
      SR.refreshIcons(imageStatus);
    }

    function clearOcr() {
      ocrToken += 1;
      ocrBusy = false;
      ocrPlainText = '';
      stopPhotoReading();
      if (ocrOutput) ocrOutput.hidden = true;
      if (ocrBody) { ocrBody.innerHTML = ''; ocrBody.removeAttribute('class'); }
      if (extractBtn) { extractBtn.disabled = !imageReady; extractBtn.classList.remove('is-loading'); }
      setPhotoReadButton('idle');
      if (photoReadBtn) photoReadBtn.disabled = true;
    }

    function handleImageFile(file) {
      if (!file) return;
      if (!(file.type || '').startsWith('image/')) {
        setImageStatus('error', `<strong>${SR.escapeHtml(file.name || 'That file')}</strong> is not an image. Use JPG, PNG or WEBP.`);
        SR.toast('Choose an image file (JPG, PNG or WEBP).', 'error');
        return;
      }
      if (file.size > 8 * 1024 * 1024) {
        setImageStatus('error', `<strong>${SR.escapeHtml(file.name || 'That image')}</strong> is ${SR.formatBytes(file.size)}. The limit is 8 MB.`);
        SR.toast('That image is larger than 8 MB.', 'error');
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        imageReady = true;
        clearOcr();
        imagePreviewImg.src = String(reader.result || '');
        imagePreviewImg.alt = `Selected page photo: ${file.name || 'image'}`;
        imageName.textContent = file.name || 'page-image';
        imageMeta.textContent = `${SR.formatBytes(file.size)} · ${file.type || 'image'}`;
        if (imageDropzone) imageDropzone.hidden = true;
        if (imagePreview) imagePreview.hidden = false;
        if (extractBtn) extractBtn.disabled = false;
        setImageStatus('', `<span class="file-status__name">${SR.escapeHtml(file.name || 'Image')}</span> is ready. Select <strong>Extract Text</strong> to run the simulated OCR.`);
      };
      reader.onerror = () => {
        setImageStatus('error', 'The image could not be read. Try another file.');
        SR.toast('The image could not be read.', 'error');
      };
      reader.readAsDataURL(file);
    }

    function removeImage() {
      imageReady = false;
      clearOcr();
      if (imagePreviewImg) imagePreviewImg.removeAttribute('src');
      if (imagePreview) imagePreview.hidden = true;
      if (imageDropzone) imageDropzone.hidden = false;
      if (imageFileInput) imageFileInput.value = '';
      setImageStatus('', '');
    }

    function renderOcr(segments) {
      ocrBody.innerHTML = '';
      ocrBody.className = `ocr-output__body ${language.fontClass}`.trim();
      ocrBody.setAttribute('lang', language.speechLang);
      segments.forEach((segment) => {
        if (segment.uncertain) {
          const mark = document.createElement('mark');
          mark.textContent = segment.text;
          mark.title = 'Low confidence (simulated OCR)';
          ocrBody.appendChild(mark);
        } else {
          ocrBody.appendChild(document.createTextNode(segment.text));
        }
      });
    }

    if (imageDropzone && imageFileInput) {
      imageFileInput.addEventListener('change', () => {
        const file = imageFileInput.files && imageFileInput.files[0];
        handleImageFile(file);
        imageFileInput.value = '';
      });
      ['dragenter', 'dragover'].forEach((type) => {
        imageDropzone.addEventListener(type, (event) => {
          event.preventDefault();
          imageDropzone.classList.add('is-dragging');
        });
      });
      ['dragleave', 'dragend'].forEach((type) => {
        imageDropzone.addEventListener(type, () => imageDropzone.classList.remove('is-dragging'));
      });
      imageDropzone.addEventListener('drop', (event) => {
        event.preventDefault();
        imageDropzone.classList.remove('is-dragging');
        const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
        handleImageFile(file);
      });
    }

    if (replaceImageBtn && imageFileInput) {
      replaceImageBtn.addEventListener('click', () => imageFileInput.click());
    }
    if (removeImageBtn) removeImageBtn.addEventListener('click', removeImage);

    if (extractBtn) {
      extractBtn.addEventListener('click', () => {
        if (!imageReady || ocrBusy) return;
        ocrBusy = true;
        ocrPlainText = '';
        if (photoReadBtn) photoReadBtn.disabled = true;
        extractBtn.disabled = true;
        extractBtn.classList.add('is-loading');
        const myToken = ++ocrToken;
        if (ocrOutput) ocrOutput.hidden = false;
        if (ocrBody) {
          ocrBody.className = 'ocr-output__body';
          ocrBody.removeAttribute('lang');
          ocrBody.innerHTML = '<div class="ocr-loading"><span class="spinner"></span><span>Extracting text (simulated OCR)…</span></div>';
        }
        if (ocrOutput && ocrOutput.scrollIntoView) {
          ocrOutput.scrollIntoView({ block: 'nearest', behavior: SR.prefersReducedMotion() ? 'auto' : 'smooth' });
        }

        window.setTimeout(() => {
          if (myToken !== ocrToken) return;
          ocrBusy = false;
          const segments = OCR_SAMPLES[settings.language] || OCR_SAMPLES['en-IN'];
          ocrPlainText = segments.map((segment) => segment.text).join('');
          renderOcr(segments);
          extractBtn.disabled = false;
          extractBtn.classList.remove('is-loading');
          if (photoReadBtn) photoReadBtn.disabled = false;
          SR.toast('Simulated OCR finished. Review the highlighted words.', 'success');
        }, 1150);
      });
    }

    if (photoReadBtn) {
      photoReadBtn.addEventListener('click', () => {
        if (!ocrPlainText) return;
        if (photoPlayer.getState() === 'playing') {
          photoPlayer.stop();
          return;
        }
        stopDashAudio();
        photoPlayer.load(ocrPlainText, {
          lang: language.speechLang,
          voiceName: settings.voice,
          rate: settings.readingSpeed,
          volume: settings.volume
        });
        photoPlayer.play();
      });
    }

    /* Initial state */
    setPreviewFromText(pasteInput ? pasteInput.value : '', false);
    setDashButtons('idle');

    window.addEventListener('pagehide', () => {
      dashPlayer.destroy();
      photoPlayer.destroy();
    });
  }

  document.addEventListener('DOMContentLoaded', initDashboard);
})();
