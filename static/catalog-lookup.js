// Catalogue profiles live only in the open view. Only independently matched CI
// identities may populate the purchase form.
document.querySelectorAll('[data-catalog-lookup]').forEach(function (widget) {
  const dialog = widget.closest('dialog');
  const form = widget.closest('.purchase-form');
  const input = form && form.querySelector('[data-strain-input]');
  const trigger = widget.querySelector('[data-lookup]');
  const status = widget.querySelector('[data-lookup-status]');
  const panel = widget.querySelector('[data-lookup-panel]');
  const items = widget.querySelector('[data-lookup-items]');
  const types = {indica: stashbookText('Indica'), sativa: 'Sativa', hybrid: stashbookText('Hybrid'), unknown: stashbookText('unbekannt')};
  let pending;
  widget.hidden = false;

  function clear() {
    if (pending) pending.abort();
    pending = null;
    status.textContent = '';
    items.replaceChildren();
    panel.hidden = true;
    trigger.disabled = false;
  }

  function showCard(card) {
    const row = document.createElement('li');
    const name = document.createElement('strong');
    name.textContent = card.name;
    row.appendChild(name);
    const facts = document.createElement('p');
    const key = card.type?.toLowerCase();
    const type = Object.hasOwn(types, key) ? types[key] : card.type;
    facts.textContent = [card.variant, card.breeder, type, card.thc && 'THC ' + card.thc,
      card.cbd && 'CBD ' + card.cbd].filter(Boolean).join(' · ');
    row.appendChild(facts);
    if (form && card.local_name) {
      const choose = document.createElement('button');
      choose.type = 'button';
      choose.className = 'text-link';
      choose.textContent = stashbookText('CI-Namen übernehmen · Typ {type}', {type: types[card.stat_type]});
      choose.addEventListener('click', function () {
        // A remote card only supplies the independently matched local name.
        const local = card.local_choice.startsWith('ci:');
        form.dispatchEvent(new CustomEvent('choose-profile', {detail: {
          name: card.local_name, choice: card.local_choice, stat_type: card.stat_type,
          source: 'CI-Strains-Pro', profile: local ? card : null
        }}));
      });
      row.appendChild(choose);
    }
    items.appendChild(row);
  }

  async function search() {
    clear();
    const query = input ? input.value.trim() : widget.dataset.name;
    if (!query) {
      input.focus();
      status.textContent = stashbookText('Bitte zuerst einen Sortennamen eingeben.');
      return;
    }
    if (input) trigger.focus();
    const controller = new AbortController();
    pending = controller;
    trigger.disabled = true;
    status.textContent = stashbookText('CannaLib wird abgefragt …');
    try {
      const body = new URLSearchParams({q: query, csrf_token: document.querySelector('[name="csrf_token"]').value});
      const response = await fetch(widget.dataset.url, {method: 'POST', body, cache: 'no-store', signal: controller.signal});
      const data = await response.json();
      if (pending !== controller || !dialog.open) return;
      if (!response.ok) throw new Error(data.message || stashbookText('Katalog gerade nicht erreichbar.'));
      const online = data.source === 'CannaLib';
      widget.querySelector('[data-online-credit]').hidden = !online;
      widget.querySelector('[data-local-credit]').hidden = online && !(form && data.items.some(card => card.local_name));
      panel.hidden = false;
      data.items.forEach(showCard);
      const message = [data.message];
      if (!online) message.push(stashbookText('Lokale Suche in CI-Strains-Pro.'));
      if (!data.items.length) message.push(stashbookText('Keine passenden Sorten gefunden.'));
      if (online && form) message.push(stashbookText('Für den Einkauf den Packungsnamen eingeben oder einen CI-Namen übernehmen.'));
      status.textContent = message.filter(Boolean).join(' ');
    } catch (error) {
      if (pending === controller) status.textContent = error.message || stashbookText('Katalog gerade nicht erreichbar.');
    } finally {
      if (pending === controller) { pending = null; trigger.disabled = false; }
    }
  }
  trigger.addEventListener('click', search);
  widget.querySelector('[data-hide-lookup]').addEventListener('click', function () { clear(); trigger.focus(); });
  if (input) {
    input.addEventListener('input', clear);
    form.addEventListener('strain-selection', clear);
    form.addEventListener('submit', clear);
    form.addEventListener('reset', clear);
  }
  dialog.addEventListener('clear-catalog', clear);
  dialog.addEventListener('close', clear);
  window.addEventListener('pagehide', clear);
});
