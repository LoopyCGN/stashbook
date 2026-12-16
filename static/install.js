(() => {
  'use strict';
  const help = document.getElementById('installation');
  const standalone = matchMedia('(display-mode: standalone)').matches || navigator.standalone;
  const secure = location.protocol === 'https:' && window.isSecureContext;
  if (help) {
    help.closest('.device').hidden = false;
    help.hidden = false;
    const message = standalone ? 'installed' : secure ? 'install-secure' : 'install-http';
    help.querySelector('[data-' + message + ']').hidden = false;
  }

  // Check the public URL even when the reverse proxy talks HTTP to Flask.
  if (!secure) return;
  if (help && !standalone) {
    const button = help.querySelector('[data-install]');
    window.addEventListener('beforeinstallprompt', event => {
      event.preventDefault();
      button.hidden = false;
      button.onclick = async () => {
        button.hidden = true;
        try { await event.prompt(); } catch { /* Manual instructions remain available. */ }
      };
    });
    window.addEventListener('appinstalled', () => {
      help.querySelector('[data-install-secure]').hidden = true;
      help.querySelector('[data-installed]').hidden = false;
    });
  }

  if (!document.querySelector('link[rel=manifest]')) {
    const manifest = document.createElement('link');
    manifest.rel = 'manifest';
    manifest.href = '/static/app/stashbook.webmanifest';
    document.head.append(manifest);
  }

  async function enableFallback() {
    try {
      if ('serviceWorker' in navigator) {
        await navigator.serviceWorker.register('/sw.js');
        return;
      }
    } catch { /* Offline support is optional. */ }
    if (help) help.querySelector('[data-worker-error]').hidden = false;
  }
  enableFallback();
})();
