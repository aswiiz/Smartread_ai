/* ==========================================================================
   SmartRead AI · navigation.js
   Demo auth guard, page transitions, responsive sidebar, logout, session
   labels and the shared User Profile modal.
   ========================================================================== */
(function () {
  'use strict';

  const SR = window.SR;
  if (!SR) return;

  /* ---------- Auth guard ----------
     Runs before DOMContentLoaded (scripts are deferred), so protected pages
     do not flash their content for signed-out visitors. */
  const page = document.body ? document.body.dataset.page : '';
  const needsAuth = document.body && document.body.dataset.auth === 'required';
  if (needsAuth && !SR.getSession()) {
    SR.requireSession();
  }

  /* ---------- Session labels ---------- */
  function initialsOf(name) {
    const clean = String(name || 'Guest Reader').trim();
    const parts = clean.split(/\s+/).filter(Boolean);
    if (!parts.length) return 'G';
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }

  function refreshSessionUI() {
    const session = SR.getSession();
    if (!session) return;
    document.querySelectorAll('[data-user-name]').forEach((el) => { el.textContent = session.name; });
    document.querySelectorAll('[data-user-role]').forEach((el) => {
      el.textContent = session.role === 'guest' ? 'Guest session' : 'Demo account';
    });
    document.querySelectorAll('[data-user-initial]').forEach((el) => { el.textContent = initialsOf(session.name); });
  }

  /* ---------- Responsive sidebar ---------- */
  function initSidebar() {
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('sidebarBackdrop');
    const toggles = document.querySelectorAll('[data-action="sidebar-toggle"]');
    if (!sidebar) return;

    function setOpen(open, returnFocus) {
      sidebar.classList.toggle('is-open', open);
      document.body.classList.toggle('sidebar-open', open);
      toggles.forEach((btn) => btn.setAttribute('aria-expanded', String(open)));
      if (open) {
        const firstInside = sidebar.querySelector('a[href], button:not([disabled])');
        if (firstInside) firstInside.focus();
      } else if (returnFocus) {
        const firstToggle = toggles[0];
        if (firstToggle) firstToggle.focus();
      }
    }

    toggles.forEach((btn) => {
      btn.addEventListener('click', () => setOpen(!sidebar.classList.contains('is-open')));
    });
    if (backdrop) backdrop.addEventListener('click', () => setOpen(false, true));
    sidebar.querySelectorAll('a, button').forEach((el) => {
      el.addEventListener('click', () => {
        // Close the drawer before the page transition starts.
        if (window.matchMedia('(max-width: 1024px)').matches && !el.matches('[data-action="profile"], [data-action="logout"]')) {
          setOpen(false, false);
        }
      });
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && sidebar.classList.contains('is-open')) setOpen(false, true);
      if (event.key === 'Tab' && sidebar.classList.contains('is-open') && window.matchMedia('(max-width: 1024px)').matches) {
        // Simple focus containment inside the open drawer.
        const focusables = Array.from(sidebar.querySelectorAll('a[href], button:not([disabled])')).filter((el) => el.offsetParent !== null);
        if (!focusables.length) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    });
    window.addEventListener('resize', () => {
      if (window.innerWidth > 1024 && sidebar.classList.contains('is-open')) setOpen(false, false);
    });
  }

  /* ---------- Logout ---------- */
  function initLogout() {
    document.querySelectorAll('[data-action="logout"]').forEach((btn) => {
      btn.addEventListener('click', (event) => {
        event.preventDefault();
        SR.speech.cancelAll();
        SR.clearSession();
        leaveTo('login.html?reason=logout');
      });
    });
  }

  /* ---------- Page transitions ---------- */
  function leaveTo(url) {
    SR.speech.cancelAll();
    if (SR.prefersReducedMotion()) {
      window.location.href = url;
      return;
    }
    document.body.classList.add('is-leaving');
    window.setTimeout(() => { window.location.href = url; }, 150);
  }

  function initTransitions() {
    if (document.body.classList.contains('boot')) return;
    document.addEventListener('click', (event) => {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const link = event.target.closest ? event.target.closest('a[href]') : null;
      if (!link) return;
      if (link.target === '_blank' || link.hasAttribute('download') || link.dataset.noTransition === 'true') return;
      if (link.dataset.action === 'logout') return;
      const rawHref = link.getAttribute('href') || '';
      if (!rawHref || rawHref.startsWith('#') || rawHref.startsWith('mailto:') || rawHref.startsWith('tel:')) return;
      let url;
      try {
        url = new URL(link.href, window.location.href);
      } catch (error) { return; }
      if (url.origin !== window.location.origin) return;
      if (!/\.html$/i.test(url.pathname) && !url.pathname.endsWith('/')) return;
      // Same-page anchor links should scroll without a transition.
      if (url.pathname === window.location.pathname && url.search === window.location.search && url.hash) return;
      event.preventDefault();
      const target = url.pathname.split('/').pop() + url.search + url.hash;
      leaveTo(target);
    });
  }

  /* ---------- Shared User Profile modal ---------- */
  let lastProfileTrigger = null;

  function closeProfileModal() {
    const modal = document.getElementById('profileModal');
    if (!modal) return;
    modal.remove();
    document.body.classList.remove('modal-open');
    if (lastProfileTrigger && typeof lastProfileTrigger.focus === 'function') lastProfileTrigger.focus();
    lastProfileTrigger = null;
  }

  function openProfileModal(trigger) {
    const session = SR.getSession();
    if (!session) { SR.toast('Sign in to view your profile.', 'warning', { force: true }); return; }
    const existing = document.getElementById('profileModal');
    if (existing) existing.remove();
    lastProfileTrigger = trigger || document.activeElement;

    const settings = SR.getSettings();
    const created = session.createdAt ? new Date(session.createdAt) : new Date();
    const joined = isNaN(created.getTime()) || created.getFullYear() < 2000 ? 'Today' : created.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
    const roleLabel = session.role === 'guest' ? 'Guest session' : 'Demo account';

    const overlay = document.createElement('div');
    overlay.id = 'profileModal';
    overlay.className = 'modal';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.setAttribute('aria-labelledby', 'profileModalTitle');
    overlay.innerHTML =
      `<div class="modal__dialog" role="document">` +
        `<div class="modal__head">` +
          `<div>` +
            `<h2 class="modal__title" id="profileModalTitle">User Profile</h2>` +
            `<p class="modal__desc">Demo profile stored only in this browser.</p>` +
          `</div>` +
          `<button type="button" class="btn btn--ghost btn--icon" data-profile-close aria-label="Close profile dialog"><i data-lucide="x"></i></button>` +
        `</div>` +
        `<div class="profile-summary">` +
          `<span class="avatar" aria-hidden="true">${SR.escapeHtml(initialsOf(session.name))}</span>` +
          `<div><strong>${SR.escapeHtml(session.name)}</strong><span>${SR.escapeHtml(session.email || session.username || 'demo@smartread.local')}</span></div>` +
        `</div>` +
        `<form id="profileForm" novalidate>` +
          `<div class="field">` +
            `<label class="field__label" for="profileName">Display name</label>` +
            `<input class="input" id="profileName" name="profileName" type="text" maxlength="40" autocomplete="name" value="${SR.escapeHtml(session.name)}" aria-describedby="profileNameError" required>` +
            `<p class="field__error" id="profileNameError" role="alert"></p>` +
          `</div>` +
          `<div class="profile-meta">` +
            `<div><span>Account</span><strong>${SR.escapeHtml(roleLabel)}</strong></div>` +
            `<div><span>Language</span><strong>${SR.escapeHtml(SR.languageName(settings.language))}</strong></div>` +
            `<div><span>Member since</span><strong>${SR.escapeHtml(joined)}</strong></div>` +
            `<div><span>Storage</span><strong>This browser only</strong></div>` +
          `</div>` +
          `<div class="modal__actions">` +
            `<button type="button" class="btn btn--secondary" data-profile-close>Cancel</button>` +
            `<button type="submit" class="btn btn--primary"><i data-lucide="check"></i>Save changes</button>` +
          `</div>` +
        `</form>` +
      `</div>`;
    document.body.appendChild(overlay);
    document.body.classList.add('modal-open');
    SR.refreshIcons(overlay);

    const dialog = overlay.querySelector('.modal__dialog');
    const nameInput = overlay.querySelector('#profileName');
    const errorEl = overlay.querySelector('#profileNameError');

    overlay.addEventListener('mousedown', (event) => {
      if (event.target === overlay) closeProfileModal();
    });
    overlay.querySelectorAll('[data-profile-close]').forEach((btn) => btn.addEventListener('click', closeProfileModal));
    overlay.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') { event.preventDefault(); closeProfileModal(); return; }
      if (event.key !== 'Tab') return;
      const focusables = Array.from(dialog.querySelectorAll('button, input, [href], select, textarea')).filter((el) => !el.disabled && el.offsetParent !== null);
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    });

    nameInput.addEventListener('input', () => {
      nameInput.removeAttribute('aria-invalid');
      errorEl.textContent = '';
    });

    overlay.querySelector('#profileForm').addEventListener('submit', (event) => {
      event.preventDefault();
      const value = nameInput.value.trim().replace(/\s+/g, ' ');
      if (value.length < 2) {
        nameInput.setAttribute('aria-invalid', 'true');
        errorEl.textContent = 'Enter at least 2 characters.';
        nameInput.focus();
        return;
      }
      const updated = Object.assign({}, SR.getSession(), { name: value });
      SR.saveSession(updated);
      refreshSessionUI();
      closeProfileModal();
      SR.toast('Profile updated for this demo session.', 'success', { force: true });
    });

    window.setTimeout(() => nameInput.focus(), 30);
  }

  function initProfile() {
    document.querySelectorAll('[data-action="profile"]').forEach((btn) => {
      btn.addEventListener('click', () => openProfileModal(btn));
    });
  }

  /* ---------- FAQ: searchable accordion (faq.html) ---------- */
  function escapeRegExp(value) {
    return String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  function initFaq() {
    if (page !== 'faq') return;
    const search = document.getElementById('faqSearch');
    const clearBtn = document.getElementById('faqSearchClear');
    const resultNote = document.getElementById('faqResultNote');
    const emptyEl = document.getElementById('faqEmpty');
    const groups = Array.from(document.querySelectorAll('[data-faq-group]'));
    const items = Array.from(document.querySelectorAll('[data-faq-item]'));
    const filterBtns = Array.from(document.querySelectorAll('[data-faq-filter]'));
    if (!items.length) return;

    const state = { category: 'all' };

    // Cache original question text and the lowercase search text for each item.
    items.forEach((item) => {
      const trigger = item.querySelector('.accordion__trigger');
      const panel = item.querySelector('.accordion__panel');
      const questionEl = trigger.querySelector('.accordion__question');
      item._trigger = trigger;
      item._panel = panel;
      item._questionEl = questionEl;
      item._question = questionEl.textContent.trim();
      item._haystack = `${item._question} ${panel.textContent}`.toLowerCase();
    });

    // Category counts in the filter chips.
    const counts = { all: items.length };
    items.forEach((item) => {
      const cat = item.dataset.category;
      counts[cat] = (counts[cat] || 0) + 1;
    });
    document.querySelectorAll('[data-faq-count]').forEach((el) => {
      el.textContent = String(counts[el.dataset.faqCount] || 0);
    });

    function setOpen(item, open) {
      item.classList.toggle('is-open', open);
      item._trigger.setAttribute('aria-expanded', String(open));
      if (item._panel) item._panel.inert = !open;
    }

    function closeAll(except) {
      items.forEach((item) => { if (item !== except && item.classList.contains('is-open')) setOpen(item, false); });
    }

    function toggleItem(item, open) {
      if (open) {
        closeAll(item);
        setOpen(item, true);
      } else {
        setOpen(item, false);
      }
    }

    function highlightQuestion(text, query) {
      if (!query) return SR.escapeHtml(text);
      const parts = text.split(new RegExp(`(${escapeRegExp(query)})`, 'ig'));
      return parts.map((part) => (part.toLowerCase() === query.toLowerCase() ? `<mark>${SR.escapeHtml(part)}</mark>` : SR.escapeHtml(part))).join('');
    }

    function visibleItems() {
      return items.filter((item) => !item.hidden);
    }

    function applyFilters() {
      const query = search ? search.value.trim() : '';
      const lower = query.toLowerCase();
      let visible = 0;

      items.forEach((item) => {
        const matchesCategory = state.category === 'all' || item.dataset.category === state.category;
        const matchesQuery = !lower || item._haystack.includes(lower);
        const show = matchesCategory && matchesQuery;
        item.hidden = !show;
        item._questionEl.innerHTML = highlightQuestion(item._question, query);
        if (!show && item.classList.contains('is-open')) setOpen(item, false);
        if (show) visible += 1;
      });

      groups.forEach((group) => {
        const hasVisible = Array.from(group.querySelectorAll('[data-faq-item]')).some((item) => !item.hidden);
        group.hidden = !hasVisible;
      });

      if (resultNote) {
        if (!visible) {
          resultNote.textContent = query ? `No questions match “${query}”. Try a different word or choose another category.` : 'No questions in this category yet.';
        } else if (lower || state.category !== 'all') {
          const categoryLabels = { general: 'General', camera: 'Camera', ocr: 'OCR', languages: 'Languages', audio: 'Audio', troubleshooting: 'Troubleshooting' };
          const filterLabel = state.category === 'all' ? '' : ` in ${categoryLabels[state.category] || state.category}`;
          resultNote.textContent = `Showing ${visible} of ${items.length} question${items.length === 1 ? '' : 's'}${filterLabel}${query ? ` for “${query}”` : ''}.`;
        } else {
          resultNote.textContent = `Showing all ${items.length} questions. Choose a category or search to narrow the list.`;
        }
      }
      if (emptyEl) emptyEl.hidden = visible !== 0;
      if (clearBtn) clearBtn.hidden = !(search && search.value);

      // With a typed query and a single match, open it so the answer is visible at once.
      const shown = visibleItems();
      if (lower.length >= 2 && shown.length === 1 && !shown[0].classList.contains('is-open')) {
        setOpen(shown[0], true);
      }
    }

    items.forEach((item) => {
      item._trigger.addEventListener('click', () => toggleItem(item, !item.classList.contains('is-open')));
    });

    // Arrow-key movement between visible accordion buttons.
    document.querySelectorAll('.accordion').forEach((accordion) => {
      accordion.addEventListener('keydown', (event) => {
        if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
        const triggers = Array.from(accordion.querySelectorAll('.accordion__trigger')).filter((btn) => btn.offsetParent !== null);
        const currentIndex = triggers.indexOf(document.activeElement);
        if (currentIndex === -1) return;
        event.preventDefault();
        let nextIndex = currentIndex;
        if (event.key === 'ArrowDown') nextIndex = (currentIndex + 1) % triggers.length;
        else if (event.key === 'ArrowUp') nextIndex = (currentIndex - 1 + triggers.length) % triggers.length;
        else if (event.key === 'Home') nextIndex = 0;
        else if (event.key === 'End') nextIndex = triggers.length - 1;
        triggers[nextIndex].focus();
      });
    });

    filterBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        state.category = btn.dataset.faqFilter || 'all';
        filterBtns.forEach((other) => other.setAttribute('aria-pressed', String(other === btn)));
        applyFilters();
      });
    });

    if (search) {
      const debounced = SR.debounce(applyFilters, 120);
      search.addEventListener('input', debounced);
      search.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && search.value) {
          event.preventDefault();
          search.value = '';
          applyFilters();
        }
      });
    }
    if (clearBtn) {
      clearBtn.addEventListener('click', () => {
        if (!search) return;
        search.value = '';
        applyFilters();
        search.focus();
      });
    }

    // Open and focus an item linked from another page, for example faq.html#q-handwriting.
    function openFromHash() {
      const id = decodeURIComponent((window.location.hash || '').slice(1));
      if (!id) return;
      const item = document.getElementById(id);
      if (!item || !item.hasAttribute('data-faq-item')) return;
      state.category = 'all';
      filterBtns.forEach((btn) => btn.setAttribute('aria-pressed', String(btn.dataset.faqFilter === 'all')));
      if (search) search.value = '';
      applyFilters();
      closeAll(item);
      setOpen(item, true);
      window.setTimeout(() => {
        const reduce = SR.prefersReducedMotion();
        item.scrollIntoView({ block: 'start', behavior: reduce ? 'auto' : 'smooth' });
        item._trigger.focus({ preventScroll: true });
      }, 80);
    }

    window.addEventListener('hashchange', openFromHash);
    applyFilters();
    openFromHash();
  }

  /* ---------- Boot ---------- */
  document.addEventListener('DOMContentLoaded', () => {
    // If the guard already redirected, skip binding on a stale page.
    if (needsAuth && !SR.getSession()) return;
    refreshSessionUI();
    initSidebar();
    initLogout();
    initTransitions();
    initProfile();
    initFaq();
    document.dispatchEvent(new CustomEvent('sr:ready', { detail: { page } }));
  });
})();
