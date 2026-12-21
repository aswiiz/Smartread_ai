/* ==========================================================================
   SmartRead AI · camera.js
   Camera access for Live Reading: getUserMedia with a simulated fallback,
   device selection, refresh and fullscreen helpers.
   Exposes: SR.camera.create(options)
   ========================================================================== */
(function () {
  'use strict';

  const SR = window.SR;
  if (!SR) return;

  function cameraErrorMessage(error) {
    const name = (error && error.name) || '';
    if (name === 'NotAllowedError' || name === 'SecurityError' || name === 'PermissionDeniedError') {
      return { reason: 'denied', message: 'Camera permission was denied or blocked. Showing a simulated page preview instead.' };
    }
    if (name === 'NotFoundError' || name === 'DevicesNotFoundError' || name === 'OverconstrainedError') {
      return { reason: 'notfound', message: 'No usable camera was found. Showing a simulated page preview instead.' };
    }
    if (name === 'NotReadableError' || name === 'TrackStartError' || name === 'AbortError') {
      return { reason: 'busy', message: 'The camera is busy or could not start. Close other camera apps or try Refresh. Showing a simulated preview.' };
    }
    return { reason: 'error', message: 'The camera could not start in this browser. Showing a simulated page preview instead.' };
  }

  function createCamera(options) {
    const opts = options || {};
    const video = opts.video;
    const stage = opts.stage;
    const onStateChange = typeof opts.onStateChange === 'function' ? opts.onStateChange : function () {};

    let stream = null;
    let state = 'idle';
    let info = {};
    let token = 0;

    function emit(nextState, details) {
      state = nextState;
      info = details || {};
      if (stage) stage.dataset.view = nextState === 'live' ? 'live' : 'simulated';
      onStateChange(nextState, info);
    }

    function stopTracks() {
      if (stream) {
        try { stream.getTracks().forEach((track) => track.stop()); } catch (error) { /* ignore */ }
        stream = null;
      }
      if (video) {
        try { video.pause(); } catch (error) { /* ignore */ }
        video.srcObject = null;
        video.hidden = true;
        video.removeAttribute('src');
      }
    }

    function buildConstraints(useDevice) {
      const base = { width: { ideal: 1280 }, height: { ideal: 720 } };
      if (useDevice) return { audio: false, video: Object.assign({ deviceId: { ideal: useDevice } }, base) };
      return { audio: false, video: Object.assign({ facingMode: { ideal: 'environment' } }, base) };
    }

    async function start() {
      token += 1;
      const myToken = token;

      if (video) video.hidden = true;
      if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== 'function') {
        emit('simulated', { reason: 'unavailable', message: 'This browser does not support camera access. Showing a simulated page preview instead.' });
        return { state, info };
      }

      emit('connecting', {});

      const settings = SR.getSettings();
      const preferredId = settings.cameraId || '';
      let mediaStream = null;
      let lastError = null;

      try {
        mediaStream = await navigator.mediaDevices.getUserMedia(buildConstraints(preferredId));
      } catch (error) {
        lastError = error;
        // A saved device may be gone or busy. Retry once with the default camera.
        if (preferredId && !['NotAllowedError', 'SecurityError', 'PermissionDeniedError'].includes(error && error.name)) {
          try {
            mediaStream = await navigator.mediaDevices.getUserMedia(buildConstraints(''));
            lastError = null;
          } catch (retryError) {
            lastError = retryError;
          }
        }
      }

      if (myToken !== token) {
        // A newer start/stop call won the race; release this stream.
        if (mediaStream) {
          try { mediaStream.getTracks().forEach((track) => track.stop()); } catch (error) { /* ignore */ }
        }
        return { state, info };
      }

      if (!mediaStream) {
        const mapped = cameraErrorMessage(lastError);
        emit('simulated', mapped);
        return { state, info };
      }

      stopTracks();
      stream = mediaStream;
      if (video) {
        video.srcObject = stream;
        video.hidden = false;
        try { await video.play(); } catch (error) { /* autoplay is allowed for muted inline video; ignore */ }
      }
      emit('live', { deviceId: (stream.getVideoTracks()[0] && stream.getVideoTracks()[0].getSettings().deviceId) || preferredId || '' });
      return { state, info };
    }

    async function refresh() {
      stopTracks();
      emit('connecting', {});
      return start();
    }

    function stop() {
      token += 1;
      stopTracks();
      emit('idle', {});
    }

    async function toggleFullscreen(element) {
      const target = element || stage;
      if (!target) return false;
      const active = document.fullscreenElement || document.webkitFullscreenElement || null;
      try {
        if (active) {
          if (document.exitFullscreen) await document.exitFullscreen();
          else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
          return true;
        }
        if (typeof target.requestFullscreen === 'function') {
          await target.requestFullscreen();
          return true;
        }
        if (typeof target.webkitRequestFullscreen === 'function') {
          target.webkitRequestFullscreen();
          return true;
        }
        return false;
      } catch (error) {
        return false;
      }
    }

    function isFullscreen() {
      return Boolean(document.fullscreenElement || document.webkitFullscreenElement);
    }

    return {
      start, refresh, stop, toggleFullscreen, isFullscreen,
      getState: () => state,
      getInfo: () => info
    };
  }

  SR.camera = { create: createCamera };
})();
