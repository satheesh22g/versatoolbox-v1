(() => {
  const form = document.querySelector('.image-editor');
  if (!form) return;
  const field = name => form.elements.namedItem(name);
  const find = selector => form.querySelector(selector);
  const input = field('files');
  const original = find('#image-original');
  const result = find('#image-result');
  const draft = find('#image-draft');
  let draftTimer, logoUrl;
  const logoPreview = new Image();
  logoPreview.addEventListener('load', queueDraft);

  function updateLogo() {
    if (logoUrl) URL.revokeObjectURL(logoUrl);
    logoUrl = null;
    logoPreview.removeAttribute('src');
    const logo = field('logo')?.files[0];
    if (logo && logo.size <= Number(form.dataset.limit)) {
      logoUrl = URL.createObjectURL(logo);
      logoPreview.src = logoUrl;
    }
  }
  const frame = find('.image-frame');
  const cropBox = find('.image-crop-box');
  const status = find('[data-image-status]');
  const download = find('[data-download]');
  const downloadInfo = find('[data-image-download-info]');
  const resultPrivacy = find('[data-privacy=result]');
  const localPrivacy = find('[data-privacy=local]');
  const drop = find('.image-drop');
  const list = find('.image-file-list');
  const tabs = find('.image-preview-tabs');
  const cropFields = ['x', 'y', 'crop_width', 'crop_height'];
  const cropTools = ['crop', 'passport', 'signature'];
  let files = [], originalUrl, resultUrls = [], originalFormat = '', request, drag, lastSettings;
  const active = () => field('action')?.value || form.dataset.operation;
  const bytes = value => value < 1024 ? value + ' B' : (value / 1024).toFixed(1) + ' KB';
  const info = (measurement, name = '') => [name, measurement.format,
    measurement.width && measurement.height ? measurement.width + ' × ' + measurement.height + ' px' : '',
    bytes(measurement.bytes)].filter(Boolean).join(' · ');
  const formatOf = file => ({
    jpg: 'JPEG', jpeg: 'JPEG', png: 'PNG', webp: 'WEBP', bmp: 'BMP', tiff: 'TIFF', tif: 'TIFF'
  }[file.name.split('.').pop().toLowerCase()] || '');
  const outputFormat = () => field('format').disabled ? originalFormat : field('format').value || originalFormat;

  function show(mode) {
    find('[data-panel=original]').hidden = !files.length || mode === 'processed';
    const hasPreview = result.hasAttribute('src') || !draft.hidden;
    find('[data-panel=processed]').hidden = !hasPreview || mode === 'original';
    for (const button of tabs.querySelectorAll('button')) {
      button.setAttribute('aria-pressed', String(button.dataset.preview === mode));
      button.disabled = button.dataset.preview !== 'original' && !hasPreview;
    }
  }

  function clearOutput() {
    for (const url of resultUrls) URL.revokeObjectURL(url);
    resultUrls = [];
    result.removeAttribute('src');
    result.hidden = false;
    draft.hidden = true;
    draft.width = draft.height = 0;
    download.removeAttribute('href');
    download.hidden = true;
    downloadInfo.hidden = resultPrivacy.hidden = localPrivacy.hidden = true;
    downloadInfo.textContent = '';
    find('[data-output-info]').textContent = '';
    for (const item of list.querySelectorAll('[data-batch-result]')) item.remove();
    const metadata = find('[data-metadata]');
    metadata.replaceChildren();
    metadata.hidden = true;
    lastSettings = null;
    show('original');
  }

  function commonControls() {
    const operation = active();
    for (const element of form.querySelectorAll('[data-options]')) {
      element.hidden = !element.dataset.options.split(' ').includes(operation);
      for (const control of element.querySelectorAll('input, select, button')) {
        control.disabled = Boolean(control.closest('[data-options][hidden]'));
      }
    }
    for (const option of field('format').options) {
      option.hidden = operation === 'compress' && ['BMP', 'TIFF'].includes(option.value);
    }
    if (field('format').selectedOptions[0]?.hidden) field('format').value = '';
    const lossy = find('[data-lossy]');
    lossy.hidden = !['JPEG', 'WEBP'].includes(outputFormat()) || operation === 'metadata';
    field('quality').disabled = lossy.hidden;
    const percentage = field('resize_mode')?.value === 'percent';
    if (find('[data-percent]')) find('[data-percent]').hidden = !percentage || operation !== 'resize';
    if (find('[data-dimensions]')) find('[data-dimensions]').hidden = percentage && operation === 'resize';
    for (const display of form.querySelectorAll('[data-value-for]')) {
      display.value = field(display.dataset.valueFor).value;
    }
    const cropping = cropTools.includes(operation);
    frame.toggleAttribute('data-cropping', cropping);
    cropBox.hidden = !cropping || !original.naturalWidth;
    if (cropping) setCropOverlay();
    queueDraft();
    if (operation === 'rotate') {
      const angle = Number(field('rotation').value);
      const scale = angle % 180 && original.naturalWidth && original.naturalHeight ?
        Math.min(original.naturalWidth / original.naturalHeight, original.naturalHeight / original.naturalWidth, 1) : 1;
      original.style.transform = 'scale(' + scale + ') scaleX(' + (field('flip_x').checked ? -1 : 1) +
        ') scaleY(' + (field('flip_y').checked ? -1 : 1) + ') rotate(' + angle + 'deg)';
    }
  }

  function selection(items) {
    request?.abort();
    if (originalUrl) URL.revokeObjectURL(originalUrl);
    originalUrl = null;
    original.removeAttribute('src');
    find('[data-original-info]').textContent = '';
    originalFormat = '';
    clearOutput();
    files = [];
    list.replaceChildren();
    status.textContent = '';
    if (items.length > Number(form.dataset.count) ||
        items.reduce((sum, item) => sum + item.size, 0) > Number(form.dataset.limit)) {
      status.textContent = 'Choose files within the displayed count and total size limits.';
    } else {
      files = [...items];
    }
    const first = files[0];
    find('[data-selection]').textContent = !first ? 'Nothing selected' :
      files.length === 1 ? first.name : files.length + ' images selected';
    tabs.hidden = !first;
    find('.image-empty').hidden = Boolean(first);
    if (first) {
      originalFormat = formatOf(first);
      originalUrl = URL.createObjectURL(first);
      find('[data-original-info]').textContent = info({format: originalFormat, bytes: first.size}, first.name);
      original.src = originalUrl;
      if (cropTools.includes(active())) updateCrop([0, 0, 100, 100]);
    }
    if (form.dataset.operation === 'batch') {
      files.forEach((file, index) => {
        const row = document.createElement('li');
        row.textContent = file.name + ' · ' + bytes(file.size) + ' ';
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.textContent = 'Remove';
        remove.setAttribute('aria-label', 'Remove ' + file.name);
        remove.onclick = () => selection(files.filter((_, i) => index !== i));
        row.append(remove);
        list.append(row);
      });
    }
    show('original');
    commonControls();
  }

  original.addEventListener('load', () => {
    const width = original.naturalWidth, height = original.naturalHeight;
    const first = files[0];
    if (!first) return;
    if (width * height > Number(form.dataset.pixels) || Math.max(width, height) > 12000) {
      selection([]);
      status.textContent = 'The original exceeds the decoded dimension limit.';
      return;
    }
    find('[data-original-info]').textContent = info({format: originalFormat, width, height, bytes: first.size}, first.name);
    commonControls();
  });
  original.addEventListener('error', () => {
    if (files.length) status.textContent = 'This format cannot be previewed by your browser. The server will validate it when processing.';
  });
  input.addEventListener('change', () => {
    selection([...input.files]);
    input.value = '';
  });
  drop.addEventListener('dragover', event => { event.preventDefault(); drop.dataset.over = ''; });
  drop.addEventListener('dragleave', () => delete drop.dataset.over);
  drop.addEventListener('drop', event => {
    event.preventDefault();
    delete drop.dataset.over;
    selection([...event.dataTransfer.files]);
  });
  tabs.addEventListener('click', event => {
    if (event.target.dataset.preview) show(event.target.dataset.preview);
  });

  function setCropOverlay() {
    if (!field('x')) return;
    const values = cropFields.map(name => field(name).value + '%');
    [cropBox.style.left, cropBox.style.top, cropBox.style.width, cropBox.style.height] = values;
  }

  function updateCrop(values) {
    cropFields.forEach((name, index) => { field(name).value = Number(values[index].toFixed(2)); });
    setCropOverlay();
    queueDraft();
  }

  function queueDraft() {
    window.clearTimeout(draftTimer);
    draftTimer = window.setTimeout(drawDraft, 160);
  }

  function drawDraft() {
    const action = active();
    if (result.hasAttribute('src') || !original.naturalWidth ||
        !['crop', 'resize', 'passport', 'signature', 'watermark'].includes(action) ||
        form.dataset.operation === 'batch') return;
    const iw = original.naturalWidth, ih = original.naturalHeight;
    const crop = cropTools.includes(action) ? cropFields.map(name => Number(field(name).value) / 100) : [0, 0, 1, 1];
    let [sx, sy, sw, sh] = [iw * crop[0], ih * crop[1], iw * crop[2], ih * crop[3]];
    if (!(sw > 0 && sh > 0)) return;
    let [ow, oh] = [sw, sh];
    if (['resize', 'passport', 'signature'].includes(action)) {
      const factor = ({mm: Number(field('dpi')?.value) / 25.4,
                       cm: Number(field('dpi')?.value) / 2.54})[field('unit')?.value] || 1;
      const wanted = [Number(field('width').value) * factor, Number(field('height').value) * factor];
      if (field('resize_mode')?.value === 'percent') {
        const scale = Number(field('percent').value) / 100;
        [ow, oh] = [sw * scale, sh * scale];
      } else if (action === 'passport') {
        [ow, oh] = wanted;
        const factor = Math.max(ow / sw, oh / sh);
        sx += (sw - ow / factor) / 2;
        sy += (sh - oh / factor) / 2;
        [sw, sh] = [ow / factor, oh / factor];
      } else if (field('lock_aspect')?.checked || field('resize_mode')?.value === 'fit') {
        const scale = Math.min(wanted[0] / sw, wanted[1] / sh);
        [ow, oh] = [sw * scale, sh * scale];
      } else {
        [ow, oh] = wanted;
      }
      if (field('no_upscale')?.checked) [ow, oh] = [Math.min(sw, ow), Math.min(sh, oh)];
    }
    if (!(ow > 0 && oh > 0)) return;
    const scale = Math.min(1, 480 / Math.max(ow, oh));
    draft.width = Math.max(1, Math.round(ow * scale));
    draft.height = Math.max(1, Math.round(oh * scale));
    const context = draft.getContext('2d');
    if (action === 'passport' || outputFormat() === 'JPEG') {
      context.fillStyle = field('background')?.value || '#ffffff';
      context.fillRect(0, 0, draft.width, draft.height);
    }
    if (action === 'signature' && field('grayscale')?.checked) context.filter = 'grayscale(1)';
    context.drawImage(original, sx, sy, sw, sh, 0, 0, draft.width, draft.height);
    if (action === 'watermark') drawWatermarkDraft(context, scale);
    result.hidden = true;
    draft.hidden = false;
    find('[data-output-info]').textContent = 'Draft · ' + Math.round(ow) + ' × ' + Math.round(oh) + ' px';
    show('both');
  }

  function drawWatermarkDraft(context, scale) {
    const text = field('text').value;
    const hasLogo = Boolean(field('logo').files.length);
    if (hasLogo ? !logoPreview.naturalWidth : !text) return;
    const margin = Number(field('margin').value) * scale;
    const font = Number(field('font_size').value) * scale;
    const position = field('position').value;
    context.save();
    context.font = font + 'px sans-serif';
    context.fillStyle = field('color').value;
    context.globalAlpha = Number(field('opacity').value) / 100;
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    const factor = hasLogo ? Math.min(1, draft.width / 3 / logoPreview.naturalWidth,
                                     draft.height / 3 / logoPreview.naturalHeight) : 0;
    const width = hasLogo ? logoPreview.naturalWidth * factor : Math.min(draft.width, context.measureText(text).width);
    const height = hasLogo ? logoPreview.naturalHeight * factor : font;
    function draw(x, y) {
      context.save();
      context.translate(x, y);
      context.rotate(-Number(field('angle').value) * Math.PI / 180);
      if (hasLogo) context.drawImage(logoPreview, -width / 2, -height / 2, width, height);
      else context.fillText(text, 0, 0, draft.width);
      context.restore();
    }
    if (position === 'repeat') {
      for (let y = height / 2; y < draft.height; y += Math.max(24, height + margin)) {
        for (let x = width / 2; x < draft.width; x += Math.max(24, width + margin)) draw(x, y);
      }
    } else {
      const x = position.includes('left') ? margin + width / 2 :
        position.includes('right') ? draft.width - margin - width / 2 : draft.width / 2;
      const y = position.includes('top') ? margin + height / 2 :
        position.includes('bottom') ? draft.height - margin - height / 2 : draft.height / 2;
      draw(Math.min(draft.width - width / 2, Math.max(width / 2, x)),
           Math.min(draft.height - height / 2, Math.max(height / 2, y)));
    }
    context.restore();
  }

  function ratio() {
    const select = find('[data-ratio]');
    if (!select) return 0;
    return select.value === 'custom' ? Number(find('[data-custom-ratio] input').value) : Number(select.value);
  }

  function fitRatio(x, y, width, height) {
    const aspect = ratio() * original.naturalHeight / original.naturalWidth;
    if (aspect > 0) {
      width = Math.min(width, height * aspect);
      height = width / aspect;
    }
    return [x, y, width, height];
  }

  function point(event) {
    const bounds = frame.getBoundingClientRect();
    const clamp = number => Math.max(0, Math.min(100, number));
    return [clamp(100 * (event.clientX - bounds.left) / bounds.width),
            clamp(100 * (event.clientY - bounds.top) / bounds.height)];
  }

  frame.addEventListener('pointerdown', event => {
    if (!frame.hasAttribute('data-cropping') || !original.naturalWidth || event.button !== 0) return;
    frame.setPointerCapture(event.pointerId);
    drag = point(event);
    clearOutput();
  });
  frame.addEventListener('pointermove', event => {
    if (!drag) return;
    const [x, y] = point(event);
    const [startX, startY] = drag;
    const width = Math.abs(x - startX), height = Math.abs(y - startY);
    if (width >= .1 && height >= .1) updateCrop(fitRatio(Math.min(x, startX), Math.min(y, startY), width, height));
  });
  frame.addEventListener('lostpointercapture', () => { drag = null; });
  find('[data-reset-crop]')?.addEventListener('click', () => {
    clearOutput();
    updateCrop([0, 0, 100, 100]);
  });
  find('[data-reset-orientation]')?.addEventListener('click', () => {
    field('rotation').value = '0';
    field('flip_x').checked = field('flip_y').checked = false;
    clearOutput();
    commonControls();
  });

  form.addEventListener('input', event => {
    if (event.target === input) return;
    if (event.target === field('logo')) updateLogo();
    if (event.target.matches('[data-ratio], [data-custom-ratio] input')) {
      find('[data-custom-ratio]').hidden = find('[data-ratio]').value !== 'custom';
      if (original.naturalWidth) {
        const [, , width, height] = fitRatio(0, 0, 100, 100);
        updateCrop([(100 - width) / 2, (100 - height) / 2, width, height]);
      }
    }
    if (event.target.matches('[data-size-preset]') && event.target.value) {
      const [width, height, unit] = event.target.value.split(',');
      field('width').value = width;
      field('height').value = height;
      if (field('unit')) field('unit').value = unit;
    }
    if (request) request.abort();
    clearOutput();
    commonControls();
  });

  function displayMetadata(originalInfo) {
    const panel = find('[data-metadata]');
    panel.replaceChildren();
    for (const [label, value] of Object.entries({
      'Camera': originalInfo.camera || 'Not present', 'Timestamp': originalInfo.timestamp || 'Not present',
      'EXIF': originalInfo.exif ? 'Present' : 'Absent', 'GPS': originalInfo.gps ? 'Present' : 'Absent',
      'ICC profile': originalInfo.icc ? 'Present' : 'Absent'
    })) {
      const term = document.createElement('dt'), detail = document.createElement('dd');
      term.textContent = label;
      detail.textContent = value;
      panel.append(term, detail);
    }
    panel.hidden = false;
  }

  function filename(response) {
    return /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') || '')?.[1] || 'versa-image';
  }

  async function batchEntries(blob, entries, signal) {
    // The server writes seekable, uncompressed ZIP entries with local sizes.
    let offset = 0;
    const rows = [...list.children];
    for (const [index, entry] of entries.entries()) {
      const row = rows[index];
      const summary = document.createElement('span');
      summary.dataset.batchResult = '';
      summary.textContent = entry.error ? entry.error : info(entry, entry.name) +
        (entry.target_met === false ? ' · Size limit not met' : '');
      row.append(summary);
      if (entry.error) continue;
      const header = new DataView(await blob.slice(offset, offset + 30).arrayBuffer());
      if (signal.aborted) return;
      if (header.byteLength !== 30 || header.getUint32(0, true) !== 0x04034b50 ||
          header.getUint16(8, true) !== 0 || header.getUint32(18, true) !== entry.bytes) break;
      const start = offset + 30 + header.getUint16(26, true) + header.getUint16(28, true);
      offset = start + entry.bytes;
      const link = document.createElement('a');
      link.dataset.batchResult = '';
      link.className = 'action';
      link.href = URL.createObjectURL(blob.slice(start, offset));
      resultUrls.push(link.href);
      link.download = entry.name;
      link.textContent = 'Download';
      row.append(link);
    }
  }

  async function render(inspect = false) {
    if (request) return;
    if (!files.length) { status.textContent = 'Choose an image first.'; return; }
    const payload = new FormData(form);
    payload.delete('files');
    for (const file of files) payload.append('files', file);
    if (!payload.get('logo')?.size) payload.delete('logo');
    const settings = JSON.stringify([...payload].map(([key, value]) => [key, typeof value === 'string' ? value : value.name]));
    if (!inspect && settings === lastSettings) { status.textContent = 'The current result already uses these settings.'; return; }
    if (inspect) payload.set('inspect', '1');
    if (!inspect && active() === 'rotate' && originalFormat === 'JPEG' && outputFormat() === 'JPEG' &&
        original.naturalWidth && !original.hidden) {
      const selected = files[0];
      const signature = new Uint8Array(await selected.slice(0, 3).arrayBuffer());
      if (selected !== files[0]) return;
      if (signature[0] === 255 && signature[1] === 216 && signature[2] === 255) {
        const angle = Number(field('rotation').value);
        const canvas = document.createElement('canvas');
        canvas.width = angle % 180 ? original.naturalHeight : original.naturalWidth;
        canvas.height = angle % 180 ? original.naturalWidth : original.naturalHeight;
        const context = canvas.getContext('2d');
        context.translate(canvas.width / 2, canvas.height / 2);
        context.scale(field('flip_x').checked ? -1 : 1, field('flip_y').checked ? -1 : 1);
        context.rotate(angle * Math.PI / 180);
        context.drawImage(original, -original.naturalWidth / 2, -original.naturalHeight / 2);
        const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', Number(field('quality').value) / 100));
        if (selected !== files[0]) return;
        if (blob?.type === 'image/jpeg') {
          clearOutput();
          const url = URL.createObjectURL(blob);
          resultUrls.push(url);
          result.src = url;
          download.href = url;
          download.download = (field('prefix').value || 'versa-image') + '.jpg';
          download.hidden = false;
          download.textContent = 'Download';
          downloadInfo.textContent = info({format: 'JPEG', bytes: blob.size}, download.download);
          downloadInfo.hidden = resultPrivacy.hidden = localPrivacy.hidden = false;
          find('[data-output-info]').textContent = info({format: 'JPEG', width: canvas.width,
            height: canvas.height, bytes: blob.size});
          show('both');
          status.textContent = 'Download ready.';
          lastSettings = settings;
          return;
        }
      }
    }
    const pending = new AbortController();
    request = pending;
    const submit = find('button[type=submit]');
    submit.disabled = true;
    status.textContent = inspect ? 'Reading image metadata…' : 'Processing images…';
    try {
      const response = await fetch(location.href, {method: 'POST', body: payload, signal: pending.signal});
      if (!response.ok) {
        const body = response.headers.get('Content-Type')?.includes('application/json') ? await response.json() : {};
        throw Error(body.error || 'Processing failed. Check the upload limit or refresh the page.');
      }
      if (inspect) {
        const details = await response.json();
        if (pending.signal.aborted) return;
        displayMetadata(details);
        status.textContent = 'Original metadata read.';
        return;
      }
      window.clearTimeout(draftTimer);
      const measurement = JSON.parse(response.headers.get('X-Image-Studio'));
      const blob = await response.blob();
      if (pending.signal.aborted) return;
      clearOutput();
      const url = URL.createObjectURL(blob);
      resultUrls.push(url);
      download.href = url;
      download.download = filename(response);
      download.textContent = Array.isArray(measurement) ? 'Download ZIP' : 'Download';
      download.hidden = false;
      downloadInfo.textContent = info({format: Array.isArray(measurement) ? 'ZIP' : measurement.format,
        bytes: blob.size}, download.download);
      downloadInfo.hidden = resultPrivacy.hidden = false;
      if (Array.isArray(measurement)) {
        await batchEntries(blob, measurement, pending.signal);
        if (pending.signal.aborted) return;
        status.textContent = measurement.filter(entry => !entry.error).length + ' of ' + measurement.length + ' images processed.';
      } else {
        find('[data-original-info]').textContent = info(measurement.original, files[0].name);
        const reduction = (100 * (1 - measurement.bytes / measurement.original.bytes)).toFixed(1);
        find('[data-output-info]').textContent = info(measurement) +
          ' · ' + Math.abs(reduction) + (reduction < 0 ? '% larger' : '% smaller');
        if (measurement.format !== 'TIFF') result.src = url;
        else find('[data-output-info]').textContent += ' · Preview this TIFF in an external viewer.';
        if (active() === 'metadata') displayMetadata(measurement.original);
        show(measurement.format === 'TIFF' ? 'original' : 'both');
        status.textContent = (measurement.target_met === false ?
          'The size limit could not be met at these settings. The smallest generated file is available.' :
          measurement.target_met ? 'Output meets the size limit.' : 'Download ready.') +
          (measurement.format === 'TIFF' ? ' TIFF preview is unavailable in this editor.' : '');
      }
      lastSettings = settings;
    } catch (error) {
      if (error.name !== 'AbortError') status.textContent = error.message;
    } finally {
      if (request === pending) request = null;
      submit.disabled = false;
    }
  }

  form.addEventListener('submit', event => { event.preventDefault(); render(); });
  find('[data-inspect]')?.addEventListener('click', () => render(true));
  form.addEventListener('reset', () => window.setTimeout(() => {
    updateLogo();
    selection([]);
  }, 0));
  window.addEventListener('pagehide', () => {
    if (field('logo')) field('logo').value = '';
    updateLogo();
    input.value = '';
    selection([]);
  });
  commonControls();
})();
