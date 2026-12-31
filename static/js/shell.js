(() => {
  const menu = document.getElementById('shell-menu');
  const drawer = document.getElementById('mobile-nav');
  const palette = document.getElementById('tool-palette');
  const sidebarToggle = document.getElementById('sidebar-toggle');
  const mobile = matchMedia('(max-width: 860px)');
  const root = document.documentElement;

  function syncNavigation() {
    if (!mobile.matches && drawer.open) drawer.close();
    menu.setAttribute('aria-expanded', String(drawer.open));
    const expanded = root.dataset.sidebar === 'expanded';
    sidebarToggle.setAttribute('aria-expanded', String(expanded));
    sidebarToggle.setAttribute('aria-label', expanded ? 'Collapse sidebar' : 'Expand sidebar');
    sidebarToggle.title = expanded ? 'Collapse sidebar' : 'Expand sidebar';
  }

  menu.addEventListener('click', () => {
    if (mobile.matches) drawer.showModal();
    syncNavigation();
  });
  sidebarToggle.addEventListener('click', () => {
    root.dataset.sidebar = root.dataset.sidebar === 'expanded' ? 'collapsed' : 'expanded';
    syncNavigation();
  });
  drawer.addEventListener('close', syncNavigation);
  mobile.addEventListener('change', syncNavigation);
  syncNavigation();

  const homepageQuery = document.getElementById('tool-search');
  const query = homepageQuery || document.getElementById('palette-query');
  const searchTrigger = document.getElementById('shell-search');
  const entries = [...document.querySelectorAll(homepageQuery ? '[data-tool]' : '#palette-results li')];
  const categories = [...document.querySelectorAll('.tool-filters [data-category]')];
  const groups = [...document.querySelectorAll('.workspace-group')];
  const clear = query.closest('.tool-search-field').querySelector('.tool-search-clear');
  const empty = document.getElementById(homepageQuery ? 'no-tools' : 'palette-empty');
  const count = document.getElementById('tool-count');
  const index = entries.map(entry => ({
    entry,
    category: entry.dataset.tool,
    text: [entry.textContent, entry.dataset.tool, entry.dataset.keywords, entry.dataset.search]
      .filter(Boolean).join(' ').toLowerCase()
  }));
  let active = 'All';

  const shortcut = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ K' : 'Ctrl K';
  document.querySelectorAll('[data-search-shortcut]').forEach(label => { label.textContent = shortcut; });

  function filter() {
    const tokens = query.value.trim().toLowerCase().split(/\s+/);
    let matches = 0;
    for (const {entry, category, text} of index) {
      entry.hidden = (active !== 'All' && category !== active) ||
        !tokens.every(token => text.includes(token));
      if (!entry.hidden) matches++;
    }
    for (const group of groups) group.hidden = !group.querySelector('[data-tool]:not([hidden])');
    clear.hidden = !query.value;
    empty.hidden = matches > 0;
    if (count) count.textContent = matches + ' tools found';
  }

  function openSearch() {
    if (drawer.open) drawer.close();
    if (palette && !palette.open) palette.showModal();
    query.focus();
  }

  searchTrigger?.addEventListener('click', openSearch);
  document.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      openSearch();
    }
  });
  query.addEventListener('input', filter);
  clear.addEventListener('click', () => {
    query.value = '';
    filter();
    query.focus();
  });
  for (const button of categories) {
    button.addEventListener('click', () => {
      active = button.dataset.category;
      categories.forEach(item => item.setAttribute('aria-pressed', String(item === button)));
      filter();
    });
  }
  query.addEventListener('keydown', event => {
    if (!['ArrowDown', 'Enter'].includes(event.key)) return;
    const entry = entries.find(item => !item.hidden);
    const link = entry?.matches('a') ? entry : entry?.querySelector('a');
    if (!link) return;
    event.preventDefault();
    if (event.key === 'Enter') link.click();
    else link.focus();
  });
  filter();

  for (const opener of document.querySelectorAll('[data-open-dialog]')) {
    opener.addEventListener('click', event => {
      const dialog = document.getElementById(opener.dataset.openDialog);
      if (dialog?.showModal) {
        event.preventDefault();
        dialog.showModal();
      }
    });
  }

  for (const button of document.querySelectorAll('[data-print]')) {
    button.addEventListener('click', () => window.print());
  }

  const timezoneForm = document.getElementById('browser-timezone');
  const logoutForm = document.querySelector('[data-sign-out]');
  logoutForm?.addEventListener('submit', async event => {
    event.preventDefault();
    const button = logoutForm.querySelector('button[type=submit]');
    const status = logoutForm.querySelector('[role=status]');
    if (button.disabled) return;
    button.disabled = true;
    status.textContent = '';
    try {
      const response = await fetch(logoutForm.action, {
        method: 'POST', mode: 'same-origin', credentials: 'same-origin',
        referrerPolicy: 'origin', body: new FormData(logoutForm),
      });
      if (!response.ok || !response.redirected) throw Error('Sign-out rejected');
      window.location.assign(response.url);
    } catch (_) {
      status.textContent = 'Could not sign out. Open VersaToolbox directly in a browser tab, reload, and try again.';
      button.disabled = false;
    }
  });
  const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  if (timezoneForm && browserZone && browserZone !== timezoneForm.dataset.zone) {
    const form = new FormData(timezoneForm);
    form.set('timezone', browserZone);
    fetch(timezoneForm.action, {method: 'POST', body: form}).then(async response => {
      if (response.ok && (await response.json()).changed && timezoneForm.dataset.method === 'GET' &&
          !document.querySelector('[data-food-search]')) {
        window.location.reload();
      }
    }).catch(() => {});
  }

  const controls = [...document.querySelectorAll('.shell-control')];
  const appearance = document.getElementById('appearance');
  const mode = root.dataset.theme || 'system';
  appearance.querySelector('input[value="' + mode + '"]').checked = true;
  appearance.addEventListener('change', event => {
    const preference = event.target.value;
    if (preference === 'system') delete root.dataset.theme;
    else root.dataset.theme = preference;
    try { localStorage.setItem('versa-theme', preference); } catch (_) {}
  });

  for (const control of controls) {
    control.addEventListener('toggle', () => {
      if (control.open) controls.filter(other => other !== control).forEach(other => { other.open = false; });
    });
    control.addEventListener('keydown', event => {
      if (event.key === 'Escape' && control.open) {
        control.open = false;
        control.querySelector('summary').focus();
      }
    });
  }
  document.addEventListener('click', event => {
    controls.filter(control => !control.contains(event.target)).forEach(control => { control.open = false; });
  });

  for (const dialog of [drawer, palette].filter(Boolean)) {
    dialog.addEventListener('click', event => {
      if (event.target.closest('a, [data-close-dialog]')) dialog.close();
      else if (event.target === dialog) {
        const bounds = dialog.getBoundingClientRect();
        if (event.clientX < bounds.left || event.clientX > bounds.right ||
            event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
      }
    });
  }
})();

