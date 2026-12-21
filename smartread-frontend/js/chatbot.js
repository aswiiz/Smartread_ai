/* ==========================================================================
   SmartRead AI · chatbot.js
   Multicolour demo helper widget. Visible only on the auth and dashboard
   screens. Replies come from local keyword rules — no AI service, no network.
   ========================================================================== */
(function () {
  'use strict';

  const SR = window.SR;
  if (!SR) return;

  const CHAT_KEY = 'smartread.chat.history';
  const WELCOME = "Hi, I'm Ollie, the SmartRead demo helper. 🦉\nAsk me about Live Reading, OCR, languages, audio or settings. I give fixed demo answers from keyword rules — I am not an AI service.";
  const SUGGESTIONS = [
    'How does Live Reading work?',
    'Is the OCR real?',
    'Which languages are supported?',
    'How do I read a page aloud?'
  ];

  /* ---------- Keyword replies (simulated, local only) ---------- */
  const RULES = [
    {
      name: 'greeting',
      test: /\b(hi|hello|hey|namaste|vanakkam|good (morning|afternoon|evening))\b/i,
      reply: "Hello! I'm Ollie, the demo helper. 🦉 You can ask about Live Reading, OCR, languages, audio controls or settings. I only give fixed demo answers, not AI replies."
    },
    {
      name: 'thanks',
      test: /\b(thanks|thank you|great|awesome|helpful)\b/i,
      reply: "You're welcome! If you want to try the main feature, open Live Reading from the dashboard. It always offers a simulated preview if the camera is not available."
    },
    {
      name: 'live',
      test: /\b(live reading|camera|page detection|detect|stability|stable|timer|duplicate|next page|scan|book)\b/i,
      reply: "Live Reading follows six steps:\n1. Page Detected — the page boundary appears.\n2. Page Stable — motion stays low for 5.0 seconds.\n3. Text Extracted — simulated OCR prepares the text.\n4. Text Verified — low-confidence words are marked.\n5. Reading — audio starts; you control play, pause, resume, stop, speed and volume.\n6. Next Page — the app waits for a new page. If you scan the same page again, a duplicate alert appears and the page is skipped.\nCamera video is real when you allow it; detection and OCR are simulated."
    },
    {
      name: 'ocr',
      test: /\b(ocr|accuracy|accurate|blur|blurry|blurred|handwriting|handwritten|extract|recogni[sz]e|confidence|unreadable|faint|readable)\b/i,
      reply: "OCR is simulated in this demo. No real OCR engine is connected, so there is no measured accuracy. The Photo card and Live Reading return sample text.\n• Blurred or dark pages would get a clear warning instead of invented text.\n• Unclear words are highlighted so you can check them.\n• Handwriting is a planned limitation: even real OCR often struggles with cursive, and this demo does not read handwritten pages at all."
    },
    {
      name: 'languages',
      test: /\b(malayalam|english|hindi|language|languages|malayali|hindi voice|ml|hi)\b/i,
      reply: "SmartRead AI supports three languages: English, Malayalam (മലയാളം) and Hindi (हिन्दी). Change the language in Settings. The reading text then uses the right typeface: Plus Jakarta Sans for English, Noto Sans Malayalam and Noto Sans Devanagari for the Indian languages. Speech quality depends on which voices are installed on your device."
    },
    {
      name: 'audio',
      test: /\b(audio|read aloud|read-aloud|speech|voice|speed|volume|pause|resume|listen|sound|tts|text-to-speech|speak)\b/i,
      reply: "Audio uses the Web Speech API when your browser has a matching voice for the selected language. If no matching voice is installed, the demo uses a visible simulated timer instead of pretending to speak.\nUse the Live Reading audio panel for Previous, Play, Pause, Resume, Next, Stop, speed and volume. In the dashboard, paste text and select Convert to Audio for a quick preview."
    },
    {
      name: 'files',
      test: /\b(upload|file|files|pdf|docx|txt|paste|photo|image|privacy|private|data|secure|stored|server)\b/i,
      reply: "In Upload Text, TXT and MD files work up to 1 MB, and pasted text works up to 12,000 characters. PDF and DOCX are labelled as planned and are not parsed yet. The Photo card accepts JPG, PNG or WEBP up to 8 MB and returns simulated OCR text.\nEverything stays in this browser tab. No file is uploaded, because there is no server."
    },
    {
      name: 'settings',
      test: /\b(settings|preference|preferences|text size|font size|reduce motion|highlight|notification|notifications|display)\b/i,
      reply: "Settings saves your choices to localStorage in this browser: language, voice, reading speed, volume, notifications, camera and display preferences. Display options include reading text size, highlighting uncertain words and reduced motion. Open Settings from the sidebar to change them, then reload Live Reading to use the new language."
    },
    {
      name: 'account',
      test: /\b(login|log in|sign in|sign up|signup|account|guest|password|forgot|remember me|logout|log out)\b/i,
      reply: "Login and sign up are demo screens only. Any valid email or username with a 6+ character password works, and no account is sent anywhere. 'Remember me' stores only your identifier in localStorage, never your password. 'Continue as Guest' opens the same demo without an account. Logout clears the demo session but keeps your settings."
    },
    {
      name: 'accessibility',
      test: /\b(accessib\w*|blind|low vision|dyslexi\w*|disab\w*|screen reader|keyboard|elderly|older)\b/i,
      reply: "SmartRead AI is designed as a reading support: listen while you follow the lines, rest tired eyes, or hear how a new word is pronounced. The interface supports keyboard focus, visible focus rings, ARIA labels, reduced-motion settings and adjustable reading text size. It is a demo and has not been formally audited for accessibility."
    },
    {
      name: 'about',
      test: /\b(about|purpose|why|who made|project|smartread|feature|features)\b/i,
      reply: "SmartRead AI is a frontend-only demo of a multilingual reading assistant. It shows how a camera, page detection, OCR, text verification and read-aloud audio could work together for Malayalam, English and Hindi. There is no backend, database or login server. The About page explains the purpose, features and limits."
    },
    {
      name: 'demo',
      test: /\b(real|actually|fake|ai|artificial intelligence|backend|api|django|database|connect|online|internet|simulat\w*)\b/i,
      reply: "Here is what is real and what is simulated:\n• Real browser features: camera access (getUserMedia), speech synthesis and localStorage preferences.\n• Simulated: OCR text, page detection, stability motion, duplicate checks, readiness results and these chat replies.\nThere is no Django backend, API, database or AI service in this project."
    }
  ];

  const DEFAULT_REPLY = "I don't have a fixed answer for that one. This helper only matches a few keywords and is not connected to an AI service. Try asking about Live Reading, OCR, languages, audio, settings or demo accounts.";

  function findReply(text) {
    const clean = String(text || '').trim();
    for (let i = 0; i < RULES.length; i += 1) {
      if (RULES[i].test.test(clean)) return RULES[i].reply;
    }
    return DEFAULT_REPLY;
  }

  /* ---------- State ---------- */
  let messages = [];
  let isOpen = false;
  let isReplying = false;
  let replyTimer = null;
  let firstOpenDone = false;

  let fab, windowEl, messagesEl, formEl, inputEl, sendEl, closeBtn, badgeEl, typingEl;

  function timeNow() {
    try {
      return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    } catch (error) {
      return '';
    }
  }

  function loadHistory() {
    const stored = SR.storage.sessionGet(CHAT_KEY, []);
    if (Array.isArray(stored)) {
      messages = stored.filter((item) => item && (item.role === 'bot' || item.role === 'user') && typeof item.text === 'string').slice(-40);
    }
    if (!messages.length) {
      messages.push({ role: 'bot', text: WELCOME, time: timeNow() });
      saveHistory();
    }
  }

  function saveHistory() {
    SR.storage.sessionSet(CHAT_KEY, messages.slice(-40));
  }

  /* ---------- Rendering ---------- */
  function buildMessageNode(message) {
    const row = document.createElement('div');
    row.className = `chat-msg chat-msg--${message.role === 'user' ? 'user' : 'bot'}`;

    if (message.role !== 'user') {
      const avatar = document.createElement('span');
      avatar.className = 'chat-msg__avatar';
      avatar.setAttribute('aria-hidden', 'true');
      avatar.textContent = '🦉';
      row.appendChild(avatar);
    }

    const bubble = document.createElement('div');
    bubble.className = 'chat-bubble';
    bubble.textContent = message.text;
    const time = document.createElement('span');
    time.className = 'chat-msg__time';
    time.textContent = message.time || '';
    bubble.appendChild(time);
    row.appendChild(bubble);
    return row;
  }

  function renderMessages() {
    if (!messagesEl) return;
    messagesEl.innerHTML = '';
    messages.forEach((message) => messagesEl.appendChild(buildMessageNode(message)));
    scrollToBottom();
  }

  function scrollToBottom() {
    if (!messagesEl) return;
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function showTyping() {
    if (!messagesEl || typingEl) return;
    typingEl = document.createElement('div');
    typingEl.className = 'chat-msg chat-msg--bot';
    typingEl.setAttribute('aria-label', 'Demo helper is preparing a reply');
    typingEl.innerHTML = '<span class="chat-msg__avatar" aria-hidden="true">🦉</span><div class="chat-bubble"><span class="chat-typing" aria-hidden="true"><span></span><span></span><span></span></span></div>';
    messagesEl.appendChild(typingEl);
    scrollToBottom();
  }

  function hideTyping() {
    if (typingEl && typingEl.parentNode) typingEl.parentNode.removeChild(typingEl);
    typingEl = null;
  }

  function updateSendState() {
    if (!sendEl || !inputEl) return;
    sendEl.disabled = isReplying || !inputEl.value.trim();
  }

  /* ---------- Conversation ---------- */
  function addMessage(role, text) {
    messages.push({ role, text, time: timeNow() });
    if (messages.length > 40) messages = messages.slice(-40);
    saveHistory();
    if (messagesEl) {
      if (typingEl && typingEl.parentNode) messagesEl.insertBefore(buildMessageNode(messages[messages.length - 1]), typingEl);
      else messagesEl.appendChild(buildMessageNode(messages[messages.length - 1]));
      scrollToBottom();
    }
  }

  function sendMessage(rawText) {
    const text = String(rawText || '').trim();
    if (!text || isReplying) return;
    addMessage('user', text);
    if (inputEl) inputEl.value = '';
    isReplying = true;
    updateSendState();
    showTyping();

    const myTimer = window.setTimeout(() => {
      if (replyTimer !== myTimer) return;
      replyTimer = null;
      hideTyping();
      isReplying = false;
      addMessage('bot', findReply(text));
      updateSendState();
      if (inputEl && isOpen) inputEl.focus({ preventScroll: true });
    }, 620);
    replyTimer = myTimer;
  }

  function cancelPendingReply() {
    if (replyTimer !== null) {
      window.clearTimeout(replyTimer);
      replyTimer = null;
    }
    hideTyping();
    isReplying = false;
    updateSendState();
  }

  /* ---------- Open / close ---------- */
  function openChat() {
    if (!windowEl || !fab) return;
    isOpen = true;
    windowEl.hidden = false;
    fab.classList.add('is-open');
    fab.setAttribute('aria-expanded', 'true');
    fab.setAttribute('aria-label', 'Close SmartRead helper chat');
    if (badgeEl) badgeEl.hidden = true;
    firstOpenDone = true;
    scrollToBottom();
    window.setTimeout(() => { if (inputEl && isOpen) inputEl.focus({ preventScroll: true }); }, 60);
  }

  function closeChat(returnFocus) {
    if (!windowEl || !fab) return;
    isOpen = false;
    windowEl.hidden = true;
    fab.classList.remove('is-open');
    fab.setAttribute('aria-expanded', 'false');
    fab.setAttribute('aria-label', 'Open SmartRead helper chat (demo)');
    cancelPendingReply();
    if (returnFocus) fab.focus({ preventScroll: true });
  }

  /* ---------- Build widget ---------- */
  function buildWidget() {
    // Floating button uses an owl emoji and the multicolour chat palette.
    fab = document.createElement('button');
    fab.type = 'button';
    fab.className = 'chat-fab';
    fab.id = 'chatFab';
    fab.setAttribute('aria-label', 'Open SmartRead helper chat (demo)');
    fab.setAttribute('aria-expanded', 'false');
    fab.setAttribute('aria-controls', 'chatWindow');
    fab.setAttribute('title', 'Ask the demo helper');
    fab.innerHTML = '<span class="chat-fab__ring" aria-hidden="true"></span><span aria-hidden="true">🦉</span><span class="chat-fab__badge" aria-hidden="true">1</span>';
    document.body.appendChild(fab);
    badgeEl = fab.querySelector('.chat-fab__badge');

    windowEl = document.createElement('div');
    windowEl.className = 'chat-window';
    windowEl.id = 'chatWindow';
    windowEl.setAttribute('role', 'dialog');
    windowEl.setAttribute('aria-modal', 'false');
    windowEl.setAttribute('aria-labelledby', 'chatTitle');
    windowEl.hidden = true;
    windowEl.innerHTML =
      '<div class="chat-head">' +
        '<span class="chat-head__avatar" aria-hidden="true">🦉</span>' +
        '<div class="chat-head__meta">' +
          '<div class="chat-head__title" id="chatTitle">SmartRead Helper</div>' +
          '<div class="chat-head__sub">Demo helper · not an AI service</div>' +
        '</div>' +
        '<button type="button" class="chat-head__close" id="chatClose" aria-label="Close chat"><i data-lucide="x"></i></button>' +
      '</div>' +
      '<div class="chat-demo-note"><i data-lucide="info"></i><span><strong>Demo only.</strong> Replies come from local keyword rules. This chat is not connected to an AI service or the internet.</span></div>' +
      '<div class="chat-messages" id="chatMessages" role="log" aria-live="polite" aria-label="Chat messages"></div>' +
      '<div class="chat-suggestions" id="chatSuggestions" aria-label="Suggested questions"></div>' +
      '<form class="chat-form" id="chatForm" autocomplete="off">' +
        '<label class="sr-only" for="chatInput">Type your question</label>' +
        '<input class="chat-form__input" id="chatInput" name="chatInput" type="text" maxlength="300" placeholder="Ask about SmartRead AI…" autocomplete="off">' +
        '<button type="submit" class="chat-form__send" id="chatSend" aria-label="Send message" disabled><i data-lucide="send"></i></button>' +
      '</form>';
    document.body.appendChild(windowEl);
    SR.refreshIcons(windowEl);

    messagesEl = windowEl.querySelector('#chatMessages');
    formEl = windowEl.querySelector('#chatForm');
    inputEl = windowEl.querySelector('#chatInput');
    sendEl = windowEl.querySelector('#chatSend');
    closeBtn = windowEl.querySelector('#chatClose');
    const suggestionsEl = windowEl.querySelector('#chatSuggestions');

    SUGGESTIONS.forEach((question) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'chat-suggestion';
      btn.textContent = question;
      btn.addEventListener('click', () => sendMessage(question));
      suggestionsEl.appendChild(btn);
    });

    fab.addEventListener('click', () => { if (isOpen) closeChat(false); else openChat(); });
    closeBtn.addEventListener('click', () => closeChat(true));
    formEl.addEventListener('submit', (event) => {
      event.preventDefault();
      sendMessage(inputEl.value);
    });
    inputEl.addEventListener('input', updateSendState);
    windowEl.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeChat(true);
      }
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && isOpen) closeChat(true);
    });

    // Close as soon as the visitor follows a link to another screen.
    document.addEventListener('click', (event) => {
      const link = event.target.closest ? event.target.closest('a[href]') : null;
      if (link && /\.html(\?|#|$)/i.test(link.getAttribute('href') || '')) closeChat(false);
    }, true);
    window.addEventListener('pagehide', () => { closeChat(false); });
  }

  function initChatbot() {
    // Hard guard: the chat exists only on the auth and dashboard screens.
    const page = document.body.dataset.page;
    if (document.body.dataset.chat !== 'true' || !['auth', 'dashboard'].includes(page)) return;

    loadHistory();
    buildWidget();
    renderMessages();
    updateSendState();
  }

  document.addEventListener('DOMContentLoaded', initChatbot);
})();
