(() => {
  function showFields(container, visible) {
    container.hidden = !visible;
    for (const field of container.querySelectorAll('input[type=password]')) {
      field.disabled = !visible;
      field.required = visible;
      if (!visible) field.value = '';
    }
  }

  for (const group of document.querySelectorAll('[data-optional-pin]')) {
    const checkbox = group.querySelector('[name=protect]');
    const refresh = () => {
      showFields(group.querySelector('.pin-pair'), checkbox.checked);
      group.querySelector('p').hidden = checkbox.checked;
    };
    checkbox.addEventListener('change', refresh);
    window.addEventListener('pageshow', refresh);
    refresh();
  }

  const chooser = document.querySelector('select[name=profile_id]');
  const help = document.querySelector('[data-pin-help]');
  if (chooser && help) {
    const pin = chooser.form.querySelector('[name=pin]');
    const refresh = () => {
      const protectedProfile = chooser.selectedOptions[0]?.dataset.protected === '1';
      showFields(pin.closest('label'), protectedProfile);
      help.hidden = !protectedProfile;
    };
    chooser.addEventListener('change', () => {
      pin.value = '';
      refresh();
    });
    window.addEventListener('pageshow', refresh);
    refresh();
  }
})();
