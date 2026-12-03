(() => {
  if (window.parent === window) return;
  const studioOrigin = new URL(document.URL).origin;
  const report = () => {
    const cc = document.getElementById('bCC');
    const timings = typeof TIMINGS === 'undefined' ? {} : TIMINGS;
    const supported = !!cc && typeof ENGINE !== 'undefined' && typeof ENGINE.setCaptions === 'function';
    const hasCues = timing => Array.isArray(timing?.cues) && timing.cues.some(cue => typeof cue?.[1] === 'string' && cue[1].trim());
    const available = Object.values(timings).some(hasCues);
    const beat = !supported || typeof BEATS === 'undefined' ? null : BEATS[ENGINE.P.i];
    const current = beat ? hasCues(timings[beat.id]) : false;
    parent.postMessage({type:'studio:captions', supported, available, current, enabled:cc?.getAttribute('aria-pressed') === 'true'}, studioOrigin);
  };
  window.addEventListener('message', event => {
    if (event.source !== parent || event.origin !== studioOrigin || event.data?.type !== 'studio:set-captions' || typeof event.data.enabled !== 'boolean') return;
    if (typeof ENGINE !== 'undefined' && typeof ENGINE.setCaptions === 'function') ENGINE.setCaptions(event.data.enabled, false);
    report();
  });
  // Sandboxed generated works cannot be read by Studio; report only caption state.
  setInterval(report, 500);
  report();
})();
