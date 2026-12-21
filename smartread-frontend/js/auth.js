/* ==========================================================================
   SmartRead AI · auth.js
   Login / Sign up toggle, inline validation, password visibility, demo
   login, signup and guest session. No real authentication is performed.
   ========================================================================== */
(function () {
  'use strict';

  const SR = window.SR;
  if (!SR) return;

  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  const USERNAME_RE = /^[A-Za-z0-9_]{3,24}$/;

  function displayNameFrom(identity) {
    const base = identity.includes('@') ? identity.split('@')[0] : identity;
    const words = base.replace(/[._-]+/g, ' ').trim().split(/\s+/).filter(Boolean);
    if (!words.length) return 'Reader';
    return words.map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(' ').slice(0, 40);
  }

  function setError(input, errorEl, message) {
    if (message) {
      input.setAttribute('aria-invalid', 'true');
      errorEl.textContent = message;
    } else {
      input.removeAttribute('aria-invalid');
      errorEl.textContent = '';
    }
  }

  function showNotice(el, type, message) {
    if (!el) return;
    if (!message) { el.innerHTML = ''; return; }
    const icons = { info: 'info', success: 'circle-check', warning: 'triangle-alert', error: 'circle-x' };
    el.innerHTML = `<div class="inline-alert inline-alert--${type}" role="status"><i data-lucide="${icons[type] || 'info'}"></i><div>${SR.escapeHtml(message)}</div></div>`;
    SR.refreshIcons(el);
  }

  function initAuth() {
    const switchEl = document.getElementById('authSwitch');
    const formsEl = document.getElementById('authForms');
    const loginForm = document.getElementById('loginForm');
    const signupForm = document.getElementById('signupForm');
    if (!switchEl || !formsEl || !loginForm || !signupForm) return;

    const modeButtons = Array.from(switchEl.querySelectorAll('[data-auth-mode]'));
    const noticeEl = document.getElementById('authNotice');
    const forgotBtn = document.getElementById('forgotBtn');
    const forgotNotice = document.getElementById('forgotNotice');
    const guestBtn = document.getElementById('guestBtn');
    const rememberMe = document.getElementById('rememberMe');
    const loginIdentity = document.getElementById('loginIdentity');
    const loginPassword = document.getElementById('loginPassword');
    const signupUsername = document.getElementById('signupUsername');
    const signupPassword = document.getElementById('signupPassword');
    const signupConfirm = document.getElementById('signupConfirm');
    const loginSubmit = document.getElementById('loginSubmit');
    const signupSubmit = document.getElementById('signupSubmit');

    let currentMode = 'login';
    let busy = false;

    /* ---------- Mode switch with height animation ---------- */
    function setMode(mode, options) {
      const opts = options || {};
      if (mode !== 'login' && mode !== 'signup') return;
      const apply = () => {
        currentMode = mode;
        switchEl.dataset.mode = mode;
        modeButtons.forEach((btn) => {
          const active = btn.dataset.authMode === mode;
          btn.setAttribute('aria-selected', String(active));
          btn.tabIndex = active ? 0 : -1;
        });
        loginForm.classList.toggle('is-active', mode === 'login');
        signupForm.classList.toggle('is-active', mode === 'signup');
        loginForm.setAttribute('aria-hidden', String(mode !== 'login'));
        signupForm.setAttribute('aria-hidden', String(mode !== 'signup'));
        loginForm.inert = mode !== 'login';
        signupForm.inert = mode !== 'signup';
      };

      if (SR.prefersReducedMotion() || !formsEl.offsetHeight) {
        apply();
        formsEl.style.height = '';
      } else {
        const startHeight = formsEl.offsetHeight;
        formsEl.style.height = `${startHeight}px`;
        apply();
        const targetHeight = mode === 'login' ? loginForm.offsetHeight : signupForm.offsetHeight;
        // Force a reflow, then animate to the new natural height.
        void formsEl.offsetHeight;
        formsEl.style.height = `${targetHeight}px`;
        window.setTimeout(() => {
          if (currentMode === mode) formsEl.style.height = '';
        }, 340);
      }

      if (forgotNotice) forgotNotice.hidden = true;
      if (forgotBtn) forgotBtn.setAttribute('aria-expanded', 'false');
      if (opts.focus !== false) {
        const firstField = mode === 'login' ? loginIdentity : signupUsername;
        window.setTimeout(() => { if (firstField) firstField.focus(); }, opts.focusDelay || 40);
      }
    }

    modeButtons.forEach((btn) => {
      btn.addEventListener('click', () => {
        if (busy) return;
        setMode(btn.dataset.authMode);
      });
      btn.addEventListener('keydown', (event) => {
        if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
        event.preventDefault();
        const nextMode = btn.dataset.authMode === 'login' ? 'signup' : 'login';
        const nextBtn = modeButtons.find((b) => b.dataset.authMode === nextMode);
        setMode(nextMode, { focus: false });
        if (nextBtn) nextBtn.focus();
      });
    });

    /* ---------- Initial state, remembered identity, notices ---------- */
    const remembered = SR.storage.get(SR.STORAGE_KEYS.remember, null);
    if (remembered && typeof remembered.identity === 'string') {
      loginIdentity.value = remembered.identity;
      if (rememberMe) rememberMe.checked = true;
    }

    let reason = '';
    let nextParam = '';
    try {
      const params = new URLSearchParams(window.location.search);
      reason = params.get('reason') || '';
      nextParam = params.get('next') || '';
    } catch (error) { /* ignore */ }

    if (reason === 'auth') {
      showNotice(noticeEl, 'info', 'Please log in or continue as a guest to open that page.');
    } else if (reason === 'logout') {
      showNotice(noticeEl, 'success', 'You have been signed out. Your demo preferences are still saved.');
    }

    // Start on login unless the URL asks for signup.
    setMode(new URLSearchParams(window.location.search).get('mode') === 'signup' ? 'signup' : 'login', { focus: false });

    /* ---------- Password visibility toggles ---------- */
    document.querySelectorAll('[data-toggle-password]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = document.getElementById(btn.dataset.togglePassword);
        if (!target) return;
        const reveal = target.type === 'password';
        target.type = reveal ? 'text' : 'password';
        btn.setAttribute('aria-label', reveal ? 'Hide password' : 'Show password');
        btn.setAttribute('aria-pressed', String(reveal));
        btn.innerHTML = `<i data-lucide="${reveal ? 'eye-off' : 'eye'}"></i>`;
        SR.refreshIcons(btn);
        target.focus({ preventScroll: true });
      });
    });

    /* ---------- Login validation ---------- */
    function validateLogin() {
      const identity = loginIdentity.value.trim();
      const password = loginPassword.value;
      let firstInvalid = null;

      if (!identity) {
        setError(loginIdentity, document.getElementById('loginIdentityError'), 'Enter your email or username.');
        firstInvalid = firstInvalid || loginIdentity;
      } else if (identity.includes('@') && !EMAIL_RE.test(identity)) {
        setError(loginIdentity, document.getElementById('loginIdentityError'), 'Enter a valid email address, such as name@example.com.');
        firstInvalid = firstInvalid || loginIdentity;
      } else if (!identity.includes('@') && identity.length < 3) {
        setError(loginIdentity, document.getElementById('loginIdentityError'), 'Username must be at least 3 characters.');
        firstInvalid = firstInvalid || loginIdentity;
      } else {
        setError(loginIdentity, document.getElementById('loginIdentityError'), '');
      }

      if (!password) {
        setError(loginPassword, document.getElementById('loginPasswordError'), 'Enter your password.');
        firstInvalid = firstInvalid || loginPassword;
      } else if (password.length < 6) {
        setError(loginPassword, document.getElementById('loginPasswordError'), 'Password must be at least 6 characters.');
        firstInvalid = firstInvalid || loginPassword;
      } else {
        setError(loginPassword, document.getElementById('loginPasswordError'), '');
      }

      return firstInvalid;
    }

    [loginIdentity, loginPassword].forEach((input) => {
      input.addEventListener('input', () => {
        if (input.getAttribute('aria-invalid') === 'true') {
          setError(input, document.getElementById(`${input.id}Error`), '');
        }
      });
    });

    loginForm.addEventListener('submit', (event) => {
      event.preventDefault();
      if (busy) return;
      const invalid = validateLogin();
      if (invalid) {
        invalid.focus();
        loginForm.classList.remove('shake');
        void loginForm.offsetWidth;
        loginForm.classList.add('shake');
        return;
      }

      busy = true;
      loginSubmit.disabled = true;
      loginSubmit.classList.add('is-loading');

      const identity = loginIdentity.value.trim();
      // Remember me stores only the identifier, never the password.
      if (rememberMe && rememberMe.checked) {
        SR.storage.set(SR.STORAGE_KEYS.remember, { identity });
      } else {
        SR.storage.remove(SR.STORAGE_KEYS.remember);
      }

      window.setTimeout(() => {
        SR.saveSession({
          name: displayNameFrom(identity),
          username: identity.includes('@') ? identity.split('@')[0] : identity,
          email: identity.includes('@') ? identity : `${identity}@demo.smartread.local`,
          role: 'demo'
        });
        const allowedNext = ['readiness.html', 'dashboard.html', 'live-reading.html', 'about.html', 'faq.html', 'settings.html'];
        const destination = allowedNext.includes(nextParam) ? nextParam : 'readiness.html';
        window.location.href = destination;
      }, 480);
    });

    /* ---------- Sign up validation ---------- */
    function validateSignup() {
      const username = signupUsername.value.trim();
      const password = signupPassword.value;
      const confirm = signupConfirm.value;
      let firstInvalid = null;

      if (!username) {
        setError(signupUsername, document.getElementById('signupUsernameError'), 'Choose a username.');
        firstInvalid = firstInvalid || signupUsername;
      } else if (!USERNAME_RE.test(username)) {
        setError(signupUsername, document.getElementById('signupUsernameError'), 'Use 3–24 letters, numbers or underscores. No spaces.');
        firstInvalid = firstInvalid || signupUsername;
      } else {
        setError(signupUsername, document.getElementById('signupUsernameError'), '');
      }

      if (!password) {
        setError(signupPassword, document.getElementById('signupPasswordError'), 'Create a password.');
        firstInvalid = firstInvalid || signupPassword;
      } else if (password.length < 8) {
        setError(signupPassword, document.getElementById('signupPasswordError'), 'Password must be at least 8 characters.');
        firstInvalid = firstInvalid || signupPassword;
      } else if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) {
        setError(signupPassword, document.getElementById('signupPasswordError'), 'Include at least one letter and one number.');
        firstInvalid = firstInvalid || signupPassword;
      } else {
        setError(signupPassword, document.getElementById('signupPasswordError'), '');
      }

      if (!confirm) {
        setError(signupConfirm, document.getElementById('signupConfirmError'), 'Enter your password again.');
        firstInvalid = firstInvalid || signupConfirm;
      } else if (confirm !== password) {
        setError(signupConfirm, document.getElementById('signupConfirmError'), 'Passwords do not match.');
        firstInvalid = firstInvalid || signupConfirm;
      } else {
        setError(signupConfirm, document.getElementById('signupConfirmError'), '');
      }

      return firstInvalid;
    }

    [signupUsername, signupPassword, signupConfirm].forEach((input) => {
      input.addEventListener('input', () => {
        if (input.getAttribute('aria-invalid') === 'true') {
          setError(input, document.getElementById(`${input.id}Error`), '');
        }
      });
    });

    signupForm.addEventListener('submit', (event) => {
      event.preventDefault();
      if (busy) return;
      const invalid = validateSignup();
      if (invalid) {
        invalid.focus();
        signupForm.classList.remove('shake');
        void signupForm.offsetWidth;
        signupForm.classList.add('shake');
        return;
      }

      busy = true;
      signupSubmit.disabled = true;
      signupSubmit.classList.add('is-loading');

      const username = signupUsername.value.trim();
      window.setTimeout(() => {
        SR.saveSession({
          name: displayNameFrom(username),
          username,
          email: `${username}@demo.smartread.local`,
          role: 'demo'
        });
        window.location.href = 'readiness.html';
      }, 520);
    });

    /* ---------- Forgot password (demo notice) ---------- */
    if (forgotBtn && forgotNotice) {
      forgotBtn.setAttribute('aria-expanded', 'false');
      forgotBtn.addEventListener('click', () => {
        const willShow = forgotNotice.hidden;
        forgotNotice.hidden = !willShow;
        forgotBtn.setAttribute('aria-expanded', String(willShow));
        if (willShow) {
          forgotNotice.innerHTML = '<div class="inline-alert inline-alert--info" role="status"><i data-lucide="info"></i><div><strong>Demo only.</strong> Password recovery is not connected to a server. Use any valid demo email or username with a password of 6+ characters, or continue as a guest.</div></div>';
          SR.refreshIcons(forgotNotice);
          SR.toast('Password recovery is not available in this demo.', 'info');
          loginIdentity.focus();
        }
      });
    }

    /* ---------- Continue as Guest ---------- */
    if (guestBtn) {
      guestBtn.addEventListener('click', () => {
        if (busy) return;
        busy = true;
        guestBtn.disabled = true;
        guestBtn.classList.add('is-loading');
        window.setTimeout(() => {
          SR.saveSession({
            name: 'Guest Reader',
            username: 'guest',
            email: 'guest@demo.smartread.local',
            role: 'guest'
          });
          window.location.href = 'readiness.html';
        }, 360);
      });
    }

    // Expose a tiny API for keyboard / future use.
    SR.authUI = { setMode };
  }

  document.addEventListener('DOMContentLoaded', initAuth);
})();
