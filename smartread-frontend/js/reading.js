/* ==========================================================================
   SmartRead AI · reading.js
   Live Reading orchestration:
   page detection → 5.0s stability timer → simulated OCR → verification →
   read-aloud audio → waiting for next page (with duplicate-page check).
   Page detection, OCR timings and demo pages are simulated. Camera and
   speech use real browser APIs when they are available.
   ========================================================================== */
(function () {
  'use strict';

  const SR = window.SR;
  if (!SR) return;

  /* ---------- Demo pages for each language ----------
     `uncertain: true` segments become highlighted low-confidence words.
     Each page also carries one simulated OCR warning. */
  const DEMO_PAGES = {
    'en-IN': [
      {
        chapter: 'Chapter 2 · The reading habit',
        title: 'The Quiet Power of Reading',
        segments: [
          { text: 'Reading aloud changes the way we meet a book. The eye no longer races ahead; the ear asks us to pause, to breathe, and to let each sentence settle. When a page is clear and well lit, the camera can follow the lines from top to bottom and turn them into a ' },
          { text: 'steady voice', uncertain: true },
          { text: '. In this demo, the text on this screen is sample content. The camera does not really read the printed words. It shows how page detection, stability, text extraction and audio would work together. Notice the marked words on this page: careful readers often hear sounds they would skip when reading silently. That small pause is where understanding grows.' }
        ],
        warning: 'A small section at the bottom of the page was blurred and could not be read. Those lines were skipped.'
      },
      {
        chapter: 'Chapter 2 · Light and shadow',
        title: 'A Page That Holds Still',
        segments: [
          { text: 'A page becomes easy to scan when the light falls evenly across the paper. Shadows from a hand or a phone can hide the ends of lines, and a ' },
          { text: 'curved page', uncertain: true },
          { text: ' can bend the text out of shape. The assistant waits until the page stops moving before it takes a picture. If a page is blurry, the reader is asked to steady the camera or move to a brighter place. Clear pages give better results. Repeated pages are skipped so that the same passage is not read twice.' }
        ],
        warning: 'The top two lines of the right-hand page were too faint to read. Those lines were skipped.'
      },
      {
        chapter: 'Chapter 2 · Listening to learn',
        title: 'Another Road Into the Same Idea',
        segments: [
          { text: 'Listening is not a shortcut around reading. It is another road into the same idea. A student can listen while following the lines with a finger. An older reader can rest tired eyes and still finish a chapter. A new learner can hear how ' },
          { text: 'difficult words', uncertain: true },
          { text: ' are pronounced. The voice in this demo depends on the voices already installed on the device. Some languages may use simulated timing when no matching voice is found. When the page is finished, the assistant waits for the next one.' }
        ],
        warning: 'One line near the inner margin was cut off and was not recognized.'
      }
    ],
    'ml-IN': [
      {
        chapter: 'അധ്യായം 1 · വായനയും കേൾവിയും',
        title: 'വായനയുടെ ശാന്തത',
        segments: [
          { text: 'ഉറക്കെ വായിക്കുമ്പോൾ നമ്മൾ ഓരോ വാക്യത്തിലും അൽപം നിർത്തുന്നു. കണ്ണുകൾ വരികളിലൂടെ സാവധാനം സഞ്ചരിക്കുന്നു; ചെവി വാക്കുകളുടെ താളം ശ്രദ്ധിക്കുന്നു. ' },
          { text: 'വ്യക്തമായ വെളിച്ചത്തിൽ', uncertain: true },
          { text: ' പേജ് നിശ്ചലമായി നിന്നാൽ, ക്യാമറയ്ക്ക് വരികൾ എളുപ്പത്തിൽ പിന്തുടരാം. ഈ ഡെമോയിലെ വാചകം മാതൃകയ്ക്കുള്ളതാണ്; യഥാർത്ഥ ക്യാമറ ഈ പുസ്തകം വായിക്കുന്നില്ല. പേജ് കണ്ടെത്തൽ, സ്ഥിരത, ടെക്സ്റ്റ് എക്സ്ട്രാക്ഷൻ, ഓഡിയോ എന്നിവ എങ്ങനെ ഒരുമിച്ച് പ്രവർത്തിക്കുമെന്ന് ഇത് കാണിക്കുന്നു. അനിശ്ചിതമായ വാക്കുകൾ പരിശോധിക്കാൻ ഇവിടെ അടയാളപ്പെടുത്തിയിരിക്കുന്നു.' }
        ],
        warning: 'പേജിന്റെ അടിയിലെ ഒരു ചെറിയ ഭാഗം മങ്ങിയതിനാൽ വായിക്കാൻ കഴിഞ്ഞില്ല. ആ വരികൾ ഒഴിവാക്കി.'
      },
      {
        chapter: 'അധ്യായം 2 · ക്യാമറയും പേജും',
        title: 'വ്യക്തമായ പേജുകൾ',
        segments: [
          { text: 'വെളിച്ചം പേജിൽ സമമായി വീഴുമ്പോൾ വാക്കുകൾ വായിക്കാൻ എളുപ്പമാണ്. കൈയുടെയോ ഫോണിന്റെയോ ' },
          { text: 'നിഴലുകൾ', uncertain: true },
          { text: ' വരികളുടെ അവസാനം മറയ്ക്കാം. പേജ് ചലിക്കുന്നത് നിർത്തിയ ശേഷം മാത്രമേ സഹായി ചിത്രം എടുക്കൂ. ചിത്രം മങ്ങിയാൽ ക്യാമറ സ്ഥിരമാക്കാനോ കൂടുതൽ വെളിച്ചമുള്ള സ്ഥലത്തേക്ക് മാറാനോ ആവശ്യപ്പെടും. ഒരേ പേജ് വീണ്ടും വന്നാൽ അത് ഒഴിവാക്കി അടുത്ത പേജിലേക്ക് പോകും.' }
        ],
        warning: 'വലതുവശത്തെ പേജിന്റെ മുകളിലെ രണ്ട് വരികൾ വളരെ മങ്ങിയിരുന്നു. അവ ഒഴിവാക്കി.'
      },
      {
        chapter: 'അധ്യായം 3 · കേട്ട് പഠിക്കുന്നു',
        title: 'കേട്ട് പഠിക്കുന്നു',
        segments: [
          { text: 'കേൾക്കുന്നത് വായനയ്ക്ക് പകരമല്ല; അത് അറിവിലേക്കുള്ള മറ്റൊരു വഴിയാണ്. വിദ്യാർത്ഥിക്ക് വിരൽ കൊണ്ട് വരികൾ ചൂണ്ടി കേൾക്കാം. വായനക്കാരന് ക്ഷീണിച്ച കണ്ണുകൾക്ക് വിശ്രമം നൽകാം. പുതിയ വാക്കുകളുടെ ഉച്ചാരണം ' },
          { text: 'സാവധാനം', uncertain: true },
          { text: ' കേട്ട് പഠിക്കാം. ഈ ഡെമോയിലെ ശബ്ദം ഉപകരണത്തിൽ ഇൻസ്റ്റാൾ ചെയ്ത ശബ്ദങ്ങളെ ആശ്രയിച്ചിരിക്കുന്നു. അനുയോജ്യമായ ശബ്ദം ഇല്ലെങ്കിൽ സമയാധിഷ്ഠിത അനുകരണം ഉപയോഗിക്കും. പേജ് കഴിഞ്ഞാൽ അടുത്ത പേജിനായി കാത്തിരിക്കും.' }
        ],
        warning: 'അകത്തേക്ക് ചേർന്ന അരികിലെ ഒരു വരി മുറിഞ്ഞുപോയതിനാൽ വായിക്കാൻ കഴിഞ്ഞില്ല.'
      }
    ],
    'hi-IN': [
      {
        chapter: 'अध्याय 1 · पढ़ना और सुनना',
        title: 'पढ़ने की शांत शक्ति',
        segments: [
          { text: 'ज़ोर से पढ़ने पर हम हर वाक्य पर थोड़ा रुकते हैं। आँखें धीरे-धीरे पंक्तियों के साथ चलती हैं और कान शब्दों की लय सुनते हैं। जब पृष्ठ साफ़ और ' },
          { text: 'अच्छी रोशनी', uncertain: true },
          { text: ' में हो, तो कैमरा ऊपर से नीचे तक पंक्तियों को आसानी से पकड़ सकता है। इस डेमो का पाठ केवल उदाहरण है; असली कैमरा छपे हुए शब्दों को नहीं पढ़ता। यह दिखाता है कि पृष्ठ पहचान, स्थिरता, पाठ निष्कर्षण और ऑडियो मिलकर कैसे काम करते हैं। अनिश्चित शब्दों को जाँचने के लिए यहाँ चिह्नित किया गया है।' }
        ],
        warning: 'पृष्ठ के नीचे का एक छोटा भाग धुंधला था और पढ़ा नहीं जा सका। उन पंक्तियों को छोड़ दिया गया।'
      },
      {
        chapter: 'अध्याय 2 · कैमरा और कागज़',
        title: 'साफ़ पृष्ठ, बेहतर पाठ',
        segments: [
          { text: 'जब रोशनी कागज़ पर बराबर पड़ती है, तो शब्द पढ़ना आसान होता है। हाथ या फ़ोन की ' },
          { text: 'परछाइयाँ', uncertain: true },
          { text: ' पंक्तियों के अंत को छिपा सकती हैं। सहायक पृष्ठ के रुकने का इंतज़ार करता है, फिर तस्वीर लेता है। तस्वीर धुंधली हो तो कैमरा स्थिर करने या अधिक रोशनी वाली जगह पर जाने को कहा जाता है। एक ही पृष्ठ दोबारा आने पर उसे छोड़ दिया जाता है ताकि वही पाठ दो बार न पढ़ा जाए।' }
        ],
        warning: 'दाएँ पृष्ठ की ऊपर की दो पंक्तियाँ बहुत धुंधली थीं। उन्हें छोड़ दिया गया।'
      },
      {
        chapter: 'अध्याय 3 · सुनकर सीखना',
        title: 'सुनकर सीखना',
        segments: [
          { text: 'सुनना पढ़ने का छोटा रास्ता नहीं है; यह उसी विचार तक पहुँचने का दूसरा मार्ग है। विद्यार्थी उँगली से पंक्तियाँ दिखाते हुए सुन सकता है। थकी आँखों वाला पाठक आराम करते हुए अध्याय पूरा कर सकता है। नए शब्दों का उच्चारण ' },
          { text: 'सावधानी से', uncertain: true },
          { text: ' सुनकर सीखा जा सकता है। इस डेमो की आवाज़ डिवाइस में पहले से मौजूद आवाज़ों पर निर्भर करती है। मिलती आवाज़ न हो तो समय आधारित अनुकरण चलता है। पृष्ठ पूरा होने पर सहायक अगले पृष्ठ की प्रतीक्षा करता है।' }
        ],
        warning: 'भीतरी किनारे की एक पंक्ति कटी हुई थी और पहचानी नहीं जा सकी।'
      }
    ]
  };

  const WORKFLOW_KEYS = ['detected', 'stable', 'extracted', 'verified', 'reading', 'next'];

  function pendingWorkflow() {
    return { detected: 'pending', stable: 'pending', extracted: 'pending', verified: 'pending', reading: 'pending', next: 'pending' };
  }

  function initLiveReading() {
    if (document.body.dataset.page !== 'live') return;

    const $ = (id) => document.getElementById(id);

    /* ---------- Elements ---------- */
    const el = {
      cameraShell: $('cameraShell'), cameraStage: $('cameraStage'), cameraVideo: $('cameraVideo'),
      cameraCaption: $('cameraCaption'), cameraCaptionText: $('cameraCaptionText'),
      connIndicator: $('connIndicator'), connLabel: $('connLabel'),
      refreshCameraBtn: $('refreshCameraBtn'), fullscreenBtn: $('fullscreenBtn'),
      pageOverlay: $('pageOverlay'), pageOverlayLabel: $('pageOverlayLabel'),
      waitingBanner: $('waitingBanner'), waitingTitle: $('waitingTitle'), waitingText: $('waitingText'),
      simNextBtn: $('simNextBtn'), simSameBtn: $('simSameBtn'), restartScanBtn: $('restartScanBtn'),
      simTitleRight: $('simTitleRight'), simTextRight: $('simTextRight'), simKickerRight: $('simKickerRight'),
      simFolioRight: $('simFolioRight'), simFolioLeft: $('simFolioLeft'), simPreview: $('simPreview'),
      statusCamera: $('statusCamera'), statusPage: $('statusPage'), statusMotion: $('statusMotion'),
      statusStability: $('statusStability'), statusOcr: $('statusOcr'), statusAudio: $('statusAudio'),
      statusDuplicate: $('statusDuplicate'),
      tabCurrent: $('tabCurrent'), tabPrevious: $('tabPrevious'), currentPanel: $('currentPanel'), previousPanel: $('previousPanel'),
      currentScroll: $('currentScroll'), previousScroll: $('previousScroll'),
      currentWarnings: $('currentWarnings'), previousWarnings: $('previousWarnings'),
      currentCount: $('currentCount'), previousCount: $('previousCount'),
      extractLanguage: $('extractLanguage'), extractedPage: $('extractedPage'), extractedStatusBadge: $('extractedStatusBadge'),
      duplicateAlert: $('duplicateAlert'), duplicateAlertText: $('duplicateAlertText'),
      uncertainLegend: $('uncertainLegend'), uncertainLegendCount: $('uncertainLegendCount'),
      progressPercent: $('progressPercent'), progressBar: $('progressBar'), progressSub: $('progressSub'),
      statPage: $('statPage'), statDuration: $('statDuration'), statStatus: $('statStatus'), statLanguage: $('statLanguage'),
      workflow: $('workflow'), workflowChip: $('workflowChip'), workflowChipLabel: $('workflowChipLabel'),
      prevPageBtn: $('prevPageBtn'), playBtn: $('playBtn'), pauseBtn: $('pauseBtn'), resumeBtn: $('resumeBtn'),
      nextPageBtn: $('nextPageBtn'), stopBtn: $('stopBtn'),
      speedSelect: $('speedSelect'), volumeRange: $('volumeRange'), volumeValue: $('volumeValue'),
      audioHint: $('audioHint'), audioBar: $('audioBar')
    };

    const settings = SR.getSettings();
    const language = SR.LANGUAGES[settings.language] || SR.LANGUAGES['en-IN'];
    const langName = language.name;
    const langFont = language.fontClass || '';

    const workflowEls = {};
    WORKFLOW_KEYS.forEach((key) => { workflowEls[key] = el.workflow ? el.workflow.querySelector(`[data-step="${key}"]`) : null; });

    /* ---------- State ---------- */
    const state = {
      phase: 'idle',          // idle | searching | stabilizing | ocr | reading | waiting
      audioState: 'idle',     // idle | loaded | playing | paused | stopped | ended
      pageNumber: 1,
      history: [],            // page numbers of pages read before the current one
      duplicate: null,
      extractStatus: { label: 'Waiting', tone: 'outline' },
      token: 0,
      stabilityStart: 0,
      stabilityTimer: null,
      motionTimer: null,
      detectTimer: null,
      ocrTimer: null,
      verifyTimer: null,
      fallbackNotifiedFor: 0,
      camera: null
    };

    function pages() { return DEMO_PAGES[settings.language] || DEMO_PAGES['en-IN']; }
    function currentPage() { return pages()[state.pageNumber - 1]; }
    function plainTextOf(page) { return page.segments.map((segment) => segment.text).join(''); }
    function uncertainCountOf(page) { return page.segments.filter((segment) => segment.uncertain).length; }

    /* ---------- Small UI helpers ---------- */
    function setStatus(element, text, tone, spinning) {
      if (!element) return;
      element.dataset.tone = tone || 'muted';
      element.innerHTML = `${spinning ? '<span class="spinner mini-spinner" aria-hidden="true"></span>' : ''}<span>${SR.escapeHtml(text)}</span>`;
    }

    function setOverlay(overlayState, label) {
      if (!el.pageOverlay) return;
      el.pageOverlay.dataset.state = overlayState;
      if (el.pageOverlayLabel) el.pageOverlayLabel.textContent = label;
    }

    function setChip(label, chipState) {
      if (!el.workflowChip) return;
      el.workflowChip.dataset.state = chipState || 'idle';
      if (el.workflowChipLabel) el.workflowChipLabel.textContent = label;
    }

    function setWorkflow(states, chipLabel, chipState) {
      const merged = Object.assign(pendingWorkflow(), states || {});
      WORKFLOW_KEYS.forEach((key) => {
        if (workflowEls[key]) workflowEls[key].dataset.state = merged[key];
      });
      if (chipLabel) setChip(chipLabel, chipState);
    }

    function setExtractStatus(label, tone) {
      state.extractStatus = { label, tone: tone || 'outline' };
      updateExtractMeta();
    }

    function updateExtractMeta() {
      if (!el.extractedPage) return;
      const viewingPrevious = el.previousPanel && !el.previousPanel.hidden;
      if (viewingPrevious) {
        const prevNum = state.history.length ? state.history[state.history.length - 1] : null;
        el.extractedPage.textContent = prevNum ? `Page ${prevNum}` : 'No previous page';
        if (el.extractedStatusBadge) {
          el.extractedStatusBadge.className = `badge ${prevNum ? 'badge--success' : 'badge--outline'}`;
          el.extractedStatusBadge.textContent = prevNum ? 'Verified' : 'Empty';
        }
      } else {
        el.extractedPage.textContent = `Page ${state.pageNumber}`;
        const tone = state.extractStatus.tone;
        el.extractedStatusBadge.className = `badge ${tone === 'outline' ? 'badge--outline' : `badge--${tone}`}`;
        el.extractedStatusBadge.textContent = state.extractStatus.label;
      }
      if (el.duplicateAlert) el.duplicateAlert.hidden = viewingPrevious || !state.duplicate;
    }

    function setProgress(percent, statusText) {
      const value = SR.clamp(percent, 0, 100);
      if (el.progressPercent) el.progressPercent.textContent = `${Math.round(value)}%`;
      if (el.progressBar) {
        el.progressBar.style.width = `${value}%`;
        el.progressBar.parentElement.setAttribute('aria-valuenow', String(Math.round(value)));
      }
      if (el.audioBar) el.audioBar.style.width = `${value}%`;
      if (statusText && el.progressSub) el.progressSub.textContent = statusText;
      if (statusText && el.statStatus) el.statStatus.textContent = statusText;
    }

    function showWaiting(title, text) {
      if (!el.waitingBanner) return;
      if (el.waitingTitle) el.waitingTitle.textContent = title;
      if (el.waitingText) el.waitingText.textContent = text;
      el.waitingBanner.hidden = false;
      if (el.cameraStage) el.cameraStage.dataset.waiting = 'true';
    }

    function hideWaiting() {
      if (el.waitingBanner) el.waitingBanner.hidden = true;
      if (el.cameraStage) el.cameraStage.dataset.waiting = 'false';
    }

    function showDuplicateAlert(page) {
      if (!el.duplicateAlert) return;
      if (el.duplicateAlertText) {
        el.duplicateAlertText.textContent = ` This page matches Page ${page}. Its text was not extracted again and the audio was not replayed.`;
      }
      el.duplicateAlert.hidden = false;
    }

    function hideDuplicateAlert() {
      if (el.duplicateAlert) el.duplicateAlert.hidden = true;
    }

    /* ---------- Transport buttons ---------- */
    function updateTransport() {
      const verified = state.phase === 'reading' || state.phase === 'waiting';
      const audio = state.audioState;
      if (el.prevPageBtn) el.prevPageBtn.disabled = !(verified && state.history.length > 0);
      if (el.playBtn) el.playBtn.disabled = !(verified && ['loaded', 'stopped', 'ended'].includes(audio));
      if (el.pauseBtn) el.pauseBtn.disabled = !(verified && audio === 'playing');
      if (el.resumeBtn) el.resumeBtn.disabled = !(verified && audio === 'paused');
      if (el.stopBtn) el.stopBtn.disabled = !(verified && ['playing', 'paused'].includes(audio));
      if (el.nextPageBtn) el.nextPageBtn.disabled = !verified;
    }

    /* ---------- Speech player ---------- */
    const player = SR.speech.createPlayer({
      onStateChange: handlePlayerState,
      onProgress: handlePlayerProgress,
      onFallback: handlePlayerFallback
    });

    function prepareCurrentAudio(autoPlay) {
      const s = SR.getSettings();
      const page = currentPage();
      const text = plainTextOf(page);
      const duration = player.load(text, {
        lang: language.speechLang,
        voiceName: s.voice,
        rate: s.readingSpeed,
        volume: s.volume
      });
      if (el.statDuration) el.statDuration.textContent = `~${SR.formatDuration(duration)}`;
      if (state.fallbackNotifiedFor !== state.pageNumber) state.fallbackNotifiedFor = 0;
      if (autoPlay) player.play();
    }

    function handlePlayerState(nextState) {
      // Ignore late callbacks from an audio session that is no longer active.
      if (nextState === 'stopped' && state.phase !== 'reading') { state.audioState = 'stopped'; updateTransport(); return; }
      if (nextState === 'ended' && state.phase !== 'reading') { updateTransport(); return; }
      if (!['loaded', 'playing', 'paused', 'stopped', 'ended'].includes(nextState)) return;

      if (nextState === 'loaded') {
        state.audioState = 'loaded';
        setStatus(el.statusAudio, 'Ready', 'muted');
        if (el.audioHint) el.audioHint.textContent = `Press Play to read Page ${state.pageNumber} aloud with the current speed and volume.`;
        setProgress(0, 'Ready to read');
        setWorkflow({ detected: 'done', stable: 'done', extracted: 'done', verified: 'done', reading: 'active', next: 'pending' }, 'Ready to read', 'active');
      } else if (nextState === 'playing') {
        state.audioState = 'playing';
        setStatus(el.statusAudio, 'Reading', 'ok');
        if (el.audioHint) el.audioHint.textContent = `Reading Page ${state.pageNumber} aloud. Use Pause, Stop or the speed selector at any time.`;
        setProgress(player.getProgress().percent, 'Reading aloud');
        setWorkflow({ detected: 'done', stable: 'done', extracted: 'done', verified: 'done', reading: 'active', next: 'pending' }, 'Reading aloud', 'active');
      } else if (nextState === 'paused') {
        state.audioState = 'paused';
        const pct = Math.round(player.getProgress().percent);
        setStatus(el.statusAudio, 'Paused', 'warn');
        if (el.audioHint) el.audioHint.textContent = `Paused at ${pct}%. Press Resume to continue from the same place.`;
        setProgress(pct, 'Paused');
        setChip(`Paused at ${pct}%`, 'active');
      } else if (nextState === 'stopped') {
        state.audioState = 'stopped';
        setStatus(el.statusAudio, 'Stopped', 'muted');
        if (el.audioHint) el.audioHint.textContent = `Stopped. Press Play to read Page ${state.pageNumber} again.`;
        setProgress(0, 'Stopped');
        setWorkflow({ detected: 'done', stable: 'done', extracted: 'done', verified: 'done', reading: 'active', next: 'pending' }, 'Stopped', 'active');
      } else if (nextState === 'ended') {
        enterWaiting();
        return;
      }
      updateTransport();
    }

    function handlePlayerProgress({ percent }) {
      const value = SR.clamp(percent, 0, 100);
      if (el.audioBar) el.audioBar.style.width = `${value}%`;
      if (state.phase === 'reading') {
        if (el.progressPercent) el.progressPercent.textContent = `${Math.round(value)}%`;
        if (el.progressBar) {
          el.progressBar.style.width = `${value}%`;
          el.progressBar.parentElement.setAttribute('aria-valuenow', String(Math.round(value)));
        }
      }
    }

    function handlePlayerFallback(simulated) {
      if (!simulated || state.phase !== 'reading') return;
      setStatus(el.statusAudio, 'Reading · simulated', 'warn');
      if (el.audioHint) el.audioHint.textContent = 'No matching voice was found. Audio is running on a simulated timer for this language.';
      if (state.fallbackNotifiedFor !== state.pageNumber) {
        state.fallbackNotifiedFor = state.pageNumber;
        SR.toast(`No ${langName} voice was found on this device. The demo uses simulated timing instead of real speech.`, 'warning', { force: true });
      }
    }

    /* ---------- Simulated preview ---------- */
    function renderSimPreview() {
      const page = currentPage();
      const text = plainTextOf(page);
      if (el.simKickerRight) {
        el.simKickerRight.className = `sim-page__kicker ${langFont}`.trim();
        el.simKickerRight.textContent = page.chapter;
      }
      if (el.simTitleRight) {
        el.simTitleRight.className = `sim-page__title ${langFont}`.trim();
        el.simTitleRight.textContent = page.title;
        el.simTitleRight.setAttribute('lang', language.speechLang);
      }
      if (el.simTextRight) {
        el.simTextRight.className = `sim-page__text ${langFont}`.trim();
        el.simTextRight.textContent = text.slice(0, 560);
        el.simTextRight.setAttribute('lang', language.speechLang);
      }
      if (el.simFolioRight) el.simFolioRight.textContent = `Page ${state.pageNumber}`;
      if (el.simFolioLeft) el.simFolioLeft.textContent = 'SmartRead AI · Demo pages';
      if (el.simPreview) el.simPreview.setAttribute('aria-label', `Simulated preview of page ${state.pageNumber}: ${page.title}`);
    }

    /* ---------- Extracted text rendering ---------- */
    function appendSegments(container, page, withMarks) {
      page.segments.forEach((segment) => {
        if (segment.uncertain && withMarks) {
          const mark = document.createElement('mark');
          mark.className = 'uncertain';
          mark.textContent = segment.text;
          mark.title = 'Low confidence word (simulated OCR)';
          container.appendChild(mark);
        } else {
          container.appendChild(document.createTextNode(segment.text));
        }
      });
    }

    function renderWarnings(container, warnings) {
      if (!container) return;
      container.innerHTML = '';
      (warnings || []).forEach((warning) => {
        const row = document.createElement('div');
        row.className = 'ocr-warning';
        row.innerHTML = '<i data-lucide="triangle-alert"></i><div><strong>Simulated OCR warning.</strong> <span></span></div>';
        row.querySelector('span').textContent = warning;
        container.appendChild(row);
      });
      if (warnings && warnings.length) SR.refreshIcons(container);
    }

    function emptyStateMarkup(icon, title, text) {
      return `<div class="empty-state"><span class="empty-state__icon"><i data-lucide="${icon}"></i></span><strong>${SR.escapeHtml(title)}</strong><p>${SR.escapeHtml(text)}</p></div>`;
    }

    function setExtractedLoading(message, subtext) {
      if (!el.currentScroll) return;
      el.currentScroll.setAttribute('aria-busy', 'true');
      el.currentScroll.innerHTML =
        `<div class="extracted-loading" role="status">` +
          `<span class="spinner spinner--lg" aria-hidden="true"></span>` +
          `<span>${SR.escapeHtml(message)}</span>` +
          `<span style="font-size:11px;color:var(--faint);">${SR.escapeHtml(subtext || '')}</span>` +
          `<div class="skeleton-lines" aria-hidden="true"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>` +
        `</div>`;
      if (el.currentWarnings) el.currentWarnings.innerHTML = '';
      if (el.uncertainLegend) el.uncertainLegend.hidden = true;
      if (el.currentCount) el.currentCount.textContent = '—';
    }

    function renderCurrentPageContent() {
      if (!el.currentScroll) return;
      const page = currentPage();
      el.currentScroll.removeAttribute('aria-busy');
      el.currentScroll.innerHTML = '';
      el.currentScroll.scrollTop = 0;
      // Wrap in .extracted-text so reading size, line height and language font apply.
      const inner = document.createElement('div');
      inner.className = `extracted-text ${langFont}`.trim();
      inner.setAttribute('lang', language.speechLang);
      appendSegments(inner, page, true);
      el.currentScroll.appendChild(inner);
      const count = uncertainCountOf(page);
      if (el.currentCount) el.currentCount.textContent = String(state.pageNumber);
      renderWarnings(el.currentWarnings, [page.warning]);
      const highlightOn = document.documentElement.dataset.highlightUncertain !== 'false';
      if (el.uncertainLegend) {
        el.uncertainLegend.hidden = !(count > 0 && highlightOn);
        if (el.uncertainLegendCount) {
          el.uncertainLegendCount.textContent = `${count} low-confidence word${count === 1 ? '' : 's'} marked on this page.`;
        }
      }
    }

    function renderPrevious() {
      if (!el.previousScroll) return;
      el.previousScroll.innerHTML = '';
      el.previousScroll.removeAttribute('aria-busy');
      if (el.previousCount) el.previousCount.textContent = String(state.history.length);
      const prevNum = state.history.length ? state.history[state.history.length - 1] : null;
      if (!prevNum) {
        el.previousScroll.innerHTML = emptyStateMarkup('history', 'No previous page yet', 'After you finish this page and move to the next one, the earlier text appears here for review.');
        SR.refreshIcons(el.previousScroll);
        if (el.previousWarnings) el.previousWarnings.innerHTML = '';
        return;
      }
      const page = pages()[prevNum - 1];
      el.previousScroll.setAttribute('lang', language.speechLang);
      el.previousScroll.className = `extracted-scroll ${langFont}`.trim();
      const inner = document.createElement('div');
      inner.className = 'extracted-text';
      appendSegments(inner, page, true);
      el.previousScroll.appendChild(inner);
      renderWarnings(el.previousWarnings, [page.warning]);
      updateExtractMeta();
    }

    function selectTab(which, options) {
      const opts = options || {};
      const isCurrent = which !== 'previous';
      if (el.tabCurrent && el.tabPrevious) {
        el.tabCurrent.setAttribute('aria-selected', String(isCurrent));
        el.tabPrevious.setAttribute('aria-selected', String(!isCurrent));
        el.tabCurrent.tabIndex = isCurrent ? 0 : -1;
        el.tabPrevious.tabIndex = isCurrent ? -1 : 0;
      }
      if (el.currentPanel) el.currentPanel.hidden = !isCurrent;
      if (el.previousPanel) el.previousPanel.hidden = isCurrent;
      updateExtractMeta();
      if (opts.focus) {
        const btn = isCurrent ? el.tabCurrent : el.tabPrevious;
        if (btn) btn.focus();
      }
    }

    /* ---------- Flow helpers ---------- */
    function clearTimers() {
      ['stabilityTimer', 'motionTimer', 'detectTimer', 'ocrTimer', 'verifyTimer'].forEach((key) => {
        if (state[key] !== null) {
          if (key === 'stabilityTimer') window.clearInterval(state[key]);
          else window.clearTimeout(state[key]);
          state[key] = null;
        }
      });
    }

    function stopActiveAudio() {
      if (player.getState() !== 'idle') player.stop();
    }

    function beginInitialSearch() {
      clearTimers();
      state.token += 1;
      state.phase = 'searching';
      state.audioState = 'idle';
      state.pageNumber = 1;
      state.history = [];
      state.duplicate = null;
      hideWaiting();
      hideDuplicateAlert();
      renderSimPreview();
      renderPrevious();
      selectTab('current');

      if (el.statPage) el.statPage.textContent = '—';
      if (el.statDuration) el.statDuration.textContent = '—';
      if (el.statLanguage) el.statLanguage.textContent = langName;
      if (el.extractLanguage) el.extractLanguage.textContent = langName;
      setProgress(0, 'Waiting for page');
      setOverlay('searching', 'Searching for page…');
      setStatus(el.statusPage, 'Waiting for page', 'info');
      setStatus(el.statusMotion, '—', 'muted');
      setStatus(el.statusStability, '0.0s / 5.0s', 'muted');
      setStatus(el.statusOcr, 'Idle', 'muted');
      setStatus(el.statusAudio, 'Waiting', 'muted');
      setStatus(el.statusDuplicate, 'None', 'muted');
      setWorkflow({ detected: 'active' }, 'Waiting for page', 'active');
      if (el.audioHint) el.audioHint.textContent = 'The reading controls unlock after a page is detected and its text is verified.';
      setExtractStatus('Waiting', 'outline');
      if (el.currentScroll) {
        el.currentScroll.innerHTML = emptyStateMarkup('book-open', 'No text yet', 'Place a page in view. Text appears after the page is stable and the simulated OCR completes.');
        SR.refreshIcons(el.currentScroll);
        el.currentScroll.removeAttribute('aria-busy');
      }
      if (el.currentCount) el.currentCount.textContent = '—';
      if (el.currentWarnings) el.currentWarnings.innerHTML = '';
      if (el.uncertainLegend) el.uncertainLegend.hidden = true;
      updateTransport();

      const myToken = state.token;
      state.detectTimer = window.setTimeout(() => {
        if (myToken !== state.token) return;
        startDetection();
      }, 1000);
    }

    function startDetection() {
      clearTimers();
      state.token += 1;
      const myToken = state.token;
      state.phase = 'stabilizing';
      state.duplicate = null;
      hideDuplicateAlert();

      renderSimPreview();
      selectTab('current');
      setOverlay('detected', `Page ${state.pageNumber} detected · hold steady`);
      setStatus(el.statusPage, `Page ${state.pageNumber} detected`, 'ok');
      setStatus(el.statusMotion, 'Checking…', 'info');
      setStatus(el.statusStability, '0.0s / 5.0s', 'info');
      setStatus(el.statusOcr, 'Idle', 'muted');
      setStatus(el.statusAudio, 'Waiting', 'muted');
      setStatus(el.statusDuplicate, 'None', 'muted');
      setExtractStatus('Stabilizing', 'info');
      setExtractedLoading('Waiting for a stable page…', 'Hold the page steady for 5 seconds. Simulated OCR starts when the timer reaches 5.0s.');
      if (el.statPage) el.statPage.textContent = `Page ${state.pageNumber}`;
      if (el.statDuration) el.statDuration.textContent = '—';
      setProgress(0, 'Hold the page steady');
      setWorkflow({ detected: 'done', stable: 'active' }, 'Checking page stability', 'active');
      if (el.audioHint) el.audioHint.textContent = 'Keep the page steady. Reading controls unlock after verification.';
      updateTransport();

      state.motionTimer = window.setTimeout(() => {
        if (myToken !== state.token) return;
        setStatus(el.statusMotion, 'Stable', 'ok');
        state.stabilityStart = performance.now();
        state.stabilityTimer = window.setInterval(() => {
          if (myToken !== state.token) return;
          const elapsed = performance.now() - state.stabilityStart;
          const seconds = Math.min(5, elapsed / 1000);
          setStatus(el.statusStability, `${seconds.toFixed(1)}s / 5.0s`, 'info');
          if (elapsed >= 5000) {
            window.clearInterval(state.stabilityTimer);
            state.stabilityTimer = null;
            onPageStable(myToken);
          }
        }, 100);
      }, 300);
    }

    function onPageStable(myToken) {
      if (myToken !== state.token) return;
      clearTimers();
      state.token += 1;
      const tokenNow = state.token;
      state.phase = 'ocr';

      setStatus(el.statusStability, '5.0s / 5.0s', 'ok');
      setStatus(el.statusMotion, 'Stable', 'ok');
      setStatus(el.statusPage, `Page ${state.pageNumber} stable`, 'ok');
      setStatus(el.statusOcr, 'Processing…', 'info', true);
      setOverlay('stable', `Page ${state.pageNumber} stable · extracting text…`);
      setExtractStatus('Extracting', 'info');
      setExtractedLoading('Extracting text (simulated OCR)…', 'The page is stable. Demo text is being prepared and confidence marks are added.');
      setProgress(0, 'Extracting text');
      setWorkflow({ detected: 'done', stable: 'done', extracted: 'active' }, 'Extracting text', 'active');
      updateTransport();

      state.ocrTimer = window.setTimeout(() => {
        if (tokenNow !== state.token) return;
        onTextExtracted(tokenNow);
      }, 1100);
    }

    function onTextExtracted(myToken) {
      if (myToken !== state.token) return;
      state.token += 1;
      const tokenNow = state.token;

      renderCurrentPageContent();
      setStatus(el.statusOcr, 'Verifying…', 'info', true);
      setOverlay('stable', `Page ${state.pageNumber} stable · verifying text…`);
      setExtractStatus('Extracted', 'info');
      if (el.statDuration) el.statDuration.textContent = '—';
      setProgress(0, 'Verifying text');
      setWorkflow({ detected: 'done', stable: 'done', extracted: 'done', verified: 'active' }, 'Verifying text', 'active');

      state.verifyTimer = window.setTimeout(() => {
        if (tokenNow !== state.token) return;
        onTextVerified(tokenNow);
      }, 750);
    }

    function onTextVerified(myToken) {
      if (myToken !== state.token) return;
      clearTimers();
      state.token += 1;
      state.phase = 'reading';
      state.audioState = 'loaded';
      state.duplicate = null;
      hideDuplicateAlert();
      hideWaiting();

      setStatus(el.statusOcr, 'Verified', 'ok');
      setStatus(el.statusPage, `Page ${state.pageNumber}`, 'ok');
      setOverlay('captured', `Page ${state.pageNumber} captured · reading aloud`);
      setExtractStatus('Verified', 'success');
      setProgress(0, 'Starting audio');
      setWorkflow({ detected: 'done', stable: 'done', extracted: 'done', verified: 'done', reading: 'active', next: 'pending' }, 'Reading aloud', 'active');
      if (el.statPage) el.statPage.textContent = `Page ${state.pageNumber}`;
      updateTransport();
      prepareCurrentAudio(true);
    }

    function enterWaiting() {
      state.phase = 'waiting';
      state.audioState = 'ended';
      state.duplicate = null;
      hideDuplicateAlert();
      setStatus(el.statusAudio, 'Finished', 'ok');
      setStatus(el.statusPage, `Page ${state.pageNumber}`, 'ok');
      setStatus(el.statusDuplicate, 'None', 'muted');
      setExtractStatus('Verified', 'success');
      setProgress(100, 'Waiting for next page');
      setWorkflow({ detected: 'done', stable: 'done', extracted: 'done', verified: 'done', reading: 'done', next: 'waiting' }, 'Waiting for next page', 'waiting');
      setOverlay('captured', `Page ${state.pageNumber} read · waiting for next page`);
      if (el.audioHint) el.audioHint.textContent = `Page ${state.pageNumber} is finished. Turn the page in front of the camera, or use Simulate next page.`;
      showWaiting('Waiting for next page', 'Turn the page in front of the camera, or simulate it below.');
      updateTransport();
    }

    function enterDuplicate(dupPage) {
      clearTimers();
      state.token += 1;
      state.phase = 'waiting';
      state.audioState = 'ended';
      state.duplicate = dupPage;

      // Restore the current page text (it was replaced by the duplicate-check loading state).
      renderCurrentPageContent();
      renderPrevious();

      setStatus(el.statusPage, `Duplicate of Page ${dupPage}`, 'warn');
      setStatus(el.statusMotion, '—', 'muted');
      setStatus(el.statusStability, 'Skipped', 'muted');
      setStatus(el.statusOcr, 'Skipped', 'muted');
      setStatus(el.statusAudio, 'Finished', 'ok');
      setStatus(el.statusDuplicate, `Duplicate of Page ${dupPage} · skipped`, 'warn');
      setExtractStatus('Duplicate skipped', 'warning');
      setWorkflow({ detected: 'done', stable: 'done', extracted: 'done', verified: 'done', reading: 'done', next: 'waiting' }, 'Duplicate skipped · waiting', 'waiting');

      const duration = SR.estimateDuration(plainTextOf(currentPage()), SR.getSettings().readingSpeed);
      if (el.statDuration) el.statDuration.textContent = `~${SR.formatDuration(duration)}`;
      setProgress(100, 'Duplicate skipped · waiting for next page');
      setOverlay('detected', 'Duplicate page · scan skipped');
      showWaiting('Duplicate page skipped', `This page matches Page ${dupPage}. Turn to a new page, or simulate one.`);
      if (el.audioHint) el.audioHint.textContent = 'Duplicate page skipped. Waiting for the next page.';
      selectTab('current');
      showDuplicateAlert(dupPage);
      updateTransport();
      SR.toast(`Duplicate page detected. Page ${dupPage} was not extracted or read again.`, 'warning', { force: true });
    }

    function beginNextPage(options) {
      const opts = options || {};
      if (!['reading', 'waiting'].includes(state.phase)) return;

      clearTimers();
      state.token += 1;
      const myToken = state.token;
      state.phase = 'searching';
      stopActiveAudio();             // ignored by the player UI because phase is now "searching"
      state.audioState = 'stopped';
      state.duplicate = null;
      hideDuplicateAlert();
      hideWaiting();
      selectTab('current');

      setStatus(el.statusPage, opts.same ? 'Checking page…' : 'Searching…', 'info');
      setStatus(el.statusMotion, '—', 'muted');
      setStatus(el.statusStability, '0.0s / 5.0s', 'muted');
      setStatus(el.statusOcr, 'Idle', 'muted');
      setStatus(el.statusAudio, 'Stopped', 'muted');
      setStatus(el.statusDuplicate, 'None', 'muted');
      setOverlay('searching', opts.same ? 'Checking for a duplicate page…' : 'Searching for next page…');
      setWorkflow({ detected: 'active' }, opts.same ? 'Checking the page' : 'Searching for next page', 'active');
      setExtractStatus(opts.same ? 'Checking page' : 'Waiting', 'info');
      if (opts.same) {
        setExtractedLoading('Checking this page for duplicates…', 'The scanner compares the page with the one that was just read.');
      } else {
        setExtractedLoading('Searching for the next page…', 'Turn the page in front of the camera. The 5-second stability timer starts when it is detected.');
      }
      setProgress(0, opts.same ? 'Checking the page' : 'Searching for next page');
      if (el.statDuration) el.statDuration.textContent = '—';
      if (el.audioHint) el.audioHint.textContent = 'A new page is being scanned. Reading controls unlock after verification.';
      updateTransport();

      state.detectTimer = window.setTimeout(() => {
        if (myToken !== state.token) return;
        if (opts.same) {
          enterDuplicate(state.pageNumber);
          return;
        }
        state.history.push(state.pageNumber);
        const wrapped = state.pageNumber === 3;
        state.pageNumber = wrapped ? 1 : state.pageNumber + 1;
        renderPrevious();
        startDetection();
        if (wrapped) SR.toast('End of the three demo pages. Looping to Page 1.', 'info', { force: true });
      }, 950);
    }

    function restartCurrentPage() {
      clearTimers();
      state.token += 1;
      const myToken = state.token;
      state.phase = 'searching';
      stopActiveAudio();             // player UI ignores this because phase is "searching"
      state.audioState = 'stopped';
      state.duplicate = null;
      hideDuplicateAlert();
      hideWaiting();
      selectTab('current');

      setStatus(el.statusPage, 'Searching…', 'info');
      setStatus(el.statusMotion, '—', 'muted');
      setStatus(el.statusStability, '0.0s / 5.0s', 'muted');
      setStatus(el.statusOcr, 'Idle', 'muted');
      setStatus(el.statusAudio, 'Stopped', 'muted');
      setStatus(el.statusDuplicate, 'None', 'muted');
      setOverlay('searching', `Re-scanning Page ${state.pageNumber}…`);
      setWorkflow({ detected: 'active' }, 'Re-scanning page', 'active');
      setExtractStatus('Waiting', 'info');
      setExtractedLoading('Re-scanning this page…', 'Hold the page steady again for 5 seconds.');
      setProgress(0, 'Re-scanning page');
      if (el.statDuration) el.statDuration.textContent = '—';
      if (el.audioHint) el.audioHint.textContent = 'Re-scanning the current page. Reading controls are paused.';
      updateTransport();

      state.detectTimer = window.setTimeout(() => {
        if (myToken !== state.token) return;
        startDetection();
      }, 750);
    }

    function handlePreviousPage() {
      if (!['reading', 'waiting'].includes(state.phase)) return;
      if (!state.history.length) {
        SR.toast('No previous page yet. Move to the next page first.', 'info', { force: true });
        return;
      }
      clearTimers();
      state.token += 1;
      state.phase = 'searching';      // mute player UI while stopping the old audio
      stopActiveAudio();
      state.phase = 'reading';
      state.audioState = 'loaded';
      state.pageNumber = state.history.pop();
      state.duplicate = null;
      state.fallbackNotifiedFor = 0;
      hideDuplicateAlert();
      hideWaiting();
      selectTab('current');
      renderSimPreview();
      renderCurrentPageContent();
      renderPrevious();

      setOverlay('captured', `Page ${state.pageNumber} loaded from history`);
      setStatus(el.statusPage, `Page ${state.pageNumber}`, 'ok');
      setStatus(el.statusMotion, 'Stable', 'ok');
      setStatus(el.statusStability, '5.0s / 5.0s', 'ok');
      setStatus(el.statusOcr, 'Verified', 'ok');
      setStatus(el.statusDuplicate, 'None', 'muted');
      setExtractStatus('Verified', 'success');
      if (el.statPage) el.statPage.textContent = `Page ${state.pageNumber}`;
      setProgress(0, 'Starting audio');
      setWorkflow({ detected: 'done', stable: 'done', extracted: 'done', verified: 'done', reading: 'active', next: 'pending' }, 'Reading aloud', 'active');
      if (el.audioHint) el.audioHint.textContent = `Loaded Page ${state.pageNumber} from history. Reading aloud…`;
      updateTransport();
      prepareCurrentAudio(true);
    }

    function handlePlay() {
      if (!['reading', 'waiting'].includes(state.phase)) return;
      if (state.phase === 'waiting') {
        // Replay or resume the current page: leave the waiting state.
        state.phase = 'reading';
        state.duplicate = null;
        hideDuplicateAlert();
        hideWaiting();
        setStatus(el.statusPage, `Page ${state.pageNumber}`, 'ok');
        setStatus(el.statusDuplicate, 'None', 'muted');
        setExtractStatus('Verified', 'success');
        selectTab('current');
      }
      prepareCurrentAudio(true);
    }

    /* ---------- Camera ---------- */
    function handleCameraState(cameraState) {
      const map = {
        connecting: { key: 'connecting', label: 'Connecting…' },
        live: { key: 'live', label: 'Camera live' },
        simulated: { key: 'simulated', label: 'Simulated preview' },
        idle: { key: 'connecting', label: 'Connecting…' }
      };
      const view = map[cameraState] || { key: 'error', label: 'Camera issue' };
      if (el.connIndicator) el.connIndicator.dataset.state = view.key;
      if (el.connLabel) el.connLabel.textContent = view.label;

      if (cameraState === 'live') {
        setStatus(el.statusCamera, 'Live camera', 'ok');
        if (el.cameraCaptionText) el.cameraCaptionText.textContent = 'Live camera · point at one full page';
      } else if (cameraState === 'simulated') {
        setStatus(el.statusCamera, 'Simulated preview', 'warn');
        if (el.cameraCaptionText) el.cameraCaptionText.textContent = 'Simulated page preview · camera not in use';
      } else if (cameraState === 'connecting' || cameraState === 'idle') {
        setStatus(el.statusCamera, 'Requesting…', 'info', true);
        if (el.cameraCaptionText) el.cameraCaptionText.textContent = 'Requesting camera access · simulated preview shown until then';
      } else {
        setStatus(el.statusCamera, 'Unavailable', 'warn');
      }
    }

    function updateFullscreenButton() {
      if (!el.fullscreenBtn || !state.camera) return;
      const active = state.camera.isFullscreen();
      el.fullscreenBtn.setAttribute('aria-label', active ? 'Exit fullscreen' : 'Enter fullscreen');
      el.fullscreenBtn.setAttribute('title', active ? 'Exit fullscreen' : 'Fullscreen');
      el.fullscreenBtn.innerHTML = `<i data-lucide="${active ? 'minimize-2' : 'maximize-2'}"></i>`;
      SR.refreshIcons(el.fullscreenBtn);
    }

    function initCamera() {
      if (!SR.camera) return;
      state.camera = SR.camera.create({
        video: el.cameraVideo,
        stage: el.cameraStage,
        onStateChange: handleCameraState
      });

      state.camera.start().then((result) => {
        if (result && result.state === 'simulated') {
          SR.toast((result.info && result.info.message) || 'Camera access is not available. Using the simulated page preview.', 'warning', { force: true });
        }
      });

      if (el.refreshCameraBtn) {
        el.refreshCameraBtn.addEventListener('click', () => {
          if (!state.camera) return;
          el.refreshCameraBtn.classList.add('is-busy');
          el.refreshCameraBtn.disabled = true;
          state.camera.refresh().then((result) => {
            el.refreshCameraBtn.classList.remove('is-busy');
            el.refreshCameraBtn.disabled = false;
            if (result.state === 'live') SR.toast('Camera refreshed. Live video is back.', 'success', { force: true });
            else SR.toast((result.info && result.info.message) || 'Camera is still unavailable. Using the simulated page preview.', 'warning', { force: true });
          });
        });
      }

      if (el.fullscreenBtn) {
        el.fullscreenBtn.addEventListener('click', () => {
          if (!state.camera) return;
          state.camera.toggleFullscreen(el.cameraShell).then((ok) => {
            if (!ok) SR.toast('Fullscreen is not available in this browser.', 'warning', { force: true });
            updateFullscreenButton();
          });
        });
        document.addEventListener('fullscreenchange', updateFullscreenButton);
        document.addEventListener('webkitfullscreenchange', updateFullscreenButton);
        updateFullscreenButton();
      }
    }

    /* ---------- Speed and volume ---------- */
    function initAudioSettings() {
      const s = SR.getSettings();
      if (el.speedSelect) el.speedSelect.value = String(s.readingSpeed);
      if (el.volumeRange) el.volumeRange.value = String(Math.round(s.volume * 100));
      if (el.volumeValue) el.volumeValue.textContent = `${Math.round(s.volume * 100)}%`;
      SR.syncRangeFill(el.volumeRange);

      if (el.speedSelect) {
        el.speedSelect.addEventListener('change', () => {
          const speed = parseFloat(el.speedSelect.value) || 1;
          SR.saveSettings({ readingSpeed: speed });
          if (state.phase === 'reading') {
            const wasPlaying = state.audioState === 'playing';
            prepareCurrentAudio(wasPlaying);
            if (wasPlaying) SR.toast(`Speed set to ${speed}×. Restarting this page from the beginning.`, 'info', { force: true });
            else SR.toast(`Speed set to ${speed}×. Press Play to read at the new speed.`, 'info', { force: true });
          } else if (state.phase === 'waiting') {
            SR.toast(`Speed set to ${speed}×. It applies when reading starts.`, 'info', { force: true });
          } else {
            SR.toast(`Speed set to ${speed}×. It applies when reading starts.`, 'info', { force: true });
          }
        });
      }

      if (el.volumeRange) {
        el.volumeRange.addEventListener('input', () => {
          const volume = SR.clamp(Number(el.volumeRange.value) / 100, 0, 1);
          if (el.volumeValue) el.volumeValue.textContent = `${Math.round(volume * 100)}%`;
          player.setVolume(volume);
          SR.saveSettings({ volume });
        });
      }
    }

    /* ---------- Wiring ---------- */
    if (el.tabCurrent && el.tabPrevious) {
      el.tabCurrent.addEventListener('click', () => selectTab('current'));
      el.tabPrevious.addEventListener('click', () => selectTab('previous'));
      [el.tabCurrent, el.tabPrevious].forEach((tab) => {
        tab.addEventListener('keydown', (event) => {
          if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
          event.preventDefault();
          let target = tab === el.tabCurrent ? 'previous' : 'current';
          if (event.key === 'Home') target = 'current';
          if (event.key === 'End') target = 'previous';
          selectTab(target, { focus: true });
        });
      });
    }

    if (el.prevPageBtn) el.prevPageBtn.addEventListener('click', handlePreviousPage);
    if (el.playBtn) el.playBtn.addEventListener('click', handlePlay);
    if (el.pauseBtn) el.pauseBtn.addEventListener('click', () => player.pause());
    if (el.resumeBtn) el.resumeBtn.addEventListener('click', () => player.resume());
    if (el.stopBtn) el.stopBtn.addEventListener('click', () => player.stop());
    if (el.nextPageBtn) el.nextPageBtn.addEventListener('click', () => beginNextPage({ same: false }));
    if (el.simNextBtn) el.simNextBtn.addEventListener('click', () => beginNextPage({ same: false }));
    if (el.simSameBtn) el.simSameBtn.addEventListener('click', () => beginNextPage({ same: true }));
    if (el.restartScanBtn) el.restartScanBtn.addEventListener('click', restartCurrentPage);

    // Static labels that depend on the saved language.
    if (el.statLanguage) el.statLanguage.textContent = langName;
    if (el.extractLanguage) el.extractLanguage.textContent = langName;
    setWorkflow(pendingWorkflow(), 'Starting…', 'idle');
    selectTab('current');

    initAudioSettings();
    initCamera();
    beginInitialSearch();

    window.addEventListener('pagehide', () => {
      clearTimers();
      if (state.camera) state.camera.stop();
      player.destroy();
    });
  }

  document.addEventListener('DOMContentLoaded', initLiveReading);
})();
