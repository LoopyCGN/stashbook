(() => {
  'use strict';
  const all = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const rows = all('[data-stock-state]');
  const search = document.querySelector('[data-inventory-search]');
  const tags = document.querySelector('[data-tag-filter]');
  const compare = document.getElementById('compare');
  if (compare) {
    const choices = all('.compare-check');
    function updateSelection() {
      const count = choices.filter(box => box.checked).length;
      compare.querySelector('[data-count]').textContent = '(' + count + ')';
      compare.querySelector('button').disabled = count < 2;
    }
    choices.forEach(box => box.addEventListener('change', updateSelection));
    window.addEventListener('pageshow', updateSelection);
    updateSelection();
  }
  const sort = document.querySelector('[data-sort]');
  const filters = all('[data-stock-filter]');
  const language = document.documentElement.lang;
  const separator = language === 'en' ? '.' : ',';
  const collator = new Intl.Collator(language, { numeric: true, sensitivity: 'base' });
  let filter = rows.some(row => row.dataset.stockState === 'available') ? 'available' : 'empty';

  function updateList() {
    const term = search.value.trim().toLocaleLowerCase(language);
    let shown = 0;
    for (const row of rows) {
      row.hidden = (filter !== 'all' && filter !== row.dataset.stockState) ||
        (tags?.value && !JSON.parse(row.dataset.tags).includes(tags.value)) ||
        !row.dataset.search.toLocaleLowerCase(language).includes(term);
      if (!row.hidden) shown++;
    }
    for (const item of filters) item.setAttribute('aria-pressed', item.dataset.stockFilter === filter);
    const empty = document.querySelector('[data-no-results]');
    empty.hidden = !!shown;
    empty.textContent = term || tags?.value ? stashbookText('Kein Treffer in dieser Ansicht.') :
      filter === 'empty' ? stashbookText('Noch keine Sorten im Archiv.') : stashbookText('Keine Sorte verfügbar. Aufgebrauchte Sorten findest du im Archiv.');
    document.querySelector('.inventory').hidden = !shown;
  }

  function order() {
    const key = sort.value.replace('-', '');
    const direction = sort.value.startsWith('-') ? -1 : 1;
    rows.sort((a, b) => {
      if (a.dataset.favorite !== b.dataset.favorite) return Number(b.dataset.favorite) - Number(a.dataset.favorite);
      const x = a.dataset[key], y = b.dataset[key];
      if ((x === '') !== (y === '')) return x ? -1 : 1;
      const diff = ['mg', 'price', 'rating', 'average'].includes(key) ? Number(x) - Number(y) : collator.compare(x, y);
      return direction * diff || collator.compare(a.dataset.name, b.dataset.name);
    });
    document.querySelector('.inventory tbody').append(...rows);
    updateList();
  }

  // Keep the search in the current history entry only. No catalogue or form data is saved.
  const login = document.querySelector('script[data-login]')?.dataset.login;
  const previous = history.state?.login === login ? history.state?.inventory : null;
  const undo = document.querySelector('[data-undo]');
  if (previous?.undo) {
    undo.classList.add('floating');
    undo.elements.token.value = previous.undo.token;
    undo.querySelector('span').textContent = previous.message;
    const remaining = previous.undo.until - Date.now();
    undo.hidden = remaining <= 0;
    setTimeout(() => { undo.hidden = true; }, Math.max(0, remaining));
  } else if (previous) {
    const notice = document.createElement('p');
    notice.className = 'notice';
    notice.textContent = previous.message;
    document.querySelector('[data-notices]').append(notice);
  }
  if (previous) history.replaceState(null, '', location.href);
  if (search) {
    const compact = window.matchMedia('(max-width: 600px)');
    const hint = search.placeholder;
    const searchHint = () => { search.placeholder = compact.matches ? stashbookText('Suchen …') : hint; };
    compact.addEventListener('change', searchHint);
    searchHint();
    if (previous?.sort) {
      search.value = previous.search;
      filter = previous.filter;
      sort.value = previous.sort;
      if (tags) tags.value = previous.tag || '';
    }
    filters.forEach(button => button.addEventListener('click', () => {
      filter = button.dataset.stockFilter;
      updateList();
    }));
    search.addEventListener('input', updateList);
    tags?.addEventListener('change', updateList);
    sort.addEventListener('change', order);
    order();
  }

  function tab(dialog, key) {
    for (const button of all('[data-tab]', dialog)) {
      button.setAttribute('aria-pressed', button.dataset.tab === key);
    }
    for (const panel of all('[data-panel]', dialog)) {
      panel.hidden = panel.dataset.panel !== key;
    }
    if (key !== 'info') dialog.dispatchEvent(new Event('clear-catalog'));
  }

  for (const form of all('.ratings form')) {
    const summary = form.querySelector('[data-batch-average]');
    function updateRatings() {
      for (const row of all('.rating-row', form)) {
        const value = row.querySelector('input:checked').value;
        row.querySelector('[data-score]').textContent = value === '0' ? '' : value.replace('.', separator) + ' / 5';
      }
      if (!summary) return;
      const stars = all('[name^="stars-batch-"]:checked', form).map(input => Number(input.value)).filter(Boolean);
      const sum = stars.reduce((total, score) => total + score, 0);
      const mean = stars.length ? Math.round(10 * sum / stars.length) / 10 : 0;
      summary.textContent = mean ? 'Ø ' + mean.toFixed(1).replace('.', separator) + ' / 5' : '';
    }
    form.addEventListener('change', updateRatings);
    form.addEventListener('reset', () => queueMicrotask(updateRatings));
  }

  const parents = new WeakMap();
  function show(dialog, trigger) {
    const parent = trigger?.closest('dialog[open]');
    if (parent) {
      parents.set(dialog, {parent, trigger, scroll: parent.scrollTop});
      parent.close();
    }
    dialog.showModal();
    dialog.scrollTop = 0;
  }
  for (const dialog of all('.sheet')) {
    if (dialog.querySelector('[data-tab]')) tab(dialog, 'stock');
    dialog.addEventListener('close', () => {
      const back = parents.get(dialog);
      if (back) {
        parents.delete(dialog);
        back.parent.showModal();
        back.parent.scrollTop = back.scroll;
        back.trigger.focus({preventScroll: true});
      }
    });
    dialog.addEventListener('click', event => {
      if (event.target === dialog) dialog.close();
    });
  }

  function setBookingTime(form) {
    const clock = form.querySelector('[data-now]');
    if (!clock) return;
    const now = new Date();
    const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString();
    form.querySelector('input[type=date]').value = local.slice(0, 10);
    clock.value = local.slice(11, 16);
    clock.dataset.automatic = 'true';
  }
  for (const clock of all('[data-now]')) {
    clock.addEventListener('input', () => delete clock.dataset.automatic);
    clock.form.querySelector('input[type=date]').addEventListener('change', () => {
      if (clock.dataset.automatic) clock.value = '';
    });
  }

  function openStock(dialog, trigger) {
    all('[data-error]', dialog).forEach(error => error.remove());
    all('details', dialog).forEach(fold => fold.open = false);
    for (const form of all('form', dialog)) form.reset();
    if (dialog.querySelector('[data-tab]')) tab(dialog, 'stock');
    if (dialog.id === 'correction' && trigger?.dataset.id) {
      const data = trigger.dataset;
      const [edit, remove] = all('form', dialog);
      edit.action = '/deductions/' + data.id + '/edit';
      remove.action = '/deductions/' + data.id + '/delete';
      dialog.querySelector('[data-entry-name]').textContent = data.name;
      edit.elements.grams.value = data.amount;
      edit.elements.deducted_on.value = data.date;
      edit.elements.booked_at.value = data.time;
      edit.elements.reason.value = data.reason;
      dialog.querySelector('[data-entry-reason]').textContent = data.label;
    }
    const form = dialog.querySelector('[data-deduct]');
    if (form) {
      setBookingTime(form);
      if (trigger?.dataset.lot) form.elements.purchase_id.value = trigger.dataset.lot;
      remaining(form);
    }
    show(dialog, trigger);
    const count = dialog.querySelector('[data-stocktake]');
    if (count) {
      previewCount(count);
      count.elements.grams.focus();
    }
    if (trigger?.dataset.ratingTarget) {
      const row = document.getElementById(trigger.dataset.ratingTarget);
      row.querySelector('input:checked').focus({preventScroll: true});
      row.scrollIntoView({block: 'center'});
    }
    if (form && form.elements.purchase_id.value) form.elements.grams.focus();
  }

  document.addEventListener('click', event => {
    const item = event.target.closest('[data-dismiss],[data-tab],[data-jump],[data-open]');
    if (!item) return;
    event.preventDefault();
    const dialog = item.closest('dialog');
    if (item.hasAttribute('data-dismiss')) dialog.close();
    else if (item.dataset.tab) tab(dialog, item.dataset.tab);
    else if (item.dataset.jump) {
      tab(dialog, 'manage');
      const fold = document.getElementById(item.dataset.jump);
      fold.open = true;
      fold.querySelector('summary').focus();
      fold.scrollIntoView({block: 'center'});
    } else openStock(document.getElementById(item.dataset.open), item);
  });

  // The backend stores whole milligrams. Use the same exact fraction and rounding here.
  const display = document.body.dataset;
  const places = Number(display.places);
  const ratePlaces = Number(display.pricePlaces);
  const scale = 10n ** BigInt(places);
  const numerator = BigInt(display.mgNum);
  const denominator = BigInt(display.mgDen);
  const rounded = (n, d) => (n + d / 2n) / d;

  function scaled(value, decimals) {
    const match = /^(\d+)(?:[.,](\d+))?$/.exec(value.trim());
    if (!match || (match[2]?.length || 0) > decimals) return null;
    const digits = match[1].replace(/^0+(?=\d)/, '');
    if (digits.length > (decimals === 0 ? 12 : 9)) return null;
    return BigInt(digits + (match[2] || '').padEnd(decimals, '0'));
  }
  function formatted(value, decimals, trim = false) {
    if (!decimals) return String(value);
    const digits = String(value).padStart(decimals + 1, '0');
    let fraction = digits.slice(-decimals);
    if (trim) fraction = fraction.replace(/0+$/, '');
    return digits.slice(0, -decimals) + (fraction ? separator + fraction : '');
  }
  function weight(mg) {
    if (display.unit === 'oz') {
      const shorter = rounded(BigInt(mg) * denominator * 10000n, numerator);
      if (rounded(shorter * numerator, denominator * 10000n) === BigInt(mg)) {
        return formatted(shorter, 4, true) + ' oz';
      }
    }
    const amount = rounded(BigInt(mg) * denominator * scale, numerator);
    return formatted(amount, places, true) + ' ' + display.unit;
  }
  // Match the local booking date of quick deductions, including across midnight.
  const todayUse = document.querySelector('.today-use');
  if (todayUse) {
    const daily = JSON.parse(todayUse.dataset.consumption);
    let timer;
    function showToday() {
      const now = new Date();
      const day = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
      todayUse.querySelector('strong').textContent = weight(daily[day] ?? 0);
      clearTimeout(timer);
      timer = setTimeout(showToday, now.setHours(24, 0, 0, 0) - Date.now() + 100);
    }
    showToday();
    window.addEventListener('pageshow', showToday);
    document.addEventListener('visibilitychange', showToday);
  }

  function previewCount(form) {
    const input = form.elements.grams;
    const output = form.querySelector('output');
    const raw = scaled(input.value, places);
    const mg = raw === null ? null : rounded(raw * numerator, scale * denominator);
    const invalid = !!input.value && (mg === null || (raw > 0n && mg === 0n) || mg > 999999999999n);
    const error = invalid ? stashbookText('Bitte eine gültige Restmenge in {unit} eingeben.', {unit: display.unit}) : '';
    input.setCustomValidity(error);
    output.hidden = !input.value;
    output.classList.toggle('invalid', invalid);
    output.textContent = error;
    if (invalid || mg === null) return;
    const delta = mg - BigInt(form.elements.previous_mg.value);
    output.textContent = delta === 0n ? stashbookText('Bestand stimmt. Keine Korrektur nötig.')
      : stashbookText('Korrektur · {amount}', {amount: delta < 0n ? '−' + weight(-delta) : '+' + weight(delta)});
  }
  for (const form of all('[data-stocktake]')) form.addEventListener('input', () => previewCount(form));

  function remaining(form) {
    const amount = form.elements.grams;
    const output = form.querySelector('output');
    const lot = form.querySelector('[name="purchase_id"]:is(:checked,[type="hidden"])');
    const raw = scaled(amount.value, places);
    const mg = raw && rounded(raw * numerator, scale * denominator);
    let error = '';
    if (amount.value && !mg) error = stashbookText('Bitte eine gültige Menge in {unit} eingeben. Kleinste Menge ist 1 mg.', {unit: display.unit});
    else if (lot && mg > BigInt(lot.dataset.mg)) error = stashbookText('Für diesen Kauf sind nur {amount} verfügbar.', {amount: weight(lot.dataset.mg)});
    amount.setCustomValidity(error);
    output.classList.toggle('invalid', !!error);
    if (error) output.textContent = error;
    else if (!lot) output.textContent = stashbookText('Wähle einen Kauf für die Restmenge.');
    else {
      const after = BigInt(form.dataset.deduct) - (mg || 0n);
      output.textContent = lot.type === 'radio'
        ? stashbookText('Danach verfügbar · {amount} gesamt · {lot} im Kauf', {
            amount: weight(after), lot: weight(BigInt(lot.dataset.mg) - (mg || 0n))
          })
        : stashbookText('Danach verfügbar · {amount}', {amount: weight(after)});
    }
  }
  for (const form of all('[data-deduct]')) form.addEventListener('input', () => remaining(form));

  function price(form) {
    const {grams, price_mode, price_per_gram: unit, price: total} = form.elements;
    const amount = scaled(grams.value, places);
    const byTotal = price_mode.value === 'total';
    const [source, target] = byTotal ? [total, unit] : [unit, total];
    source.readOnly = false;
    source.required = true;
    target.readOnly = true;
    target.required = false;
    const value = scaled(source.value, byTotal ? 2 : 6);
    if (!amount || value === null) target.value = '';
    else if (byTotal) {
      const rate = rounded(value * scale * 10n ** BigInt(ratePlaces - 2), amount);
      target.value = formatted(rate, ratePlaces);
    } else {
      target.value = formatted(rounded(value * amount, scale * 10000n), 2);
    }
  }
  for (const group of all('.pricing')) {
    const form = group.closest('form');
    form.addEventListener('input', () => price(form));
    form.addEventListener('reset', () => queueMicrotask(() => price(form)));
    price(form);
  }

  const purchase = document.querySelector('.purchase-form');
  // Keep the text field as the submitted value and as a fallback without JavaScript.
  const shops = Array.from(document.getElementById('shops').options, option => option.value);
  for (const list of all('[data-shop-list]')) {
    const field = list.form.elements.shop;
    const label = list.parentElement.querySelector('label');
    const custom = list.querySelector('[data-new-shop]');
    const fold = list.closest('details');
    function syncShop() {
      if (fold && !fold.open) return;
      if (list.options.length === 2) {
        for (const shop of shops) list.add(new Option(shop, shop), custom);
      }
      list.value = field.value;
      if (list.selectedIndex < 0) custom.selected = true;
      field.hidden = !custom.selected;
      list.hidden = false;
      label.htmlFor = list.id;
    }
    list.addEventListener('change', () => {
      field.hidden = !custom.selected;
      field.value = list.value;
      if (custom.selected) field.focus();
    });
    if (fold) fold.addEventListener('toggle', syncShop);
    list.form.addEventListener('reset', () => queueMicrotask(syncShop));
    syncShop();
  }

  const batches = JSON.parse(document.getElementById('batch-data').textContent);
  const {reuse_batch: reuse, batch_id: batchSelect, batch_code: batchCode} = purchase.elements;
  const batchNote = purchase.querySelector('[data-batch-note]');
  const newNote = batchNote.textContent;
  let currentStrain, available = [];

  function updateBatch() {
    const shared = reuse.checked;
    batchSelect.disabled = !shared;
    batchSelect.closest('label').hidden = !shared;
    batchCode.disabled = shared;
    batchCode.closest('label').hidden = shared;
    const batch = shared
      ? available.find(b => String(b.id) === batchSelect.value)
      : available.find(b => b.code.toLowerCase() === batchCode.value.trim().toLowerCase());
    purchase.querySelector('[data-new-batch]').hidden = shared || !!batch;
    batchNote.textContent = batch ?
      stashbookText('Bekannte Charge. Hinterlegte Werte lassen sich in der Verwaltung ändern.') : newNote;
    for (const key of ['thc', 'cbd']) {
      const input = purchase.elements[key + '_percent'];
      const value = batch?.[key + '_bp'];
      if (shared || value != null) {
        if (!input.readOnly) input.dataset.manual = input.value;
        input.value = value == null ? '' : String(value / 100).replace('.', separator);
        input.readOnly = true;
      } else if (input.readOnly) {
        input.readOnly = false;
        input.value = input.dataset.manual || '';
      }
    }
  }

  function suggestBatch() {
    const {strain_choice, manual_name} = purchase.elements;
    const name = manual_name.value.trim().toLowerCase();
    const id = strain_choice.value.startsWith('existing:') ? strain_choice.value.slice(9)
      : rows.find(row => row.dataset.name.toLowerCase() === name)?.dataset.id;
    if (currentStrain !== id) {
      if (currentStrain) {
        reuse.checked = false;
        batchCode.value = '';
      }
      currentStrain = id;
      available = batches.filter(b => String(b.strain_id) === id);
      batchSelect.replaceChildren(...available.map(b =>
        new Option([b.code, b.last_purchase].filter(Boolean).join(' · '), b.id)));
      if (batchSelect.dataset.initial) {
        batchSelect.value = batchSelect.dataset.initial;
        delete batchSelect.dataset.initial;
      }
    }
    reuse.closest('label').hidden = !available.length;
    if (!available.length) reuse.checked = false;
    updateBatch();
  }
  batchCode.addEventListener('input', updateBatch);
  reuse.addEventListener('change', updateBatch);
  batchSelect.addEventListener('change', updateBatch);
  purchase.addEventListener('strain-selection', suggestBatch);
  purchase.addEventListener('open-purchase', event => {
    const dialog = purchase.closest('dialog');
    all('[data-error]', dialog).forEach(error => error.remove());
    suggestBatch();
    setBookingTime(purchase);
    show(dialog, event.detail);
  });
  suggestBatch();

  for (const dialog of all('.sheet[open]:not(#purchase-dialog)')) {
    dialog.removeAttribute('open');
    openStock(dialog);
  }

  if (previous?.profileDialog) {
    const dialog = document.getElementById(previous.profileDialog);
    if (dialog) {
      openStock(dialog);
      tab(dialog, 'info');
      dialog.querySelector('[data-tab=info]').focus();
    }
  }

  document.addEventListener('submit', async event => {
    const form = event.target;
    if (!form.closest('.sheet') && !form.matches('[data-quick], [data-undo], [data-pin]')) return;
    event.preventDefault();
    if (form.dataset.busy) return;
    const body = new FormData(form);
    if (form.matches('[data-quick], [data-stocktake]')) body.set('utc_offset', -new Date().getTimezoneOffset());
    if (form.dataset.confirm) {
      if (!confirm(form.dataset.confirm)) return;
      body.set('confirm', 'yes');
    }
    form.dataset.busy = '1';
    const submit = event.submitter;
    if (submit) submit.disabled = true;
    const feedback = form.matches('[data-quick], [data-undo], [data-pin]')
      ? form.closest('.sheet')?.querySelector('.inside') || document.querySelector('[data-notices]')
      : form;
    feedback.querySelector('[data-error]')?.remove();
    try {
      const started = Date.now();
      const response = await fetch(form.action, {method: 'POST', headers: {Accept: 'application/json'}, body});
      const result = await response.json();
      if (!response.ok) throw new Error(result.message);
      if (form.hasAttribute('data-pin')) {
        const row = form.closest('tr');
        const button = form.querySelector('button');
        const value = form.elements.favorite;
        row.dataset.favorite = value.value;
        button.setAttribute('aria-pressed', String(value.value === '1'));
        value.value = value.value === '1' ? '0' : '1';
        [button.title, button.dataset.alternate] = [button.dataset.alternate, button.title];
        button.setAttribute('aria-label', button.title);
        button.disabled = false;
        delete form.dataset.busy;
        order();
        button.focus({preventScroll: true});
        return;
      }
      const profileDialog = form.hasAttribute('data-profile-form') ? form.closest('dialog').id : null;
      const inventory = {filter, tag: tags?.value, sort: sort?.value, search: search?.value, message: result.message, profileDialog};
      if (result.undo) inventory.undo = {token: result.undo.token, until: started + result.undo.seconds * 1000};
      history.replaceState({inventory, login}, '', '/');
      location.reload();
    } catch (error) {
      if (form === undo) undo.hidden = true;
      const alert = document.createElement('p');
      alert.dataset.error = '';
      alert.className = 'notice error';
      alert.setAttribute('role', 'alert');
      alert.textContent = error.message || stashbookText('Speichern fehlgeschlagen. Bitte den Bestand prüfen.');
      feedback.append(alert);
      alert.scrollIntoView({block: 'nearest'});
      if (submit) submit.disabled = false;
      delete form.dataset.busy;
    }
  });
})();
