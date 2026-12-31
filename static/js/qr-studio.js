const kinds = [...document.querySelectorAll('input[name=kind]')];
const contentLabel = document.querySelector('label[for=id_url]');
const relevant = {wifi: ['secondary', 'security'], contact: ['secondary', 'email']};
function updateFields() {
  const type = kinds.find(field => field.checked)?.value;
  contentLabel.textContent = ({wifi:'Network name', contact:'Full name', email:'Email address', phone:'International number', url:'Web address'})[type] || 'Content';
  for (const field of ['secondary','security','email']) {
    const wrapper = document.querySelector('[data-qr-field=' + field + ']');
    const show = (relevant[type] || []).includes(field);
    wrapper.hidden = !show;
    wrapper.querySelector('input,select').disabled = !show;
  }
}
kinds.forEach(kind => kind.addEventListener('change', updateFields));
updateFields();
const copyQR = document.querySelector('#copy-qr');
if (copyQR && window.ClipboardItem && navigator.clipboard?.write) {
  copyQR.hidden = false;
  copyQR.addEventListener('click', async () => {
    const status = document.querySelector('#qr-copy-status');
    try {
      const png = await (await fetch(document.querySelector('#qr-result').src)).blob();
      await navigator.clipboard.write([new ClipboardItem({'image/png': png})]);
      status.textContent = 'QR image copied.';
    } catch (_) { status.textContent = 'Copy unavailable. Download the PNG instead.'; }
  });
}
async function configureScanner() {
  const status = document.querySelector('#qr-compat');
  if (!window.BarcodeDetector || !(await BarcodeDetector.getSupportedFormats()).includes('qr_code')) {
    status.textContent = 'QR scanning is not available in this browser.';
    return;
  }
  document.querySelector('#qr-scanner').hidden = false;
  const detector = new BarcodeDetector({formats: ['qr_code']});
  const video = document.querySelector('#qr-video');
  const camera = document.querySelector('#qr-camera');
  const result = document.querySelector('#qr-scan-result');
  let stream, timer;
  const report = message => { result.hidden = false; result.textContent = message; };
  function stop() {
    clearTimeout(timer);
    stream?.getTracks().forEach(track => track.stop());
    stream = undefined;
    video.srcObject = null;
    video.hidden = true;
    camera.textContent = 'Start camera';
  }
  document.querySelector('#qr-image').addEventListener('change', async event => {
    const file = event.target.files[0];
    if (!file) return;
    stop();
    if (file.size > 8 * 1024 * 1024) return report('Choose an image under 8 MB.');
    try {
      const bitmap = await createImageBitmap(file);
      try {
        const [code] = await detector.detect(bitmap);
        report(code?.rawValue || 'No QR code found.');
      } finally { bitmap.close(); }
    } catch (_) { report('Could not read this image.'); }
  });
  camera.hidden = !navigator.mediaDevices?.getUserMedia;
  camera.addEventListener('click', async () => {
    if (stream) return stop();
    camera.disabled = true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({video: {facingMode: {ideal: 'environment'}}, audio: false});
      video.srcObject = stream;
      video.hidden = false;
      camera.textContent = 'Stop camera';
      await video.play();
      async function tick() {
        if (!stream) return;
        try {
          const [code] = await detector.detect(video);
          if (code) { report(code.rawValue); stop(); return; }
        } catch (_) { report('Camera scanning failed.'); stop(); return; }
        if (stream) timer = setTimeout(tick, 350);
      }
      tick();
    } catch (_) { report('Camera unavailable. Check browser permissions.'); stop(); }
    finally { camera.disabled = false; }
  });
  window.addEventListener('pagehide', stop);
  document.addEventListener('qr-stop-camera', stop);
}
configureScanner().catch(() => {
  document.querySelector('#qr-compat').textContent = 'QR scanning is unavailable.';
});

const qrTabs = [...document.querySelectorAll('.studio-tabs a')];
function updateQRTab() {
  const active = location.hash === '#qr-scan' ? '#qr-scan' : '#qr-generate';
  for (const tab of qrTabs) {
    const panel = document.querySelector(tab.hash);
    panel.hidden = tab.hash !== active;
    if (tab.hash === active) tab.setAttribute('aria-current', 'page');
    else tab.removeAttribute('aria-current');
  }
  if (active !== '#qr-scan') document.dispatchEvent(new Event('qr-stop-camera'));
}
qrTabs.forEach(tab => tab.addEventListener('click', event => {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  history.replaceState(null, '', tab.hash);
  updateQRTab();
}));
window.addEventListener('hashchange', updateQRTab);
updateQRTab();
