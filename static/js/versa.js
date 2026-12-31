for (const zone of document.querySelectorAll('.upload-zone')) {
  const input = zone.querySelector('input[type=file]');
  const status = zone.querySelector('[role=status]');
  const clear = zone.querySelector('[data-clear]');
  const order = zone.querySelector('.upload-order');
  const form = zone.closest('form');
  function refresh() {
    const files = [...input.files];
    const bytes = files.reduce((size, file) => size + file.size, 0);
    const oversized = bytes > Number(zone.dataset.limit) || files.length > Number(zone.dataset.maxFiles);
    input.setCustomValidity(oversized ? 'The selected files exceed the upload limit.' : '');
    status.textContent = oversized ? 'The selected files exceed the upload limit.' :
      files.map(file => file.name + ' (' + Math.ceil(file.size / 1024) + ' KiB)').join(', ');
    clear.hidden = files.length === 0;
    if (order) {
      order.replaceChildren();
      files.forEach((file, index) => {
        const item = document.createElement('li');
        const name = document.createElement('span');
        name.textContent = file.name;
        item.append(name);
        for (const [direction, label] of [[-1, 'Move up'], [1, 'Move down']]) {
          const button = document.createElement('button');
          button.type = 'button';
          button.textContent = label;
          button.setAttribute('aria-label', label + ': ' + file.name);
          const destination = index + direction;
          button.disabled = destination < 0 || destination >= files.length;
          button.addEventListener('click', () => {
            [files[index], files[destination]] = [files[destination], files[index]];
            const moved = new DataTransfer();
            files.forEach(entry => moved.items.add(entry));
            input.files = moved.files;
            refresh();
            const updated = order.children[destination];
            updated.querySelector('button:not(:disabled)')?.focus();
            status.textContent = file.name + ' moved to position ' + (destination + 1) + '.';
          });
          item.append(button);
        }
        order.append(item);
      });
    }
  }
  input.addEventListener('change', refresh);
  clear.addEventListener('click', () => { input.value = ''; refresh(); input.focus(); });
  zone.addEventListener('dragover', event => { event.preventDefault(); zone.dataset.over = ''; });
  zone.addEventListener('dragleave', () => delete zone.dataset.over);
  zone.addEventListener('drop', event => {
    event.preventDefault(); delete zone.dataset.over;
    if (event.dataTransfer.files.length > Number(zone.dataset.maxFiles)) {
      status.textContent = 'Choose fewer files.'; return;
    }
    input.files = event.dataTransfer.files; refresh();
  });
  form.addEventListener('submit', () => { status.textContent = 'Processing…'; });
  window.addEventListener('pageshow', refresh);
}
for (const form of document.querySelectorAll('[data-document-conversion]')) {
  const panel = form.parentElement.querySelector('[data-document-result]');
  const input = form.querySelector('input[type=file]');
  const button = form.querySelector('[data-process-label]');
  const status = form.querySelector('[data-document-status]');
  const link = panel.querySelector('[data-file-link]');
  let url, pending;
  const resetResult = () => {
    if (url) URL.revokeObjectURL(url);
    url = null;
    link.removeAttribute('href');
    panel.querySelector('[data-file-info]').textContent = '';
    panel.hidden = true;
  };
  const clear = () => {
    pending?.abort();
    resetResult();
    status.textContent = '';
    form.querySelector('[data-clear]').click();
    input.focus();
  };
  panel.querySelector('[data-file-reset]').addEventListener('click', clear);
  form.querySelector('[data-clear]').addEventListener('click', () => {
    pending?.abort();
    resetResult();
    status.textContent = '';
  });
  input.addEventListener('change', resetResult);
  window.addEventListener('pagehide', () => {
    pending?.abort();
    resetResult();
    input.value = '';
  });
  const operation = form.elements.namedItem('operation');
  const updateLabel = () => {
    button.textContent = operation?.value === 'inspect' ? 'Inspect PDF' : button.dataset.processLabel;
  };
  operation?.addEventListener('change', updateLabel);
  updateLabel();
  form.addEventListener('submit', async event => {
    if (operation?.value === 'inspect') return;
    event.preventDefault();
    if (pending) return;
    resetResult();
    pending = new AbortController();
    const payload = new FormData(form);
    input.disabled = true;
    button.disabled = true;
    status.textContent = 'Processing…';
    try {
      const response = await fetch(form.action, {method: 'POST', body: payload,
        signal: pending.signal, headers: {'X-Studio-Download': '1'}});
      const disposition = response.headers.get('Content-Disposition') || '';
      const filename = /filename="?([^";]+)"?/.exec(disposition)?.[1];
      if (!response.ok || !filename) {
        const message = response.headers.get('Content-Type')?.startsWith('text/plain') ?
          await response.text() : '';
        throw Error(message || 'Processing failed. Check the files or refresh the page and try again.');
      }
      const blob = await response.blob();
      if (pending.signal.aborted) return;
      url = URL.createObjectURL(blob);
      link.href = url;
      link.download = filename;
      panel.querySelector('[data-file-info]').textContent =
        [filename, filename.split('.').pop().toUpperCase(), blob.size.toLocaleString() + ' bytes'].join(' · ');
      panel.hidden = false;
      status.textContent = 'Download ready.';
      form.querySelector('.upload-zone [role=status]').textContent = '';
      link.focus();
    } catch (error) {
      if (error.name !== 'AbortError') status.textContent = error.message;
    } finally {
      pending = null;
      input.disabled = false;
      button.disabled = false;
    }
  });
}
for (const expiry of document.querySelectorAll('[data-file-expiry]')) {
  const deadline = Date.parse(expiry.dateTime);
  const update = () => {
    const seconds = Math.ceil((deadline - Date.now()) / 1000);
    const minutes = Math.ceil(seconds / 60);
    if (seconds <= 0) {
      expiry.textContent = 'This result has expired. Please upload your file again.';
      document.querySelector('[data-temporary-download]').hidden = true;
      return;
    }
    expiry.textContent = seconds < 60 ? 'Available for less than a minute.' :
      'Available for another ' + minutes + (minutes === 1 ? ' minute.' : ' minutes.');
    window.setTimeout(update, Math.min(1000 * seconds, 15000));
  };
  update();
}
for (const table of document.querySelectorAll('main table')) {
  const wrapper = document.createElement('div');
  wrapper.className = 'table-scroll';
  wrapper.tabIndex = 0;
  wrapper.setAttribute('role', 'region');
  wrapper.setAttribute('aria-label', 'Scrollable table');
  table.before(wrapper); wrapper.append(table);
}
for (const toggle of document.querySelectorAll('[data-show-password]')) {
  toggle.addEventListener('change', () => {
    document.getElementById(toggle.dataset.showPassword).type = toggle.checked ? 'text' : 'password';
  });
}
const expenses = document.querySelector('#expenses');
if (expenses) {
  const status = document.querySelector('#expense-status');


  expenses.addEventListener('submit', async event => {
    const form = event.target;
    if (!form.matches('[data-delete-expense]')) return;
    event.preventDefault();
    const button = event.submitter;
    if (button) button.disabled = true;
    try {
      const response = await fetch(form.action, {method: 'POST', body: new FormData(form)});
      if (!response.ok || response.redirected) throw new Error('Deletion failed');
      location.reload();
    
      status.textContent = 'Expense deleted.';
    } catch (_) {
      status.textContent = 'Could not delete this expense. Try again.';
      if (button) button.disabled = false;
    }
  });

}
for (const copy of document.querySelectorAll('[data-copy]')) {
  if (!navigator.clipboard) continue;
  copy.hidden = false;
  copy.addEventListener('click', async () => {
    const status = document.querySelector('#copy-status');
    try {
      await navigator.clipboard.writeText((document.getElementById(copy.dataset.copy).value ?? document.getElementById(copy.dataset.copy).innerText).trim());
      status.textContent = 'Text copied.';
    } catch (_) {
      status.textContent = 'Copy failed. Select the text and copy it manually.';
    }
  });
}
const addQuestion = document.querySelector('#add-question');
if (addQuestion) {
  addQuestion.addEventListener('click', () => {
    const questions = document.querySelector('#quiz-questions');
    if (questions.children.length >= 100) return;
    const fragment = document.querySelector('#quiz-question-template').content.cloneNode(true);
    const input = fragment.querySelector('input');
    fragment.querySelector('legend').textContent = 'Question ' + (questions.children.length + 1);
    questions.append(fragment);
    input.focus();
  });
}
for (const form of document.querySelectorAll('[data-mark-read]')) {
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const record = form.closest('.record');
    const status = record.querySelector('[data-message-status]');
    try {
      const response = await fetch(form.action, {method: 'POST', body: new FormData(form)});
      if (!response.ok || response.redirected) throw new Error();
      record.querySelector('[data-read-state]').textContent = 'Read';
      record.querySelector('summary').focus();
      form.remove();
      status.textContent = 'Message marked as read.';
    } catch (_) {
      status.textContent = 'Could not update this message. Try again.';
    }
  });
}

