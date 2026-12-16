// Conceal stale tabs when a device is locked, including single-user setups.
(() => {
  const tag = document.currentScript.dataset.tag;
  const channel = 'BroadcastChannel' in window ? new BroadcastChannel('stashbook-access') : null;
  if (!tag) {
    channel?.postMessage('locked');
    return;
  }
  let timer;
  let deadline = Date.now() + 12 * 3600000;
  let leaving = false;
  function hide() { document.documentElement.style.visibility = 'hidden'; }
  function leave() {
    if (leaving) return;
    leaving = true;
    hide();
    location.replace('/unlock');
  }
  async function check() {
    if (leaving || document.hidden) return;
    try {
      const result = await fetch('/app-status', {cache: 'no-store', redirect: 'error'});
      if (!result.ok) return leave();
      const state = await result.json();
      if (state.tag !== tag || !state.remaining) return leave();
      deadline = Date.now() + state.remaining * 1000;
      if (!document.hidden && !leaving) document.documentElement.style.visibility = '';
    } catch {
      if (Date.now() >= deadline) return leave();
    }
    clearTimeout(timer);
    if (!leaving) timer = setTimeout(check, Math.max(1000, Math.min(30000, deadline - Date.now())));
  }
  if (channel) channel.onmessage = leave;
  document.addEventListener('visibilitychange', () => document.hidden ? hide() : check());
  window.addEventListener('pagehide', hide);
  window.addEventListener('pageshow', event => { if (event.persisted) check(); });
  check();
})();
