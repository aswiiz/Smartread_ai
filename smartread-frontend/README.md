# SmartRead AI

A real-time multilingual text-to-audio reading assistant concept that reads physical books through a camera. Built for **Malayalam, English and Hindi**.

This is a **frontend-only demo**: HTML5, CSS3, vanilla JavaScript, Google Fonts and Lucide icons. There is no Django, backend API, database or authentication server. Some browser features are real; page detection, OCR, demo pages and helper chat replies are simulated and labelled in the interface.

---

## 1. Quick start

No build step and no package install are needed.

### Option A: open the files directly

Open `index.html` in a modern browser. The boot screen finishes in about 1.3 seconds and moves to `login.html`.

### Option B: run a local static server (recommended)

Camera access (`getUserMedia`) needs a secure context. `http://localhost` counts as secure, so a local server gives the best experience:

```bash
cd smartread-frontend
python3 -m http.server 8080
# then open http://localhost:8080
```

Any static server works (`npx serve .`, VS Code Live Server, etc.). Do not open the pages through a bundler or server that rewrites paths — the pages use relative links such as `css/main.css`.

### First run

1. **Boot** (`index.html`) plays a short logo, book and waveform animation.
2. **Login** (`login.html`): choose **Continue as Guest**, or use any valid email/username and a password of 6+ characters. Sign up needs a valid username and an 8+ character password with a letter and a number.
3. **System Readiness** (`readiness.html`): six checks run and fill the overall bar. Select **Continue to Dashboard**.
4. **Dashboard**: open **Start Live Reading**, or try Upload Text / Photo.

A browser with JavaScript enabled is required. Chrome, Edge, Firefox and Safari are recommended in current versions.

---

## 2. Screens

| # | Screen | File | What it does |
|---|--------|------|--------------|
| 1 | Boot | `index.html` | Logo, animated open book, waveform, progress bar and four status messages. Redirects to auth in under 1.5s. |
| 2 | Auth | `login.html` | Login / Sign up toggle with animated height and sliding switch, show/hide password, inline validation, remember me, forgot-password demo notice, Create account and Continue as Guest. |
| 3 | System Readiness | `readiness.html` | Six cards (Camera, OCR engine, Malayalam, English, Hindi, Text-to-speech) with spinner then success / warning / failure, overall progress, Retry and Continue. |
| 4 | Dashboard | `dashboard.html` | Sidebar, mobile top nav, welcome title, Live Reading card, Upload Text, Photo, About card and FAQ card. |
| 5 | Live Reading | `live-reading.html` | Camera preview with page overlay, LIVE badge, fullscreen and refresh; status panel; extracted text tabs; progress; six-step workflow; audio controls. |
| 6 | About | `about.html` | Introduction, purpose, features, languages, how it works, accessibility benefits, hardware requirements and limitations. |
| 7 | FAQ | `faq.html` | Searchable accordion in six groups: General, Camera, OCR, Languages, Audio, Troubleshooting. 19 questions. |
| 8 | Settings | `settings.html` | Language, voice, reading speed, volume, notifications, camera selection, display preferences and voice preview. Saved to localStorage. |

The helper chat appears **only** on the login screen and the Dashboard. It uses an owl emoji button and a multicolour palette (pink, orange, violet, blue), separate from the brown and beige design system.

`readiness.html`, `dashboard.html`, `live-reading.html`, `about.html`, `faq.html` and `settings.html` are protected by a demo session guard. Without a demo session they redirect to `login.html?next=…`. Login with a `next` value returns to that page; signup and guest access go to readiness first. All guards are client-side demo code, not real security.

---

## 3. Folder structure

```
smartread-frontend/
├── index.html            Boot screen
├── login.html            Login / Sign up / Guest
├── readiness.html        System readiness checks
├── dashboard.html        Dashboard
├── live-reading.html     Live Reading
├── about.html            About
├── faq.html              FAQ
├── settings.html         Settings
├── README.md
├── assets/
│   ├── images/
│   │   ├── logo.svg              Brand mark / favicon
│   │   └── camera-reading.svg    Illustration used on auth, dashboard and about
│   ├── icons/
│   │   └── lucide.min.js         Lucide 0.468.0 UMD bundle (local copy)
│   └── fonts/
│       └── .gitkeep              Fonts load from Google Fonts; folder kept for future local files
├── css/
│   ├── main.css          Tokens, reset, components, boot, readiness, about, FAQ, settings, shell, chat
│   ├── auth.css          Login screen
│   ├── dashboard.css     Dashboard cards and tools
│   ├── live-reading.css  Live Reading layout and camera stage
│   └── responsive.css    Breakpoints and reduced-motion helpers
└── js/
    ├── app.js            SR namespace: storage, settings, session, toasts, speech player, boot, readiness
    ├── navigation.js     Guard, page transitions, sidebar, logout, profile modal, FAQ search/accordion
    ├── auth.js           Login/signup validation and demo session
    ├── dashboard.js      Upload Text, audio preview, simulated Photo OCR, read aloud
    ├── camera.js         getUserMedia, device selection, fallback, refresh, fullscreen
    ├── reading.js        Live Reading state machine, demo pages, OCR simulation, audio UI
    ├── chatbot.js        Demo helper widget with keyword replies
    └── settings.js       Settings controls, voice preview, cameras list
```

