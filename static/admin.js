(() => {
  const form = document.querySelector('[data-settings]');
  const {currency, weight_unit: unit, confirm_currency: consent} = form.elements;
  const warning = form.querySelector('.confirm-currency');
  function preview() {
    const changed = currency.value !== currency.dataset.saved;
    warning.hidden = !changed;
    consent.required = changed;
    if (!changed) consent.checked = false;
    for (const label of form.querySelectorAll('[data-example-currency]')) {
      label.textContent = currency.selectedOptions[0].dataset.symbol;
    }
    form.querySelector('[data-example-weight]').textContent = unit.selectedOptions[0].dataset.example + ' ' + unit.value;
  }
  const presets = form.querySelector('[data-presets]');
  const add = form.querySelector('[data-add-preset]');
  add.hidden = false;
  function refreshPresets() {
    for (const row of presets.children) {
      row.querySelector('input').id = row === presets.firstElementChild ? 'quick-amount' : '';
      row.querySelector('button').hidden = false;
    }
  }
  refreshPresets();
  add.addEventListener('click', () => {
    const row = presets.lastElementChild.cloneNode(true);
    const input = row.querySelector('input');
    input.value = '';
    input.removeAttribute('value');
    row.querySelector('select').value = presets.lastElementChild.querySelector('select').value;
    presets.append(row);
    refreshPresets();
    input.focus();
  });
  presets.addEventListener('click', event => {
    const button = event.target.closest('[data-remove-preset]');
    if (!button) return;
    const row = button.closest('.preset');
    const next = row.nextElementSibling || row.previousElementSibling;
    if (next) row.remove();
    else row.querySelector('input').value = '';
    refreshPresets();
    (next || row).querySelector('input').focus();
  });

  currency.addEventListener('change', () => {
    consent.checked = false;
    preview();
  });
  unit.addEventListener('change', preview);
  window.addEventListener('pageshow', preview);
  preview();
})();
