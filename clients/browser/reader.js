'use strict';
const $ = id => document.getElementById(id);
const ext = location.protocol === 'chrome-extension:';
const playIcon = 'M6 4v16l13-8z';
const pauseIcon = 'M6 4h3v16H6zM15 4h3v16h-3z';
let base = ext ? (localStorage.host || 'http://tts.local:8000') : location.origin;
let token = localStorage.getItem('key') || sessionStorage.getItem('key') || '';
let job = null, waitingSelection = false;

function notice(text, error = false) {
  $('message').textContent = text;
  $('message').classList.toggle('error', error);
}
function expand(open) {
  $('settings').hidden = !open;
  $('setup').setAttribute('aria-expanded', String(open));
}
function connected(ok) {
  $('dot').classList.toggle('on', ok);
  $('state').textContent = ok ? 'Connected' : 'Connect';
}
function verb(label) {
  $('verb').textContent = label;
  $('glyph').setAttribute('d', label === 'Pause' ? pauseIcon : playIcon);
}
function count() {
  $('count').textContent = $('text').value.length.toLocaleString() + ' characters';
}
function finish(message, error = false, done = false) {
  if (job) {
    job.controller.abort();
    job.player.pause();
    job.player.removeAttribute('src');
    if (job.url) URL.revokeObjectURL(job.url);
    job = null;
  }
  $('text').readOnly = false;
  $('stop').disabled = true;
  $('play').disabled = $('speed').disabled = false;
  $('voice').disabled = $('voice').options.length < 2;
  $('progress').value = done ? 1 : 0;
  verb('Read');
  notice(message, error);
}
function split(raw) {
  let text = raw.trim(), parts = [];
  while (text) {
    const max = parts.length ? 300 : 125;
    let n = Math.min(max, text.length);
    if (n < text.length) {
      const windowText = text.slice(0,n+1);
      const ends = Array.from(windowText.matchAll(/[.!?;]\s|\n/g));
      const end = ends.length ? ends[ends.length-1].index + 1 : 0;
      const space = windowText.lastIndexOf(' ');
      n = end >= 28 ? end : space > max / 3 ? space : n;
      if (/[\uD800-\uDBFF]/.test(text[n-1])) n--;
    }
    parts.push(text.slice(0,n).trim());
    text = text.slice(n).trimStart();
  }
  return parts;
}
async function request(path, key, host, options) {
  let r;
  try {
    r = await fetch(host + path, {redirect:'error',cache:'no-store',credentials:'omit',
      headers:{'Authorization':'Bearer ' + key,'Content-Type':'application/json'}, ...options});
  } catch (e) {
    throw new Error('Cannot reach the Pi. Check its address, permissions and network.');
  }
  if (!r.ok) {
    if (r.status === 401) { connected(false); expand(true); }
    const info = await r.json().catch(() => ({}));
    throw new Error(info.error || 'Server error ' + r.status);
  }
  return r;
}
async function voices(host) {
  try {
    const info = await (await request('/voices',token,host,{signal:AbortSignal.timeout(8000)})).json();
    $('voice').replaceChildren(...info.voices.map(v => new Option(info.labels?.[v] || v, v)));
    $('voice').value = info.current || info.voices[0];
    $('voice').dataset.current = $('voice').value;
    $('voice').disabled = !!job || info.voices.length < 2;
  } catch (e) { $('voice').disabled = true; }
}
async function changeVoice() {
  const picker = $('voice'), name = picker.value;
  if (!token) {
    picker.value = picker.dataset.current; expand(true); $('key').focus();
    return notice('Enter the access key first.',true);
  }
  picker.disabled = $('play').disabled = true;
  notice('Loading voice…');
  try {
    await request('/voice',token,base,{method:'POST',signal:AbortSignal.timeout(90000),
      body:JSON.stringify({voice:name})});
    picker.dataset.current = name; notice('Ready to read');
  } catch (e) {
    picker.value = picker.dataset.current; notice(e.message,true);
  }
  picker.disabled = $('play').disabled = false;
}
async function load(j, index) {
  try {
    const signal = AbortSignal.any([j.controller.signal, AbortSignal.timeout(180000)]);
    const r = await request('/v1/audio/speech',token,base,{method:'POST',signal,
      body:JSON.stringify({input:j.parts[index],speed:j.speed,response_format:'wav'})});
    return await r.blob();
  } catch (e) { return e; } // A prefetched error is shown only when its section is reached.
}
async function resume(j) {
  try {
    await j.player.play();
    if (job !== j) return;
    verb('Pause'); $('play').disabled = false;
    notice('Reading part ' + (j.index+1) + ' of ' + j.parts.length);
  } catch (e) {
    if (job !== j) return;
    if (e.name !== 'NotAllowedError') return finish('Could not play this audio.',true);
    verb('Play'); $('play').disabled = false; notice('Audio ready. Press Play to listen.');
  }
}
async function advance(j) {
  if (job !== j) return;
  if (j.url) URL.revokeObjectURL(j.url);
  if (++j.index === j.parts.length) return finish('Finished reading',false,true);
  $('play').disabled = true; verb('Wait');
  notice('Preparing part ' + (j.index+1) + ' of ' + j.parts.length + '…');
  const blob = await (j.next || load(j,j.index));
  if (job !== j) return;
  if (blob instanceof Error) return finish(blob.message,true);
  connected(true);
  j.url = URL.createObjectURL(blob);
  j.player.src = j.url;
  j.next = j.index+1 < j.parts.length ? load(j,j.index+1) : null;
  await resume(j);
}
function read() {
  if (job) {
    if ($('play').disabled) return;
    if (job.player.paused) return resume(job);
    job.player.pause(); verb('Resume'); notice('Paused'); return;
  }
  if (!token) { expand(true); $('key').focus(); return notice('Enter the access key first.',true); }
  if ($('text').value.length > 100000) return notice('Select up to 100,000 characters.',true);
  const parts = split($('text').value);
  if (!parts.length) { $('text').focus(); return notice('Add some text first.'); }
  const j = job = {parts,index:-1,controller:new AbortController(),player:new Audio(),speed:Number($('speed').value)};
  $('text').readOnly = $('speed').disabled = $('voice').disabled = true;
  $('stop').disabled = false; $('progress').value = 0;
  j.player.onended = () => advance(j);
  j.player.onerror = () => { if (job === j) finish('Invalid audio received.',true); };
  j.player.ontimeupdate = () => {
    if (job === j && j.player.duration) $('progress').value = (j.index + j.player.currentTime / j.player.duration) / parts.length;
  };
  advance(j);
}
async function connect(manual) {
  if (manual) {
    finish('Connecting…');
    localStorage.removeItem('key'); sessionStorage.removeItem('key');
  }
  $('problem').textContent = '';
  const key = $('key').value.trim();
  const address = ext ? $('host').value.trim() : location.origin;
  try {
    const url = new URL(address);
    if (!/^https?:$/.test(url.protocol) || url.username || url.password || url.pathname !== '/' || url.search || url.hash)
      throw new Error('Use a server address without a path or sign-in.');
    if (ext && manual && !await chrome.permissions.request({origins:[url.protocol+'//'+url.hostname+'/*']}))
      throw new Error('Allow access to your Pi to connect.');
    if (!ext && manual && key.startsWith('pair-')) {
      token = ''; connected(false);
      const response = await request('/pair',key,url.origin,{method:'POST',signal:AbortSignal.timeout(10000)});
      const deviceKey = (await response.json()).setup_key;
      if (!deviceKey) throw new Error('Unexpected setup response.');
      $('claim').hidden = false;
      $('generated').value = deviceKey;
      $('generated').select();
      $('claim').scrollIntoView({block:'center'});
      notice('Save the key before connecting.');
      return;
    }
    const r = await request('/session',key,url.origin,{signal:AbortSignal.timeout(8000)});
    if (!(await r.json()).voice) throw new Error('Unexpected response.');
    $('claim').hidden = true; $('generated').value = '';
    $('keyTitle').textContent = 'Access key';
    $('keyHint').textContent = 'Use the saved device key on additional computers.';
    token = key; base = url.origin;
    if (ext) localStorage.host = base;
    localStorage.removeItem('key'); sessionStorage.removeItem('key');
    if ($('remember').checked) localStorage.setItem('key', key);
    else sessionStorage.setItem('key', key);
    connected(true); expand(false); voices(base);
    if (!job) notice('Ready to read');
    if (waitingSelection && !job) { waitingSelection = false; read(); }
  } catch (e) {
    token = ''; connected(false); expand(true); $('problem').textContent = e.message;
    notice('Check your connection settings.',true);
  }
}
$('confirm').onclick = () => {
  $('key').value = $('generated').value;
  connect(true);
};
if (!ext) {
  fetch('/health',{cache:'no-store'}).then(r => r.json()).then(info => {
    $('clients').hidden = !info.clients;
    if (info.pairing && !token) {
      $('keyTitle').textContent = 'Setup code or device key';
      $('keyHint').textContent = 'Get the setup code from the Talkbox screen, the HDMI login screen or TALKBOX.TXT on the boot partition. Only use a trusted LAN.';
    }
  }).catch(() => {});
}
if (!ext && !token) voices(base);
$('voice').onchange = changeVoice;
$('setup').onclick = () => expand($('settings').hidden);
$('settings').onsubmit = e => { e.preventDefault(); connect(true); };
$('play').onclick = () => { waitingSelection = false; read(); };
$('stop').onclick = () => finish('Stopped');
$('clear').onclick = () => {
  waitingSelection = false; finish('Ready for text'); $('text').value = ''; count(); $('text').focus();
};
$('text').oninput = () => { waitingSelection = false; count(); $('progress').value = 0; };
document.onkeydown = e => {
  if (e.key === 'Escape' && job) finish('Stopped');
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); read(); }
};
$('hostLabel').hidden = !ext;
$('host').value = base;
$('host').oninput = () => {
  $('key').value = '';
  if (job) finish('Stopped');
  token = ''; connected(false);
};
$('key').value = token; $('remember').checked = !!localStorage.getItem('key');
expand(!token);
if (token) connect(false);
if (ext) {
  async function selection() {
    const {passage} = await chrome.storage.session.get('passage');
    if (!passage) return;
    await chrome.storage.session.remove('passage');
    finish('Selection received');
    if (passage.length > 100000) return notice('Select up to 100,000 characters.', true);
    $('text').value = passage; count();
    if (token) read(); else { waitingSelection = true; expand(true); }
  }
  chrome.storage.onChanged.addListener((changes,area) => {
    if (area === 'session' && changes.passage?.newValue) selection();
  });
  selection();
}
