(() => {
  const form = document.querySelector('[data-food-search]');
  const weights = {balanced: [40, 40, 20], quality: [70, 20, 10], hygiene: [20, 70, 10], value: [20, 20, 60]};
  const dimensions = ['quality', 'hygiene', 'value'];
  const descriptions = ['Poor', 'Fair', 'Okay', 'Good', 'Excellent'];
  let activePointer;

  function updateExperience(form) {
    const values = dimensions.map(name => Number(new FormData(form).get(name)));
    form.querySelectorAll('[data-food-segments]').forEach((bar, index) => {
      const value = values[index];
      bar.querySelectorAll('label').forEach((label, i) => label.classList.toggle('filled', i < value));
      bar.nextElementSibling.textContent = value ? value + ' · ' + descriptions[value - 1] : 'Select 1–5';
    });
    form.querySelector('[data-food-experience-score]').textContent = values.every(Boolean) ?
      ((values[0] - 1) * 10 + (values[1] - 1) * 10 + (values[2] - 1) * 5) + '/100 · This visit' :
      'Choose all three ratings';
  }

  document.addEventListener('change', event => {
    const experience = event.target.closest('[data-food-experience]');
    if (experience) updateExperience(experience);
  });
  document.addEventListener('pointerdown', event => {
    const bar = event.target.closest('[data-food-segments]');
    if (bar && event.isPrimary && event.button === 0) activePointer = {bar, id: event.pointerId};
  });
  document.addEventListener('pointermove', event => {
    if (activePointer?.id !== event.pointerId || !event.buttons) return;
    const tile = document.elementFromPoint(event.clientX, event.clientY)?.closest('label');
    if (!tile || !activePointer.bar.contains(tile)) return;
    const input = tile.querySelector('input');
    input.checked = true;
    updateExperience(input.form);
  });
  for (const type of ['pointerup', 'pointercancel']) {
    document.addEventListener(type, event => {
      if (activePointer?.id === event.pointerId) activePointer = null;
    });
  }

  if (!form) return;
  let results = document.querySelector('[data-food-results]');
  if (!results) return;
  const dialog = document.querySelector('[data-food-dialog]');
  const dialogBody = dialog.querySelector('[data-food-dialog-body]');
  const status = document.querySelector('[data-food-status]');
  const locationForm = document.getElementById('food-location-request');
  const lat = document.getElementById('food-lat'), lon = document.getElementById('food-lon');
  const locationStatus = form.querySelector('[data-location-status]');
  const city = form.elements.city;
  const placeField = form.elements.place;
  const picker = form.querySelector('[data-food-locations]');
  const list = document.getElementById('food-places-list');
  let lookupSequence = 0;
  let lookupTimer;
  let appliedCenter = [lat.value, lon.value].join(',');
  let appliedSearch;
  let pending = false;
  let ratingCard;
  const html = source => new DOMParser().parseFromString(source, 'text/html');
  const inline = new Headers({'X-Food-Experience': '1'});
  const customizeDialog = form.querySelector('[data-food-customize-dialog]');
  if (customizeDialog?.showModal) {
    const trigger = form.querySelector('[data-food-customize]');
    const fallback = form.querySelector('[data-food-customize-fallback]');
    customizeDialog.append(fallback.querySelector('[data-food-customize-fields]'));
    fallback.remove();
    trigger.hidden = false;
    trigger.addEventListener('click', () => customizeDialog.showModal());
    customizeDialog.querySelector('[data-food-customize-close]').addEventListener('click', () => customizeDialog.close());
    customizeDialog.addEventListener('close', () => trigger.focus());
    customizeDialog.addEventListener('keydown', event => {
      if (event.key === 'Enter' && event.target.matches('input')) event.preventDefault();
    });
  }

  function discoverUrl() {
    const params = new URLSearchParams();
    for (const name of ['city', 'place', 'q', 'radius', 'dataset', 'trip']) {
      const value = form.elements.namedItem(name)?.value;
      if (value) params.set(name, value);
    }
    return '/food/?' + params;
  }

  function customize() {
    const preset = form.elements.preset.value || 'balanced';
    const factors = weights[preset] || dimensions.map(key => Number(form.elements[key].value));
    const budget = Number(form.elements.budget.value === 'custom' ? form.elements.custom_budget.value : form.elements.budget.value);
    const hygiene = Number(form.elements.min_hygiene.value);
    form.querySelector('[data-custom-budget]').hidden = form.elements.budget.value !== 'custom';
    form.querySelectorAll('[data-food-preset]').forEach(link => {
      if (link.dataset.foodPreset === preset) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
    const visible = [];
    for (const group of results.querySelectorAll('.food-results')) {
      const options = [...group.querySelectorAll('[data-food-card]')].map(card => {
        const data = card.querySelector('[data-food-metrics]').dataset;
        const rank = data.rank.split(',').reduce((sum, value, i) => sum + Number(value) * factors[i], 0);
        const hidden = (budget > 0 && (!data.price || Number(data.price) > budget)) ||
                       (hygiene > 0 && (!data.hygiene || Number(data.hygiene) < hygiene));
        card.hidden = hidden;
        card.querySelector('[data-best-match]').hidden = true;
        card.querySelector('[data-trade-off]').hidden = true;
        return {card, data, rank, hidden};
      });
      options.sort((a, b) => Number(!a.data.score) - Number(!b.data.score) || b.rank - a.rank ||
        Number(a.card.dataset.distance) - Number(b.card.dataset.distance));
      for (const option of options) {
        group.append(option.card);
        if (!option.hidden && option.card.dataset.source !== 'demo' &&
            option.data.score && Number(option.data.count) >= 5) visible.push(option);
      }
      let empty = group.querySelector('[data-filter-empty]');
      if (!empty && options.length) {
        empty = document.createElement('p');
        empty.dataset.filterEmpty = '';
        empty.textContent = 'No listings match these filters.';
        group.append(empty);
      }
      if (empty) empty.hidden = options.some(option => !option.hidden);
    }
    visible.sort((a, b) => b.rank - a.rank);
    const best = visible[0];
    if (!best) return;
    best.card.querySelector('[data-best-match]').hidden = false;
    const better = [
      ['quality', 'Higher quality score'],
      ['hygiene', 'Higher hygiene score'],
      ['value', 'Higher value score'],
    ];
    for (const candidate of visible.slice(1, 4)) {
      const a = candidate.data, b = best.data;
      const gains = better.filter(([key]) => Number(a[key]) > Number(b[key])).map(([, label]) => label);
      if (a.median && b.median && Number(a.median) < Number(b.median)) gains.push('Lower reported spending');
      const losses = better.filter(([key]) => Number(a[key]) < Number(b[key])).map(([key]) => 'lower ' + key);
      if (a.median && b.median && Number(a.median) > Number(b.median)) losses.push('higher reported spending');
      if (!gains.length || !losses.length) continue;
      const note = candidate.card.querySelector('[data-trade-off]');
      note.textContent = gains[0] + ' · ' + losses[0] + ' than Best Match';
      note.hidden = false;
    }
  }

  async function discover(force = false) {
    const center = [lat.value, lon.value].join(',');
    const url = discoverUrl();
    if (pending || (!force && center === appliedCenter && url === appliedSearch)) return;
    pending = true;
    status.textContent = 'Searching…';
    try {
      if (center !== appliedCenter) {
        const data = new FormData(locationForm);
        if (!lat.value && !lon.value) data.set('clear', '1');
        else {
          data.set('lat', lat.value);
          data.set('lon', lon.value);
        }
        const locationResponse = await fetch(locationForm.action, {method: 'POST', body: data});
        if (!locationResponse.ok) throw Error();
        appliedCenter = center;
        locationStatus.textContent = lat.value ? 'Using your approximate location.' : 'Using the selected city centre.';
      }
      const response = await fetch(url, {cache: 'no-store', headers: {'X-Food-Discovery': '1'}});
      if (!response.ok) throw Error();
      const next = html(await response.text()).querySelector('[data-food-results]');
      if (!next) throw Error();
      results.replaceWith(next);
      results = next;
      appliedSearch = url;
      history.replaceState(null, '', url);
      if (city.value.trim() && city.value !== 'Current location') {
        const choice = {id: placeField.value, label: city.value.trim()};
        try {
          localStorage.setItem('food-recent-locations', JSON.stringify(
            [choice, ...recentPlaces().filter(item => item.label !== choice.label)].slice(0, 5)));
        } catch (_) {}
      }
      status.textContent = 'Results updated.';
      customize();
    } catch (_) {
      status.textContent = 'Could not update discovery. Your current results are still available.';
    } finally {
      pending = false;
    }
  }

  async function openRating(card, url) {
    ratingCard = card;
    dialog.querySelector('h2').textContent = 'Rate ' + card.querySelector('h2').textContent.trim();
    const credit = card.querySelector('.food-maps-credit');
    dialog.querySelector('[data-food-dialog-credit]').replaceChildren(...(credit ? [credit.cloneNode(true)] : []));
    dialogBody.textContent = 'Loading…';
    dialog.showModal();
    const response = await fetch(url, {headers: inline, cache: 'no-store'});
    const experience = html(await response.text()).querySelector('[data-food-experience]');
    if (!response.ok || !experience) throw Error();
    dialogBody.replaceChildren(experience);
    updateExperience(experience);
    const heading = dialog.querySelector('h2');
    heading.tabIndex = -1;
    heading.focus();
  }

  let mutating = false;
  document.addEventListener('click', async event => {
    const preference = event.target.closest('[data-food-preset]');
    if (preference) {
      event.preventDefault();
      form.elements.preset.value = preference.dataset.foodPreset;
      customize();
      return;
    }
    const rate = event.target.closest('[data-food-rate]');
    if (!rate || !rate.closest('[data-food-results]')) return;
    event.preventDefault();
    if (mutating) return;
    mutating = true;
    try {
      await openRating(rate.closest('[data-food-card]'), rate.href);
    } catch (_) {
      dialogBody.textContent = 'Could not open rating. Refresh the page and try again.';
    } finally {
      mutating = false;
    }
  });

  document.addEventListener('submit', async event => {
    const current = event.target;
    const card = current.closest('[data-food-card]');
    const submitter = event.submitter;
    const action = submitter?.value;
    const selection = current.elements.namedItem('selection');
    const inDialog = current.matches('[data-food-experience]') && dialog.contains(current);
    if (!inDialog && (!card || (!current.matches('[data-food-save]') &&
        !(selection && ['rate', 'save'].includes(action))))) return;
    event.preventDefault();
    if (mutating) return;
    mutating = true;
    try {
      const body = new FormData(current, submitter);
      const response = await fetch(current.getAttribute('action'), {method: 'POST', headers: inline, body});
      if (inDialog && response.status === 422) {
        const invalid = html(await response.text()).querySelector('[data-food-experience]');
        if (!invalid) throw Error();
        dialogBody.replaceChildren(invalid);
        updateExperience(invalid);
        const error = invalid.querySelector('.errorlist');
        if (error) { error.tabIndex = -1; error.focus(); }
        return;
      }
      if (!response.ok || response.redirected) throw Error();
      const data = await response.json();
      if (inDialog) {
        const metrics = html(data.metrics).querySelector('[data-food-metrics]');
        ratingCard.querySelector('[data-food-metrics]').replaceWith(metrics);
        dialog.close();
        status.textContent = 'Experience submitted.';
        customize();
      } else if (selection && action === 'rate') {
        await openRating(card, data.rate_url);
      } else {
        const saved = selection || data.saved;
        if (selection) {
          const save = document.createElement('form');
          save.action = data.save_url;
          save.method = 'post';
          save.dataset.foodSave = '';
          save.append(current.elements.csrfmiddlewaretoken.cloneNode(), submitter);
          current.after(save);
        }
        submitter.value = saved ? 'remove' : 'save';
        submitter.setAttribute('aria-pressed', String(saved));
        submitter.title = saved ? 'Remove from saved' : 'Save';
        status.textContent = saved ? 'Restaurant saved.' : 'Restaurant removed from saved.';
      }
    } catch (_) {
      if (inDialog) {
        const note = document.createElement('p');
        note.setAttribute('role', 'alert');
        note.textContent = 'Could not submit your experience. Try again.';
        dialogBody.prepend(note);
      } else status.textContent = 'Could not update this restaurant. Try refreshing the results.';
    } finally {
      mutating = false;
    }
  });

  form.addEventListener('submit', event => {
    event.preventDefault();
    discover(event.submitter?.hasAttribute('data-food-refresh'));
  });
  form.querySelector('[data-use-location]').addEventListener('click', () => {
    if (!navigator.geolocation) { locationStatus.textContent = 'Select a city instead.'; return; }
    locationStatus.textContent = 'Waiting for browser location permission…';
    navigator.geolocation.getCurrentPosition(position => {
      lat.value = position.coords.latitude.toFixed(3);
      lon.value = position.coords.longitude.toFixed(3);
      city.value = 'Current location';
      placeField.value = '';
      discover();
    }, () => { locationStatus.textContent = 'Location unavailable or denied. Select a city instead.'; },
    {enableHighAccuracy:false, maximumAge:0, timeout:8000});
  });
  form.querySelector('[data-clear-location]').addEventListener('click', () => {
    lat.value = lon.value = '';
    if (city.value === 'Current location') city.value = '';
    discover();
  });
  function recentPlaces() {
    try {
      const values = JSON.parse(localStorage.getItem('food-recent-locations') || '[]');
      return Array.isArray(values) ? values.filter(item => item && typeof item.label === 'string' &&
        typeof item.id === 'string').slice(0, 5) : [];
    } catch (_) { return []; }
  }
  function closeLocations() {
    lookupSequence++;
    clearTimeout(lookupTimer);
    list.hidden = true;
    city.setAttribute('aria-expanded', 'false');
  }
  function addLocations(heading, entries) {
    if (!entries.length) return;
    const label = document.createElement('p');
    label.textContent = heading;
    list.append(label);
    for (const entry of entries) {
      const option = document.createElement('button');
      option.type = 'button';
      option.className = 'quiet';
      option.textContent = entry.label;
      option.addEventListener('click', () => {
        city.value = entry.label;
        placeField.value = entry.id;
        lat.value = lon.value = '';
        closeLocations();
        form.querySelector('button[type=submit]').focus();
        locationStatus.textContent = 'Location selected. Search to discover restaurants.';
      });
      list.append(option);
    }
  }
  async function suggestLocations(query) {
    const sequence = ++lookupSequence;
    try {
      const response = await fetch(picker.dataset.foodLocations + '?q=' + encodeURIComponent(query));
      if (!response.ok) throw Error();
      const data = await response.json();
      if (sequence !== lookupSequence) return;
      list.replaceChildren();
      if (!query) addLocations('Recent locations', recentPlaces());
      addLocations(query ? 'Offline matches' : 'Popular cities', data.locations);
      if (query && !data.locations.length) {
        addLocations('No offline match', [{id: '', label: query}]);
      }
      list.hidden = !list.childElementCount;
      city.setAttribute('aria-expanded', String(!list.hidden));
    } catch (_) {
      if (sequence === lookupSequence) closeLocations();
    }
  }
  city.addEventListener('focus', () => suggestLocations(''));
  city.addEventListener('input', () => {
    placeField.value = '';
    lat.value = lon.value = '';
    closeLocations();
    lookupTimer = setTimeout(() => suggestLocations(city.value.trim()), 150);
  });
  picker.addEventListener('keydown', event => {
    if (event.key === 'Escape') { closeLocations(); city.focus(); closeLocations(); }
    if (event.key === 'ArrowDown' && event.target === city && !list.hidden) {
      event.preventDefault();
      list.querySelector('button')?.focus();
    }
  });
  document.addEventListener('click', event => {
    if (!picker.contains(event.target)) closeLocations();
  });
  for (const name of ['budget','custom_budget','min_hygiene','preset']) {
    form.elements[name].addEventListener('change', customize);
  }
  for (const name of dimensions) {
    const control = form.elements[name];
    if (!control.value) control.value = 3;
    control.addEventListener('input', () => { form.elements.preset.value = 'custom'; customize(); });
  }
  appliedSearch = discoverUrl();
  customize();
})();