All scripts are deferred. Shared code is exposed on a single global namespace, `window.SR`.

Local CSS, JavaScript and image links end with a version query such as `?v=7` to bust browser caches. Paths stay relative and the files are unchanged.

---

## 4. Real vs simulated

| Feature | Status | Notes |
|---------|--------|-------|
| Camera video | **Real browser feature** | `navigator.mediaDevices.getUserMedia` with `facingMode: environment` and an optional saved device. If access fails or is denied, the page shows a simulated page preview. |
| Speech output | **Real browser feature when a voice exists** | Web Speech API (`speechSynthesis`). A matching voice for the selected language is required. If none exists, the player switches to a **simulated timer** with no sound and says so. |
| Preferences, remember me, demo session, chat history | **Real browser storage** | `localStorage` for settings, session and remembered identifier; `sessionStorage` for chat history. All access uses try/catch. |
| Fullscreen | **Real browser feature** | `requestFullscreen` on the camera shell, with a toast if the browser refuses. |
| Photo upload and preview | **Real browser feature** | `FileReader` preview. The image is not uploaded. The OCR text is simulated. |
| TXT / MD file loading and paste preview | **Real browser feature** | Read locally with `FileReader`. |
| Readiness: Camera, Text-to-speech | **Browser feature detection** | Checks whether the APIs exist. It does not request camera permission or test voice quality. |
| Readiness: OCR engine, Malayalam, English, Hindi | **Simulated** | Fixed demo results. The Hindi card intentionally shows a warning and the speech card warns when the API is missing. |
| Page detection and page-boundary overlay | **Simulated** | The overlay, detection delay and motion state follow demo timings, not real computer vision. |
| 5.0-second stability timer | **Simulated pipeline, real time** | Counts real elapsed time from 0.0s to 5.0s after the simulated page detection. |
| OCR text in Live Reading and Photo | **Simulated** | Fixed sample passages per language with marked low-confidence words and one unreadable-section warning per demo page. |
| Duplicate-page alert | **Simulated** | Triggered by **Scan same page** in Live Reading; it never reads the same demo page twice. |
| Chat helper | **Simulated** | Local keyword rules only. No AI service, no network request. |
| Login, signup, forgot password | **Demo** | Client-side validation only. Nothing is sent anywhere. |

### Language and voice notes

- **English (`en-IN`)**: if the browser reports no voices yet, the default system voice is tried.
- **Malayalam (`ml-IN`) and Hindi (`hi-IN`)**: a voice whose language starts with `ml` or `hi` must be installed. Otherwise the player runs simulated timing, the Live Reading status shows **Reading · simulated**, and a warning toast appears.
- The Settings voice list is filtered to voices installed for the selected language. If none are listed, the select is disabled and explained.
- Actual Web Speech voices vary by operating system and browser. Install language voice packs in the OS/browser to hear Malayalam or Hindi speech.

---

## 5. Live Reading behaviour

The engine in `js/reading.js` is a small state machine.

1. **Searching** — about 1.0s after opening (or about 0.95s after **Simulate next page**).
2. **Page Detected** — the overlay switches to the detected style and the status panel updates.
3. **Page Stable** — motion becomes “Stable” after 0.3s; the stability display counts `0.0s / 5.0s` to `5.0s / 5.0s` in 0.1s steps.
4. **Text Extracted** — after about 1.1s of simulated OCR, the Current tab shows the page text with highlighted low-confidence words and a simulated OCR warning.
5. **Text Verified** — after about 0.75s, audio starts and the transport unlocks.
6. **Reading** — Play, Pause, Resume, Stop and speed changes work on the current page. Previous reloads the last page from history.
7. **Next Page** — when audio ends, the workflow highlights **Next Page**, the status says **Finished**, and a **Waiting for next page** panel appears over the preview.

From the waiting panel:

