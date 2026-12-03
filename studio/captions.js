'use strict';

window.addEventListener('DOMContentLoaded', () => {
  for (const controls of document.querySelectorAll('[data-caption-player]')) {
    const frame = document.getElementById(controls.dataset.captionPlayer);
    const toggle = controls.querySelector('input');
    const status = controls.querySelector('[role="status"]');
    let state = null;
    let waiting = false;
    let timeout;
    const render = () => {
      toggle.disabled = !state?.supported || !state.available;
      toggle.checked = !!state?.enabled;
      const key = !frame.getAttribute('src') ? 'idle' : !state ? (waiting ? 'loading' : 'unknown') : !state.supported ? 'unsupported' : !state.available ? 'missing' : !state.current ? 'currentMissing' : state.enabled ? 'on' : 'off';
      status.textContent = t('captions.' + key);
      controls.dataset.state = key;
    };
    const reset = () => {
      state = null; waiting = true; clearTimeout(timeout); render();
      timeout = setTimeout(() => { waiting = false; render(); }, 5000);
    };
    new MutationObserver(reset).observe(frame, {attributes:true, attributeFilter:['src']});
    window.addEventListener('message', event => {
      if (event.source !== frame.contentWindow || event.data?.type !== 'studio:captions') return;
      if (event.origin !== location.origin && !(frame.hasAttribute('sandbox') && event.origin === 'null')) return;
      const data = event.data;
      if (!['supported','available','current','enabled'].every(key => typeof data[key] === 'boolean')) return;
      state = data; clearTimeout(timeout); render();
    });
    toggle.addEventListener('change', () => {
      frame.contentWindow.postMessage({type:'studio:set-captions', enabled:toggle.checked}, frame.hasAttribute('sandbox') ? '*' : location.origin);
    });
    window.addEventListener('localechange', render);
    render();
  }
});
