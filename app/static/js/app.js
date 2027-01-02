(() => {
  const camera = document.getElementById("camera-feed");
  const browserCamera = document.getElementById("browser-camera");
  const browserCameraSelect = document.getElementById("browser-camera-select");
  const cameraError = document.getElementById("camera-error");
  const cameraErrorDetail = document.getElementById("camera-error-detail");
  const cameraStatus = document.getElementById("camera-status");
  const cameraDot = document.getElementById("camera-dot");
  const recognizedText = document.getElementById("recognized-text");
  const textStatus = document.getElementById("text-status");
  const languageSelect = document.getElementById("language-select");
  let currentSessionId = null;

  const player = new Audio();
  const soundButton = document.getElementById("sound-button");
  let volume = 1;

  function playAudio() {
    player.volume = volume;
    player.play().then(() => {
      soundButton.hidden = true;
    }).catch((error) => {
      // Browsers block sound until the page has been clicked once.
      if (error.name === "NotAllowedError") soundButton.hidden = false;
      else textStatus.textContent = "Could not play the voice audio";
    });
  }
  soundButton.addEventListener("click", playAudio);
  const audioQueue = [];
  function playNext() {
    if (!audioQueue.length) return;
    player.src = audioQueue.shift();
    playAudio();
  }
  player.addEventListener("ended", playNext);

  // Spoken guidance for a blind reader. Uses the voices built into Windows, so it works offline.
  const synth = window.speechSynthesis;
  const LOCALES = { en: "en-IN", ml: "ml-IN", hi: "hi-IN" };
  const lastSaid = new Map();
  let lastPage = null;

  function say(message, repeatAfterMs = 20000, language = "en") {
    if (!synth || !player.paused || synth.speaking) return; // never talk over the book
    if (Date.now() - (lastSaid.get(message) || 0) < repeatAfterMs) return;
    lastSaid.set(message, Date.now());
    const locale = LOCALES[language] || "en-IN";
    const utterance = new SpeechSynthesisUtterance(message);
    utterance.lang = locale;
    const voice = synth.getVoices().find((v) => v.lang.startsWith(locale.slice(0, 2)));
    if (voice) utterance.voice = voice;
    synth.speak(utterance);
  }

  function readWithWindowsVoice(page) {
    if (!synth || !page) return;
    const locale = LOCALES[page.language] || "en-IN";
    const voice = synth.getVoices().find((v) => v.lang.startsWith(locale.slice(0, 2)));
    if (!voice && page.language !== "en") {
      say("I could not read this page aloud. Please check the internet connection.");
      return;
    }
    synth.cancel();
    // Short pieces: long utterances stop halfway in Chrome and Edge.
    for (const piece of page.text.match(/[^.!?\u0964\n]{1,180}[.!?\u0964]?/g) || []) {
      const utterance = new SpeechSynthesisUtterance(piece);
      utterance.lang = locale;
      if (voice) utterance.voice = voice;
      synth.speak(utterance);
    }
  }

  function setCameraError(visible, detail) {
    cameraError.hidden = !visible;
    cameraError.style.display = visible ? "flex" : "none";
    if (visible && cameraErrorDetail) {
      cameraErrorDetail.textContent = detail || "Check the USB camera and backend connection.";
    }
  }

  function getCookie(name) {
    const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
    return match ? decodeURIComponent(match[1]) : "";
  }

  let streamNeedsReload = true;
  let browserMode = false;
  let browserStream = null;
  let browserStarting = false;
  let frameTimer = null;
  let frameCanvas = null;

  function stopBrowserCamera() {
    browserMode = false;
    if (frameTimer) {
      clearTimeout(frameTimer);
      frameTimer = null;
    }
    if (browserStream) {
      browserStream.getTracks().forEach((t) => t.stop());
      browserStream = null;
    }
    if (browserCamera) {
      browserCamera.srcObject = null;
      browserCamera.hidden = true;
    }
    camera.hidden = false;
  }

  async function pushBrowserFrame() {
    if (!browserMode || !browserCamera || !browserStream) return;
    if (browserCamera.readyState >= 2 && browserCamera.videoWidth > 0) {
      if (!frameCanvas) frameCanvas = document.createElement("canvas");
      const scale = Math.min(1, 1600 / browserCamera.videoWidth);
      frameCanvas.width = Math.round(browserCamera.videoWidth * scale);
      frameCanvas.height = Math.round(browserCamera.videoHeight * scale);
      const ctx = frameCanvas.getContext("2d");
      ctx.drawImage(browserCamera, 0, 0, frameCanvas.width, frameCanvas.height);
      const blob = await new Promise((resolve) => frameCanvas.toBlob(resolve, "image/jpeg", 0.8));
      if (blob && browserMode) {
        const form = new FormData();
        form.append("image", blob, "frame.jpg");
        await fetch("/api/camera/frame/", {
          method: "POST",
          credentials: "same-origin",
          headers: { "X-CSRFToken": getCookie("csrftoken") },
          body: form,
        }).catch(() => {});
      }
    }
    if (browserMode) {
      frameTimer = setTimeout(pushBrowserFrame, 450);
    }
  }

  async function populateBrowserCameras(activeTrack) {
    if (!browserCameraSelect || !navigator.mediaDevices?.enumerateDevices) return;
    const devices = await navigator.mediaDevices.enumerateDevices().catch(() => []);
    const cameras = devices.filter((d) => d.kind === "videoinput");
    if (cameras.length < 2) {
      browserCameraSelect.hidden = true;
      return;
    }
    const activeId = activeTrack?.getSettings?.().deviceId || "";
    browserCameraSelect.innerHTML = "";
    cameras.forEach((cam, idx) => {
      const opt = document.createElement("option");
      opt.value = cam.deviceId;
      opt.textContent = cam.label || `Camera ${idx + 1}`;
      if (cam.deviceId === activeId) opt.selected = true;
      browserCameraSelect.appendChild(opt);
    });
    browserCameraSelect.hidden = false;
  }

  if (browserCameraSelect) {
    browserCameraSelect.addEventListener("change", () => {
      if (browserCameraSelect.value) startBrowserCamera(browserCameraSelect.value);
    });
  }

  async function startBrowserCamera(deviceId = "") {
    if (!deviceId && (browserMode || browserStarting)) return true;
    if (browserStarting) return false;
    if (!navigator.mediaDevices?.getUserMedia || !browserCamera) {
      setCameraError(true, "No server camera found, and browser camera is not supported here.");
      cameraStatus.textContent = "Camera unavailable";
      cameraDot.classList.add("offline");
      return false;
    }
    browserStarting = true;
    try {
      if (browserStream) {
        browserStream.getTracks().forEach((t) => t.stop());
        browserStream = null;
      }
      if (frameTimer) {
        clearTimeout(frameTimer);
        frameTimer = null;
      }
      const videoConstraint = deviceId
        ? { deviceId: { exact: deviceId }, width: { ideal: 1920 }, height: { ideal: 1080 } }
        : { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 } };
      browserStream = await navigator.mediaDevices.getUserMedia({
        video: videoConstraint,
        audio: false,
      });
      if (retryTimer) {
        clearTimeout(retryTimer);
        retryTimer = null;
      }
      browserMode = true;
      camera.hidden = true;
      camera.removeAttribute("src");
      browserCamera.srcObject = browserStream;
      browserCamera.hidden = false;
      await browserCamera.play().catch(() => {});
      setCameraError(false);
      cameraStatus.textContent = "Browser camera connected";
      cameraDot.classList.remove("offline");
      if (!deviceId) {
        const found = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
        const external = found.find((d) => /usb|iriun|external|document|logitech/i.test(d.label))
          || (found.length > 1 && found.find((d) => !/integrated|built-?in|facetime|front/i.test(d.label)));
        if (external && external.deviceId !== browserStream.getVideoTracks()[0].getSettings().deviceId) {
          browserStarting = false;
          return startBrowserCamera(external.deviceId);
        }
      }
      await populateBrowserCameras(browserStream.getVideoTracks()[0]);
      pushBrowserFrame();
      return true;
    } catch (err) {
      setCameraError(
        true,
        `No server camera found, and browser camera access failed (${err?.message || "permission denied"}).`,
      );
      cameraStatus.textContent = "Camera unavailable";
      cameraDot.classList.add("offline");
      return false;
    } finally {
      browserStarting = false;
    }
  }

  const isLocalHost = ["localhost", "127.0.0.1", "::1"].includes(location.hostname) || location.hostname.endsWith(".devtunnels.ms");
  let pollTimer = null;

  // Plugging the USB camera in later switches to it.
  navigator.mediaDevices?.addEventListener?.("devicechange", () => {
    if (!isLocalHost) { browserMode = false; startBrowserCamera(); }
  });

  function schedulePoll(delayMs = 2000) {
    if (pollTimer || browserMode) return;
    pollTimer = setTimeout(() => {
      pollTimer = null;
      pollCameraStatus();
    }, delayMs);
  }

  function applyCameraStatus(status) {
    if (!status) return;
    if (browserMode || status.mode === "browser") {
      if (browserMode) {
        setCameraError(false);
        cameraStatus.textContent = "Browser camera connected";
        cameraDot.classList.remove("offline");
      }
      return;
    }
    if (status.connected) {
      setCameraError(false);
      cameraStatus.textContent = "Camera connected";
      cameraDot.classList.remove("offline");
      if (streamNeedsReload || !camera.naturalWidth) {
        streamNeedsReload = false;
        camera.src = `/camera/stream/?t=${Date.now()}`;
      }
    } else if (status.state === "reconnecting") {
      streamNeedsReload = true;
      if (!isLocalHost && status.error && /not found|busy|no frames/i.test(status.error)) {
        startBrowserCamera();
        return;
      }
      setCameraError(true, status.error || "Camera disconnected. Reconnecting...");
      cameraStatus.textContent = "Camera disconnected — reconnecting...";
      cameraDot.classList.add("offline");
      schedulePoll(2000);
    } else if (status.state === "starting") {
      streamNeedsReload = true;
      setCameraError(false);
      cameraStatus.textContent = "Waiting for camera...";
      cameraDot.classList.remove("offline");
      schedulePoll(1000);
    } else {
      streamNeedsReload = true;
      setCameraError(true, "Camera is stopped.");
      cameraStatus.textContent = "Camera stopped";
      cameraDot.classList.add("offline");
    }
  }

  let retryTimer = null;

  function scheduleRetry(delayMs = 3000) {
    if (retryTimer) return;
    retryTimer = setTimeout(() => {
      retryTimer = null;
      startCamera();
    }, delayMs);
  }

  async function pollCameraStatus() {
    try {
      const res = await fetch("/api/camera/status/", { credentials: "same-origin" });
      if (!res.ok) return;
      const body = await res.json();
      if (body.ok) {
        applyCameraStatus(body.data);
        if (!body.data.connected) {
          schedulePoll(2000);
        }
      }
    } catch {
      // ignore transient network errors during polling
    }
  }

  // The backend owns the USB camera through OpenCV and serves this MJPEG stream.
  // No browser getUserMedia(), sample image, or placeholder OCR text is used.
  async function startCamera() {
    if (browserMode) return;
    setCameraError(false);
    cameraStatus.textContent = "Connecting to camera";
    cameraDot.classList.remove("offline");

    if (!isLocalHost) return startBrowserCamera(); // a hosted server has no camera
    try {
      const res = await fetch("/api/camera/start/", {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": getCookie("csrftoken") },
      });
      const body = await res.json().catch(() => null);
      if (!res.ok || !body?.ok) {
        const isBusy = body?.error?.code === "camera_busy";
        const message = body?.error?.message || `Camera start failed (HTTP ${res.status}).`;
        streamNeedsReload = true;
        setCameraError(true, message);
        cameraStatus.textContent = isBusy ? "Camera busy (in use)" : (body?.error?.message || "Camera unavailable");
        cameraDot.classList.add("offline");
        scheduleRetry();
        return;
      }
      applyCameraStatus(body.data);
      if (body.data?.connected) {
        streamNeedsReload = false;
        camera.src = `/camera/stream/?t=${Date.now()}`;
      } else {
        setTimeout(pollCameraStatus, 1000);
      }
    } catch (err) {
      setCameraError(true, `Could not reach backend: ${err?.message || "network error"}`);
      cameraStatus.textContent = "Camera unavailable";
      cameraDot.classList.add("offline");
      scheduleRetry();
    }
  }

  camera.addEventListener("load", () => {
    setCameraError(false);
    cameraStatus.textContent = "Camera connected";
    cameraDot.classList.remove("offline");
  });
  camera.addEventListener("error", () => {
    if (browserMode) return;
    setCameraError(true, "Camera stream failed to load from /camera/stream/.");
    cameraStatus.textContent = "Camera unavailable";
    cameraDot.classList.add("offline");
    pollCameraStatus();
    scheduleRetry();
  });

  startCamera();

  const protocol = location.protocol === "https:" ? "wss" : "ws";
  let socket = null;

  function startReading() {
    if (socket?.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ event: "start_reading", session_id: null, data: {} }));
    }
  }
  setInterval(startReading, 10000); // harmless while running; restarts a stopped reader

  function connect() {
  socket = new WebSocket(`${protocol}://${location.host}/ws/reader/`);

  socket.addEventListener("open", () => {
    textStatus.textContent = "Connected — waiting for recognized text";
    say("Smart Read is ready. Place your book under the camera.", 60000);
    startReading();
    if (!browserMode && !camera.naturalWidth) startCamera();
  });
  socket.addEventListener("message", (event) => {
    try {
      const message = JSON.parse(event.data);
      if (message.session_id) currentSessionId = message.session_id;
      const kind = message.event || message.type;
      if (typeof message.data?.volume === "number") volume = message.data.volume;
      if (["stopped", "paused"].includes(message.data?.state)) { audioQueue.length = 0; player.pause(); }
      if (kind === "audio_ready" && message.data?.audio_url) {
        synth?.cancel();
        audioQueue.push(message.data.audio_url);
        new Audio(message.data.audio_url).preload = "auto";
        if (player.paused || player.ended) playNext();
      } else if (kind === "voice_feedback" && message.data) {
        const fb = message.data;
        if (fb.kind === "page_finished" && fb.message) {
          textStatus.textContent = fb.message;
        }
        if (fb.audio_url) {
          synth?.cancel();
          player.src = fb.audio_url;
          playAudio();
        } else if (fb.message) {
          const isPageCue = fb.kind === "next_page" || fb.kind === "page_finished" || fb.kind === "missing_text";
          say(fb.message, isPageCue ? 1500 : 20000, fb.language || "en");
        }
      } else if (kind === "camera_status") {
        applyCameraStatus(message.data);
        if (message.data?.state === "reconnecting") say("The camera is not connected. Please check the camera cable.");
      } else if (kind === "ocr_result" && typeof message.data?.text === "string") {
        recognizedText.textContent = message.data.text;
        lastPage = { text: message.data.text, language: message.data.language };
        if (languageSelect && message.data.language && languageSelect.value !== message.data.language) {
          languageSelect.value = message.data.language;
        }
        const meta = [];
        if (message.data.language) meta.push(message.data.language);
        if (message.data.engine || message.data.provider) meta.push(message.data.engine || message.data.provider);
        if (typeof message.data.confidence === "number") {
          meta.push(`${Math.round(message.data.confidence * 100)}%`);
        }
        textStatus.textContent = meta.length ? `Recognized (${meta.join(" • ")})` : "Text recognized";
      } else if (kind === "image_quality" && message.data?.message) {
        textStatus.textContent = message.data.message;
        say(message.data.message);
      } else if (kind === "ocr_started") {
        textStatus.textContent = "Recognizing text...";
      } else if (kind === "capture_status") {
        if (message.data?.status === "no_text") {
          textStatus.textContent = "No readable text found on page";
          say("I cannot read this page. Move the book a little and hold it still.");
        } else if (message.data?.status === "duplicate") {
          textStatus.textContent = "Same page already recognized — turn to next page";
          say("I have read this page. Please turn the page.");
        }
      } else if (kind === "reading_status" && message.data?.state) {
        const labels = {
          checking_stability: "Hold page steady...",
          waiting_for_page: "Waiting for textbook page...",
          waiting_for_page_turn: "Turn to the next page when ready",
          validating_image: "Checking image quality...",
          ocr_processing: "Recognizing text...",
        };
        if (labels[message.data.state]) {
          textStatus.textContent = labels[message.data.state];
        }
        const prompts = {
          waiting_for_page: "Place your book under the camera and hold it still.",
          waiting_for_page_turn: "Please turn the page.",
          ocr_processing: "Reading the page. Please wait.",
        };
        if (prompts[message.data.state]) say(prompts[message.data.state], 45000);
      } else if (kind === "error") {
        textStatus.textContent = message.data?.message || "Text recognition temporarily unavailable";
        // The online voice failed after the page was recognized: use the Windows voice.
        if (message.data?.code === "processing_failed" && lastPage) {
          readWithWindowsVoice(lastPage);
          lastPage = null;
        } else {
          say(message.data?.message || "Something went wrong. I will try again.");
        }
      }
    } catch (error) {
      console.error("Could not parse reader event", error);
    }
  });
  socket.addEventListener("close", () => {
    textStatus.textContent = "Reader service disconnected";
    say("The reader has stopped. Trying to reconnect.");
    setTimeout(connect, 3000);
  });
  }

  if (languageSelect) {
    languageSelect.addEventListener("change", () => {
      const lang = languageSelect.value;
      if (socket?.readyState === WebSocket.OPEN && currentSessionId) {
        socket.send(JSON.stringify({ event: "set_language", session_id: currentSessionId, data: { language: lang } }));
      } else {
        fetch("/api/preferences/", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": getCookie("csrftoken") },
          body: JSON.stringify({ language: lang }),
        }).catch(() => {});
      }
      say(`Language set to ${lang === "ml" ? "Malayalam" : lang === "hi" ? "Hindi" : "English"}.`, 1000, lang);
    });
  }

  connect();
})();