- **Simulate next page** runs the full flow for the next demo page. Pages loop 1 → 2 → 3 → 1. The finished page moves to the **Previous** tab.
- **Scan same page** shows the duplicate-page alert: `Duplicate of Page X · skipped`. The text is not extracted again and the audio is not replayed.
- **Play** repeats the current page.
- **Restart current page** (under the preview) re-runs the scan for the page that is already on screen without adding it to history.

Other controls:

- **Refresh camera** stops any existing stream and requests the camera again. On failure it returns to the simulated preview.
- **Fullscreen** expands the camera shell. Press Escape or the button to leave.
- **Speed** during reading restarts the current page at the new speed and saves it. While paused/stopped it applies on the next Play.
- **Volume** is saved immediately and applies on the next Play. The audio panel states this.
- Camera permission prompts are handled asynchronously. The simulated preview and pipeline can run while permission is still pending; if permission is granted, live video replaces the preview.

The demo contains three pages per language. Each has a title, chapter label, three text segments with one low-confidence phrase, and one unreadable-section warning.

---

## 6. Dashboard tools

### Upload Text

- Accepts TXT and MD files up to 1 MB via drag-and-drop or the file picker. Content is read with `FileReader` and copied into the paste box (12,000 character limit).
- PDF and DOCX show a clear “planned” message instead of pretending to parse. Other file types and oversized files show errors.
- The preview updates live with word count and an estimated audio duration (150 words per minute, adjusted by speed).
- **Convert to Audio** creates a preview card with Play, Pause, Resume, Stop and a progress bar. It uses the language, voice, speed and volume from Settings.
- A new edit stops any running preview so the audio can never describe stale text.

### Photo

- Accepts JPG, PNG or WEBP up to 8 MB. Shows an image preview with **Replace** and **Remove**.
- **Extract Text** runs a 1.15s simulated OCR step and shows a demo passage in the current language, with uncertain words marked.
- **Read Aloud** uses the same saved language, voice, speed and volume. While it reads, the button changes to **Stop Reading** so playback can be stopped from the same place.
- The OCR panel is always labelled **Simulated OCR**.

---

## 7. Settings and storage

Settings saves automatically on every change and shows a “Saved” pill.

| Setting | Stored as | Applied |
|---------|-----------|---------|
| Reading language | `language` (`en-IN`, `ml-IN`, `hi-IN`) | Typeface class, Live Reading demo pages, Photo OCR sample, speech language. |
| Voice | `voice` (voice name or empty for system default) | Speech player in dashboard, Live Reading and Settings preview. |
| Reading speed | `readingSpeed` (0.75, 1, 1.25, 1.5, 2) | Speech rate and duration estimate. |
| Volume | `volume` (0–1, slider 0–100) | Speech volume. |
| Notifications | `notifications` (boolean) | When off, non-error toasts are hidden. Settings confirmations use the inline “Saved” pill. Errors and forced warnings still appear. |
| Camera | `cameraId` | `getUserMedia` device hint. Falls back to the default camera if the saved device is gone. |
| Reading text size | `textSize` (`sm`, `md`, `lg`) | `--reading-size` CSS variable for extracted text and the voice preview. |
| Highlight uncertain words | `highlightUncertain` (boolean) | Warm highlight and legend for uncertain OCR words; marks become plain text when off. |
| Reduce motion | `reduceMotion` (boolean) | Disables page fades, scan-line movement and transitions. The OS `prefers-reduced-motion` setting is always respected too. |

Storage keys:

- `smartread.settings` — JSON settings object in `localStorage`
- `smartread.session` — demo session (`name`, `username`, `email`, `role`, `createdAt`) in `localStorage`
- `smartread.remember` — remembered login identifier only in `localStorage` (never the password)
- `smartread.chat.history` — chat messages for this browser tab in `sessionStorage`

**Reset to defaults** on the Settings page removes the stored settings and reloads default values into the controls.

---

## 8. Helper chat

- Appears only on `login.html` and `dashboard.html` (`data-chat="true"` plus a page whitelist check in `chatbot.js`).
- Uses an owl emoji button, a charcoal panel with restrained burnt-orange accents and a demo notice in the header, a visible disclaimer and the welcome message.
- Opens and closes with the floating button, the close button or Escape. It closes when you follow a link to another screen, so it is never left open elsewhere.
- Welcome message, four suggested questions, text input, send button, typing indicator and session history are included.
- Replies come from ordered keyword rules covering Live Reading and duplicate pages, OCR and handwriting, languages, audio, files and privacy, settings, demo accounts, accessibility, the project and the real-vs-simulated question. Anything else gets a fallback reply that explains the limit.
- There is no network call, API key or AI model.

