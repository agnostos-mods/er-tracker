'use strict';
/** Shows the sign-in link as a QR code. Addresses come from ./er-tracker show-link. */
(async () => {
  const $ = (id) => document.getElementById(id);
  const hosts = location.hash.slice(1).split(',').filter((h) => /^\d+(\.\d+){3}$/.test(h));
  const { key } = await fetch('api/key').then((r) => r.json()).catch(() => ({}));
  if (!key || !hosts.length) {
    $('note').textContent = !key ? 'This page only works on the PC that runs the tracker.'
      : 'No network address found. Open this page from the tray menu.';
    return;
  }
  const show = (host) => {
    const link = `http://${host}:${location.port}/?key=${key}`;
    $('qr').innerHTML = qrSvg(link);
    $('link').value = link;
    document.querySelectorAll('#hosts button').forEach((b) => b.classList.toggle('active', b.textContent === host));
  };
  if (hosts.length > 1) {
    $('other').hidden = false;
    for (const h of hosts) {
      const b = document.createElement('button');
      b.textContent = h;
      b.onclick = () => show(h);
      $('hosts').append(b);
    }
  }
  $('link').onclick = (e) => e.target.select();
  show(hosts[0]);
})();
