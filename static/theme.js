// Apply the browser preference before the first paint, independently of installation.
(() => {
  const root = document.documentElement;
  const key = 'stashbook.theme';
  const system = matchMedia('(prefers-color-scheme: dark)');
  function read() {
    try {
      const value = localStorage.getItem(key);
      if (value === 'dark' || value === 'light') return value;
    } catch { /* Use the system theme if storage is blocked. */ }
    return 'system';
  }
  let choice = read();
  function apply() {
    const dark = choice === 'dark' || (choice !== 'light' && system.matches);
    root.dataset.theme = dark ? 'dark' : 'light';
    document.querySelector('meta[name=theme-color]').content = dark ? '#101914' : '#fafbf8';
    for (const input of document.querySelectorAll('[name=theme]')) {
      input.checked = input.value === choice;
    }
    window.dispatchEvent(new Event('stashbook-theme'));
  }
  apply();
  system.addEventListener('change', apply);
  window.addEventListener('pageshow', event => {
    if (event.persisted) choice = read();
    apply();
  });
  window.addEventListener('storage', event => {
    if (event.key === key || event.key === null) {
      choice = read();
      apply();
    }
  });
  document.addEventListener('DOMContentLoaded', () => {
    const picker = document.querySelector('[data-theme-picker]');
    if (!picker) return;
    picker.closest('.device').hidden = false;
    picker.hidden = false;
    apply();
    picker.addEventListener('change', event => {
      choice = event.target.value;
      apply();
      try { localStorage.setItem(key, choice); }
      catch {
        picker.querySelector('[data-theme-note]').hidden = true;
        picker.querySelector('[data-theme-error]').hidden = false;
      }
    });
  });
})();
