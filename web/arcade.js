const $ = (id) => document.getElementById(id);
const frames = ['  /\\_/\\  \n ( o.o ) \n  > ^ <', '  /\\_/\\  \n ( -.- ) \n  > ^ <',
                '   _|*   \n  [O_O]  \n  \\|_|/'];
let busy = false, connected = false, tick = 0, rows = [], attachment = {};
$('motion').checked = !matchMedia('(prefers-reduced-motion: reduce)').matches;
function animate() {
  const index = $('motion').checked ? tick++ : 0;
  $('welcome-pet').textContent = frames[index % 11 === 9 ? 1 : 0];
  $('pet').textContent = frames[busy && index % 2 ? 2 : index % 11 === 9 ? 1 : 0];
}
animate();
setInterval(animate, 230);

async function api(payload) {
  const res = await fetch('/api/arcade', payload === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  });
  const result = await res.json();
  if (!res.ok) throw Object.assign(new Error(result.error ?? 'Request failed.'), { status: res.status });
  return result;
}
function showConsole(visible) {
  $('welcome').hidden = visible;
  $('console').hidden = !visible;
  $('logout').hidden = !visible;
}
function bubble(label, text, filename) {
  const box = document.createElement('div'); box.className = 'turn';
  const who = document.createElement('b'); who.textContent = label;
  const pre = document.createElement('pre'); pre.textContent = text;
  box.append(who, pre);
  if (filename) {
    const download = document.createElement('a'); download.textContent = 'Download ' + filename;
    download.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
    download.download = filename; box.append(download);
  }
  $('messages').append(box);
}
function chart(id, values, count, label) {
  const canvas = $(id), width = canvas.clientWidth, height = 110;
  if (!width) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio; canvas.height = height * ratio;
  const ctx = canvas.getContext('2d');
  ctx.scale(ratio, ratio); ctx.font = '10px Consolas';
  canvas.setAttribute('aria-label', label);
  if (!values.length) {
    ctx.fillStyle = '#a9bcc1'; ctx.fillText('Waiting for activity', 12, 45); return;
  }
  const maximum = Math.max(1, ...values.map((entry) => entry.reduce((a,b) => a+b, 0)));
  const x = 37, span = width - x - 8, base = 94, scale = 76 / maximum;
  for (const step of [0,.5,1]) {
    const y = base - step * 76;
    ctx.strokeStyle = '#435765'; ctx.beginPath(); ctx.moveTo(x,y); ctx.lineTo(width-7,y); ctx.stroke();
    ctx.fillStyle = '#a9bcc1'; ctx.fillText(String(Math.round(maximum * step)), 2, y+3);
  }
  values.forEach((entry, i) => {
    let y = base;
    entry.forEach((number, j) => {
      const h = number * scale;
      ctx.fillStyle = count === 1 ? '#9bf1bc' : j ? '#9bf1bc' : '#8bbaff';
      ctx.fillRect(x+i*span/values.length+2, y-h, Math.max(2,span/values.length-4), h);
      y-=h;
    });
  });
}
function paint() {
  for (const link of $('messages').querySelectorAll('a[download]')) URL.revokeObjectURL(link.href);
  $('messages').replaceChildren();
  const selected = rows.filter((row) => row.mode === $('mode').value && row.reply).reverse();
  if (!selected.length) bubble('ARCADE', 'Start with a message. You can attach a file before sending.');
  for (const row of selected) { bubble('YOU', row.prompt); bubble('ASSISTANT', row.reply, row.filename); }
  $('messages').scrollTop = $('messages').scrollHeight;
  const ok = rows.filter((row) => row.outcome === 'success').length;
  const stats = [['Requests',rows.length],['Success',rows.length ? Math.round(ok*100/rows.length)+'%' : '—'],
    ['Tokens',rows.reduce((total,row) => total+row.input_tokens+row.output_tokens,0).toLocaleString()]];
  $('metrics').replaceChildren(...stats.map(([label,value]) => {
    const item = document.createElement('div'); item.className = 'stat';
    const name = document.createElement('span'); name.textContent=label;
    const number = document.createElement('b'); number.textContent=value; item.append(name,number); return item;
  }));
  const shown = rows.slice(0,18).reverse();
  chart('latency',shown.map(row => [row.latency_ms/1000]),1,'Latency in seconds for the latest ' + shown.length + ' requests');
  chart('tokens',shown.map(row => [row.input_tokens,row.output_tokens]),2,'Input and output tokens for the latest ' + shown.length + ' requests');
}
async function reload() {
  try {
    const result = await api();
    rows = result.rows;
    connected = result.connected;
    $('provider-status').textContent = connected ? 'OpenRouter free models connected' : 'Connect an OpenRouter account. No credit purchase is needed.';
    $('provider').querySelector('a').textContent = connected ? 'Reconnect OpenRouter' : 'Connect OpenRouter';
    $('send').disabled = !connected || busy;
    showConsole(true);
    paint();
  }
  catch (error) {
    if (error.status === 401) showConsole(false);
    else ($( 'console').hidden ? $('login-status') : $('state')).textContent = error.message;
  }
}
$('login').addEventListener('submit', async (event) => {
  event.preventDefault(); $('login-status').textContent='Signing in…';
  try { await api({action:'login',code:$('access').value}); $('access').value=''; $('login-status').textContent=''; await reload(); }
  catch (error) { $('login-status').textContent=error.message; }
});
$('logout').onclick = async () => {
  try { await api({action:'logout'}); rows=[]; connected=false; resetAttachment(); $('message').value=''; paint(); showConsole(false); }
  catch (error) { $('state').textContent=error.message; }
};
$('mode').onchange = () => {
  $('filename-label').hidden = !['note','file'].includes($('mode').value);
  $('filename').value='';
  paint();
};
function resetAttachment() {
  attachment={}; $('attachment').value=''; $('attachment-label').textContent='Text, CSV or image'; $('clear').hidden=true;
}
$('clear').onclick = resetAttachment;
$('attachment').onchange = async () => {
  const file = $('attachment').files[0]; if (!file) return;
  attachment={};
  $('send').disabled=true;
  try {
    if (['image/png','image/jpeg','image/webp'].includes(file.type)) {
      if (file.size > 1000000) throw new Error('Choose an image under 1 MB.');
      attachment.image = await new Promise((resolve,reject) => {
        const reader=new FileReader(); reader.onload=()=>resolve(reader.result); reader.onerror=reject; reader.readAsDataURL(file);
      });
    } else {
      if (!/\.(txt|md|csv|tsv|json|xml|yaml|yml|log|py|ts|js|css|html|sql|rs|go|java)$/i.test(file.name)) {
        throw new Error('Choose a text, code, spreadsheet CSV, or supported image file.');
      }
      const excerpt = await file.slice(0,4000).text();
      attachment.attachmentText = (file.name+':\n'+excerpt).slice(0,4000);
    }
    $('attachment-label').textContent=file.name; $('clear').hidden=false;
  } catch (error) { resetAttachment(); $('state').textContent=error.message || 'Could not read that file.'; }
  finally { $('send').disabled=busy || !connected; }
};
$('composer').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (busy || $('send').disabled) return;
  busy=true; $('state').textContent='The model is working…';
  const controls = ['send','mode','attachment','clear','logout','refresh'];
  controls.forEach(id => { $(id).disabled=true; });
  const prompt = $('message').value;
  try {
    await api({ mode:$('mode').value, prompt, filename:$('filename').value, ...attachment });
    if ($('message').value === prompt) $('message').value='';
    $('state').textContent='Saved to history'; await reload();
  } catch(error) { $('state').textContent=error.message; }
  finally { busy=false; controls.forEach(id => { $(id).disabled=false; }); $('send').disabled=!connected; }
});
$('refresh').onclick = reload;
window.addEventListener('resize', () => { if (!$('console').hidden) paint(); });
const status = new URLSearchParams(location.search).get('provider');
if (status === 'connected' || status === 'error') {
  $('state').textContent = status === 'connected' ? 'Free inference connected' : 'OpenRouter connection was incomplete';
  history.replaceState(null, '', location.pathname);
}
reload();
