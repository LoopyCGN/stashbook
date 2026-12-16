// The server decides whether the login is still valid. No PIN or session cookie
// is accessible through this channel. A changed login invalidates old tabs.
(() => {
  const script = document.currentScript;
  const {login, minutes} = script.dataset;
  const channel = 'BroadcastChannel' in window ? new BroadcastChannel('stashbook-profiles') : null;
  channel?.postMessage(login);
  if (!login) return;

  const csrf = document.querySelector('[data-lock] input[name=csrf_token]').value;
  // Keep checking for manual locks and PIN changes even without an idle limit.
  let deadline = Number(minutes) ? Date.now() + Number(minutes) * 60000 : Infinity;
  let lastTouch = 0;
  let checking = false;
  let leaving = false;
  let timer;

  function conceal() {
    document.documentElement.style.visibility = 'hidden';
  }
  function leave() {
    if (leaving) return;
    leaving = true;
    conceal();
    location.replace('/profiles');
  }

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(() => check(false), Math.max(0, Math.min(30000, deadline - Date.now())));
  }

  async function check(touch) {
    if (checking || leaving) return;
    if (Date.now() >= deadline) {
      conceal();
      touch = false;
    }
    checking = true;
    if (touch) lastTouch = Date.now();
    try {
      const body = new URLSearchParams({csrf_token: csrf, touch: touch ? '1' : '0'});
      const response = await fetch('/profiles/activity', {
        method: 'POST', body, cache: 'no-store', signal: AbortSignal.timeout(8000)
      });
      if (!response.ok) return leave();
      const {remaining} = await response.json();
      deadline = remaining === null ? Infinity : Date.now() + remaining * 1000;
      if (!document.hidden && !leaving) document.documentElement.style.visibility = '';
    } catch {
      if (Date.now() >= deadline) return leave();
    } finally {
      checking = false;
      if (!leaving) schedule();
    }
  }

  if (channel) channel.onmessage = event => {
    if (event.data !== login) leave();
  };
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) conceal();
    else check(false);
  });
  window.addEventListener('pagehide', conceal);
  window.addEventListener('pageshow', event => { if (event.persisted) check(false); });
  for (const event of ['pointerdown', 'keydown', 'scroll']) {
    document.addEventListener(event, () => {
      if (Date.now() - lastTouch >= 15000) check(true);
    }, {passive: true});
  }
  schedule();
})();