const indiaCricket = document.querySelector('#india-cricket');
if (indiaCricket) {
  async function refreshIndiaScore() {
    try {
      const response = await fetch(indiaCricket.dataset.source);
      if (!response.ok) return;
      const markup = (await response.text()).trim();
      if (indiaCricket.contains(document.activeElement)) return;
      indiaCricket.innerHTML = markup;
      indiaCricket.hidden = !markup;
    } catch (_) {
      if (!indiaCricket.contains(document.activeElement)) indiaCricket.hidden = true;
    }
  }
  refreshIndiaScore();
  setInterval(() => {
    if (!document.hidden && !indiaCricket.hidden) refreshIndiaScore();
  }, 60000);
}
const cricketView = document.querySelector('#cricket-live-view');
if (cricketView) {
  const score = document.querySelector('#match-score');
  const status = document.querySelector('#match-update-status');
  const commentary = document.querySelector('#commentary-feed');
  const commentaryStatus = document.querySelector('#commentary-status');
  const refresh = document.querySelector('#match-refresh');
  const summary = document.querySelector('#match-summary');
  const tabList = document.querySelector('.cricket-tabs');
  const tabs = [...tabList.querySelectorAll('button')];
  const panels = tabs.map(tab => document.getElementById(tab.getAttribute('aria-controls')));
  const compact = matchMedia('(max-width: 850px)');
  let selected = location.hash === '#ball-commentary' ? 1 : 0;

  function applyTabs() {
    tabList.hidden = !compact.matches;
    if (compact.matches) tabList.setAttribute('role', 'tablist');
    else tabList.removeAttribute('role');
    tabs.forEach((tab, index) => {
      const panel = panels[index];
      panel.hidden = compact.matches && selected !== index;
      if (compact.matches) {
        tab.setAttribute('role', 'tab');
        tab.setAttribute('aria-selected', String(selected === index));
        tab.tabIndex = selected === index ? 0 : -1;
        panel.setAttribute('role', 'tabpanel');
        panel.setAttribute('aria-labelledby', tab.id);
        panel.tabIndex = 0;
      } else {
        for (const attribute of ['role', 'aria-selected', 'tabindex']) tab.removeAttribute(attribute);
        panel.removeAttribute('role');
        panel.removeAttribute('tabindex');
        if (index === 1) panel.setAttribute('aria-labelledby', 'commentary-title');
        else panel.removeAttribute('aria-labelledby');
      }
    });
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => {
      selected = index;
      applyTabs();
    });
    tab.addEventListener('keydown', event => {
      const next = {ArrowLeft: (index + 1) % 2, ArrowRight: (index + 1) % 2, Home: 0, End: 1};
      if (!(event.key in next)) return;
      event.preventDefault();
      selected = next[event.key];
      applyTabs();
      tabs[selected].focus();
    });
  });
  compact.addEventListener('change', applyTabs);
  applyTabs();
  const latest = new URL(cricketView.dataset.commentaryUrl, location.href).href;
  let commentaryURL = latest;
  let commentaryRequest;
  let scorePending = false;
  let scoreMarkup;
  const live = () => ['in', 'unknown'].includes(score.querySelector('[data-match-state]')?.dataset.matchState);
  const statusText = () => {
    if (score.querySelector('[data-stale="true"]')) {
      status.textContent = 'The live feed is temporarily unavailable.';
    } else {
      status.textContent = live() ? 'Updates automatically about every 45 seconds.' : 'Automatic updates are paused for this match.';
    }
  };
  function prepareTables(root) {
    for (const table of root.querySelectorAll('table')) {
      if (table.parentElement.classList.contains('table-scroll')) continue;
      const wrapper = document.createElement('div');
      wrapper.className = 'table-scroll';
      wrapper.tabIndex = 0;
      wrapper.setAttribute('role', 'region');
      wrapper.setAttribute('aria-label', table.caption?.textContent || 'Scrollable score table');
      table.before(wrapper);
      wrapper.append(table);
    }
  }
  async function getMarkup(url, signal) {
    const response = await fetch(url, {signal, cache: 'no-store'});
    if (!response.ok) throw new Error('Feed unavailable');
    return response.text();
  }
  async function loadCommentary(url, userInitiated = false) {
    commentaryRequest?.abort();
    const controller = new AbortController();
    commentaryRequest = controller;
    try {
      const markup = await getMarkup(url, controller.signal);
      if (controller.signal.aborted || (!userInitiated && commentary.contains(document.activeElement))) return;
      commentary.innerHTML = markup;
      commentaryURL = url;
      commentaryStatus.textContent = '';
      if (userInitiated) {
        const target = document.querySelector('#commentary-title');
        target.tabIndex = -1;
        target.focus();
      }
    } catch (error) {
      if (error.name !== 'AbortError') commentaryStatus.textContent = 'Could not update commentary. Try again shortly.';
    }
  }
  commentary.addEventListener('click', event => {
    const link = event.target.closest('[data-commentary-page]');
    if (!link || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    loadCommentary(link.href, true);
  });
  async function updateScore(manual = false) {
    if (scorePending) return;
    scorePending = true;
    refresh.setAttribute('aria-disabled', 'true');
    if (manual) status.textContent = 'Checking for new scores…';
    try {
      const markup = await getMarkup(cricketView.dataset.scoreUrl);
      const next = document.createElement('template');
      next.innerHTML = markup;
      const stale = Boolean(next.content.querySelector('[data-stale="true"]'));
      if (markup !== scoreMarkup && !score.contains(document.activeElement)) {
        const opened = [...score.querySelectorAll('details')].filter(item => item.open)
          .map(item => item.querySelector('summary').textContent);
        score.replaceChildren(next.content);
        const summaryTemplate = score.querySelector('[data-match-summary]');
        summary.replaceChildren(...(summaryTemplate ? [summaryTemplate.content.cloneNode(true)] : []));
        for (const item of score.querySelectorAll('details')) {
          item.open = opened.includes(item.querySelector('summary').textContent);
        }
        prepareTables(score);
        scoreMarkup = markup;
      }
      if (stale) status.textContent = 'The live feed is temporarily unavailable. Showing the last available scorecard.';
      else if (manual) status.textContent = 'Scorecard checked.';
      else statusText();
    } catch (_) {
      status.textContent = 'Could not update scores. The previous scorecard is still shown.';
    } finally {
      scorePending = false;
      refresh.removeAttribute('aria-disabled');
    }
    if (commentaryURL === latest) loadCommentary(latest);
  }
  refresh.addEventListener('click', () => updateScore(true));
  statusText();
  loadCommentary(latest);
  setInterval(() => {
    if (!document.hidden && live()) updateScore();
  }, 45000);
}



for (const button of document.querySelectorAll('[data-export-text]')) {
  const input = document.getElementById(button.dataset.exportText);
  const details = document.getElementById(button.getAttribute('aria-describedby'));
  const filename = 'extracted-text.txt';
  let url;
  const release = () => {
    if (url) URL.revokeObjectURL(url);
    url = null;
  };
  const update = () => {
    if (details) {
      details.textContent = [filename, 'TXT', new Blob([input.value]).size.toLocaleString() + ' bytes'].join(' · ');
      details.hidden = false;
    }
  };
  update();
  input.addEventListener('input', update);
  window.addEventListener('pagehide', release);
  button.hidden = false;
  button.addEventListener('click', () => {
    release();
    url = URL.createObjectURL(new Blob([input.value], {type: 'text/plain;charset=utf-8'}));
    const currentUrl = url;
    const link = document.createElement('a');
    link.href = currentUrl;
    link.download = filename;
    link.click();
    setTimeout(() => { if (url === currentUrl) release(); }, 1000);
  });
}


