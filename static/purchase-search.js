(() => {
  'use strict';
  function picker(form) {
    const purchase = form.matches('.purchase-form');
    const widget = form.querySelector('[data-strain-widget]');
    const input = widget.querySelector('[data-strain-input]');
    const hint = widget.querySelector('[data-strain-hint]');
    const initialHint = hint.textContent;
    const list = widget.querySelector('[role=listbox]');
    const preview = form.querySelector('[data-profile-preview]');
    const {strain_choice: choice, q: query, strain_type: type} = form.elements;
    const submit = form.querySelector('button.btn');
    const credit = form.querySelector('[data-profile-credit]');
    const dialog = form.closest('dialog');
    let timer, pending, active = -1, results = [];

    function close() {
      clearTimeout(timer);
      pending?.abort();
      pending = null;
      list.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
      active = -1;
    }

    function automatic(kind) {
      if (!type) return;
      const label = Array.from(type.options).find(o => o.value && o.value === kind)?.textContent;
      type.options[0].textContent = [stashbookText('Automatisch'), label].filter(Boolean).join(' · ');
    }

    function reset() {
      close();
      choice.value = purchase ? 'manual' : '';
      query.value = '';
      if (!purchase) submit.disabled = true;
      automatic();
      preview.hidden = true;
      credit.hidden = true;
      hint.textContent = initialHint;
    }

    function describe(item, detailed) {
      const p = item.profile || {};
      const block = document.createElement('div');
      const name = document.createElement('strong');
      name.textContent = item.name;
      block.append(name);
      const source = document.createElement('span');
      source.textContent = [item.source, item.saved_type].filter(Boolean).join(' · ');
      block.append(source);
      const facts = document.createElement('small');
      facts.textContent = [p.variant, p.breeder, p.type_label, p.thc && 'THC ' + p.thc,
        p.cbd && 'CBD ' + p.cbd].filter(Boolean).join(' · ');
      block.append(facts);
      if (detailed && p.parents) {
        const parents = document.createElement('small');
        parents.textContent = p.parents;
        block.append(parents);
      }
      return block;
    }

    function select(item, sent) {
      close();
      input.value = item.name;
      choice.value = item.choice;
      query.value = item.choice.startsWith('catalog:') ? sent : '';
      automatic(item.stat_type);
      preview.replaceChildren(describe(item, true));
      preview.hidden = false;
      credit.hidden = (item.profile?.source || item.source) !== 'CI-Strains-Pro';
      hint.textContent = '';
      form.dispatchEvent(new Event('strain-selection'));
      if (!purchase) submit.disabled = false;
      (purchase ? form.elements.grams : submit).focus();
    }

    function render(data, sent) {
      results = data.results;
      list.replaceChildren();
      results.forEach((item, index) => {
        const option = describe(item, false);
        option.className = 'strain-suggestion';
        option.id = list.id + '-' + index;
        option.setAttribute('role', 'option');
        option.setAttribute('aria-selected', 'false');
        option.addEventListener('pointerdown', event => event.preventDefault());
        option.addEventListener('click', () => select(item, sent));
        list.append(option);
      });
      list.hidden = !results.length;
      list.scrollTop = 0;
      input.setAttribute('aria-expanded', String(!list.hidden));
      hint.textContent = data.search_error || (sent && !results.length ?
        (purchase ? stashbookText('Keine Treffer – du kannst diesen Namen trotzdem selbst eintragen.') :
          stashbookText('Keine passenden Sorten gefunden.')) : initialHint);
    }

    async function search() {
      close();
      const sent = input.value.trim();
      if (!sent && !purchase) return;
      const controller = new AbortController();
      pending = controller;
      try {
        const params = new URLSearchParams({q: sent, scope: purchase ? 'profiles' : 'link'});
        const response = await fetch(form.dataset.suggestionsUrl + '?' + params, {signal: controller.signal});
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (pending === controller) render(data, sent);
      } catch {
        if (pending === controller) hint.textContent = purchase ?
          stashbookText('Vorschläge gerade nicht verfügbar – du kannst den Namen manuell eintragen.') :
          stashbookText('Katalog gerade nicht erreichbar.');
      } finally {
        if (pending === controller) pending = null;
      }
    }

    input.addEventListener('input', () => {
      reset();
      if (purchase) form.dispatchEvent(new Event('strain-selection'));
      timer = setTimeout(search, 200);
    });
    input.addEventListener('focus', search);
    input.addEventListener('blur', close);
    function activate(index) {
      active = index;
      Array.from(list.children).forEach((el, i) => el.setAttribute('aria-selected', String(i === active)));
      input.setAttribute('aria-activedescendant', list.children[active].id);
      list.children[active].scrollIntoView({block: 'nearest'});
    }

    input.addEventListener('keydown', event => {
      if (event.isComposing) return;
      if (event.key === 'Enter') {
        event.preventDefault();
        if (!list.hidden && active >= 0) select(results[active], input.value.trim());
        else if (!list.hidden && results.length === 1) select(results[0], input.value.trim());
        else if (list.hidden) search();
        else activate(0);
      } else if (event.key === 'Escape' && (!list.hidden || pending)) {
        event.preventDefault();
        close();
      } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        if (list.hidden) return search();
        const count = results.length;
        activate(event.key === 'ArrowDown' ? (active + 1) % count : (active <= 0 ? count - 1 : active - 1));
      }
    });
    form.addEventListener('choose-profile', event => select(event.detail, ''));
    form.addEventListener('reset', reset);
    form.addEventListener('submit', close);
    dialog.addEventListener('close', close);
    if (!purchase) {
      form.closest('details').addEventListener('toggle', event => {
        if (event.target.open && !choice.value) input.focus();
      });
    }
    return automatic;
  }

  document.querySelectorAll('[data-profile-form][data-suggestions-url]').forEach(picker);
  const form = document.querySelector('.purchase-form[data-suggestions-url]');
  if (!form) return;
  const automatic = picker(form);
  const {manual_name: input, strain_choice: choice} = form.elements;
  const dialog = form.closest('dialog');
  function showPurchase(trigger, focusField) {
    form.dispatchEvent(new CustomEvent('open-purchase', {detail: trigger}));
    focusField.focus();
  }
  document.querySelectorAll('[data-open-purchase], [data-add-purchase-for]').forEach(button => {
    button.addEventListener('click', event => {
      event.preventDefault();
      form.reset();
      choice.value = 'manual';
      input.value = '';
      form.elements.q.value = '';
      for (const name of ['grams', 'price', 'price_per_gram', 'shop', 'batch_code', 'thc_percent', 'cbd_percent', 'strain_type']) {
        form.elements[name].value = '';
      }
      form.elements.reuse_batch.checked = false;
      for (const field of [form.elements.thc_percent, form.elements.cbd_percent]) field.readOnly = false;
      form.elements.price_mode.value = 'unit';
      form.elements.purchased_on.value = form.dataset.today;
      form.querySelector('.optional-details').open = false;
      form.elements.grams.dispatchEvent(new Event('input'));
      if (button.dataset.addPurchaseFor) {
        input.value = button.dataset.strainName;
        choice.value = 'existing:' + button.dataset.addPurchaseFor;
        automatic(button.dataset.type);
      }
      showPurchase(button, button.dataset.addPurchaseFor ? form.elements.grams : input);
    });
  });
  if (dialog.dataset.autoOpen === 'true' || window.location.hash === '#hinzufuegen') {
    if (dialog.open) dialog.removeAttribute('open');
    showPurchase(document.querySelector('[data-open-purchase]'), input);
  }
})();