---

## 9. Design system and responsiveness

- One token set in `css/main.css`: colours, spacing (`--space-1`…`--space-12`), radii, typography, shadows, motion and layout sizes.
- Premium dark editorial palette: charcoal base (`#111214` background, `#0c0d0f` sidebar, `#1b1c20` cards, `#25262a` secondary surface, `#2c2d31` elevated surface), neutral text (`#f5f5f4` primary, `#a1a1aa` secondary, `#71717a` muted, `#9a9aa3` metadata) and burnt orange accents (`#f97316` primary, `#c2410c` deep, `#fdba74` light, `#303136` borders).
- Gradients are selective: primary buttons use `linear-gradient(135deg, #ea580c, #f97316)`, the Live Reading feature card uses `linear-gradient(135deg, #27170f, #42200f)`, and `linear-gradient(135deg, #7c2d12, #f97316)` is available as a highlight token. Background glows use low-opacity orange radial gradients.
- Typography: Inter (UI), Noto Sans Malayalam and Noto Sans Devanagari for reading text.
- Breakpoints in `css/responsive.css`: 1180, 1024, 900, 720, 520 and 400px.
  - **Desktop:** full sticky sidebar, multi-column dashboard and Live Reading grid.
  - **Tablet:** sidebar becomes an off-canvas drawer with a backdrop and top bar; cards use flexible columns; Live Reading stacks the text, audio, progress and workflow panels under the camera.
  - **Mobile:** compact top bar, stacked cards, 3 × 2 touch-friendly audio transport grid, full-width tabs, chat window fits the viewport, camera preview remains first and largest.
- In Live Reading the camera preview is the first and largest element at every width. On very small screens the simulated book switches from a spread to a single page.

### Accessibility

- Skip link on every page.
- Proper `<label>` elements, `aria-describedby`, inline `role="alert"` errors, `aria-invalid` on invalid fields.
- Focus-visible outlines on buttons, links, inputs, cards with inputs and switches.
- Tab lists support Left/Right/Home/End; accordion buttons support Arrow Up/Down/Home/End; collapsed panels use `inert`; the sidebar is removed from the tab order when closed.
- Dialogs (profile modal, chat) manage focus, close on Escape and return focus.
- `aria-live` regions for readiness progress, OCR state, audio state, FAQ result counts and toasts.
- Status is never shown by colour alone: it always includes text or an icon.
- Reduced motion is honoured from both the OS setting and the Settings toggle. The spinner slows down but remains visible so loading is still clear.
- All contrast is chosen for the dark surface palette; the demo has not been formally audited with assistive technology.

---

## 10. Limitations

- **OCR is not real** in either the Photo card or Live Reading. No accuracy can be measured.
- **Page detection, motion state, duplicate check and demo OCR timings are simulated.** The app does not inspect the real camera image.
- **Handwriting is not supported** and is listed as a future-OCR concern.
- **PDF and DOCX are planned only.** TXT, MD and pasted text work.
- **Audio depends on installed voices.** Malayalam and Hindi often need OS/browser voice packs. Without a matching voice, the demo runs a labelled timer with no sound.
- **Voice/speed/volume behaviour is limited by the Web Speech API.** Volume and speed are applied when a new utterance starts; they cannot be changed mid-utterance. Live Reading restarts the page when speed changes during playback.
- **Camera requires permission and a secure context.** Denied, missing or busy cameras fall back to the simulated preview.
- **Demo authentication only.** The session guard is client-side and can be bypassed. Do not use it for real accounts.
- **Storage can be blocked.** In private or restricted modes, try/catch keeps the app working without persistence.
- **Google Fonts need internet access.** Without them the app uses system fallback fonts; Devanagari and Malayalam may look different.
- **No cloud sync, no history across reloads.** Reading position, uploaded files and chat history are not persisted between visits (chat history lasts for the browser tab only).
- **Not a certified accessibility or medical tool.** It is a reading-support prototype.
- **No automated test suite** is included. Checks were done by loading the pages and exercising the flows manually in a browser.

---

## 11. Asset credits

- **Icons:** [Lucide](https://lucide.dev) 0.468.0 (ISC License), stored locally as `assets/icons/lucide.min.js` so icons work offline.
- **Fonts:** Inter, Noto Sans Malayalam and Noto Sans Devanagari via [Google Fonts](https://fonts.google.com) (SIL Open Font License).
- **Illustrations and logo:** original SVG files created for this project in `assets/images/`.
- No UI framework, CSS framework, OCR library, chatbot SDK or backend is used.
