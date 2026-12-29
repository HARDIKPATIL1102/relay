"""Relay live dashboard page.

Relay serves this HTML itself at /dashboard. The page polls
/api/stats once per second and redraws, so you can watch cache
hits, origin health and rate limiting happen live.
"""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Relay Dashboard</title>
<style>
  * { box-sizing: border-box; margin: 0; font-family: 'Segoe UI', system-ui, sans-serif; }
  body { background: #0b1020; color: #e6e9f5; padding: 24px; }
  h1 { font-size: 28px; }
  h1 span { color: #6ee7b7; }
  .sub { color: #8b93b8; margin: 4px 0 20px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; margin-bottom: 14px; }
  .card { background: #141a33; border: 1px solid #232b4d; border-radius: 14px; padding: 16px; }
  .card .label { color: #8b93b8; font-size: 12px; text-transform: uppercase; letter-spacing: 1px; }
  .card .value { font-size: 32px; font-weight: 700; margin-top: 6px; }
  .green { color: #6ee7b7; } .amber { color: #fbbf24; } .red { color: #f87171; } .blue { color: #93c5fd; }
  .bar { height: 10px; background: #232b4d; border-radius: 6px; margin-top: 10px; overflow: hidden; }
  .bar > div { height: 100%; background: #6ee7b7; transition: width .4s; }
  .origins { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin-bottom: 14px; }
  .dot { display: inline-block; width: 12px; height: 12px; border-radius: 50%; margin-right: 8px; }
  .up { background: #34d399; box-shadow: 0 0 10px #34d399; }
  .down { background: #f87171; box-shadow: 0 0 10px #f87171; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #232b4d; }
  th { color: #8b93b8; font-size: 12px; text-transform: uppercase; letter-spacing: 1px; }
  .pill { padding: 2px 10px; border-radius: 20px; font-size: 12px; font-weight: 700; }
  .hit { background: #064e3b; color: #6ee7b7; }
  .miss { background: #451a03; color: #fbbf24; }
  .blocked { background: #450a0a; color: #f87171; }
  .chip { display: inline-block; background: #232b4d; border-radius: 8px; padding: 4px 10px; margin: 3px; font-size: 13px; }
  button { background: #1d4ed8; color: white; border: 0; border-radius: 10px; padding: 10px 18px; font-size: 15px; cursor: pointer; margin-right: 10px; }
  button:hover { background: #2563eb; }
  button.danger { background: #b91c1c; }
  button.danger:hover { background: #dc2626; }
  .row { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  @media (max-width: 800px) { .row { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<h1>Relay <span>Dashboard</span></h1>
<p class="sub">Mini CDN + reverse proxy, built from scratch in Python &middot; uptime <span id="uptime">0</span>s &middot; live, updates every second</p>

<div style="margin-bottom:18px">
  <button onclick="sendOne()">Send test request</button>
  <button class="danger" onclick="sendBurst()">Burst 30 requests (rate limit demo)</button>
</div>

<div class="grid">
  <div class="card"><div class="label">Total requests</div><div class="value" id="total">0</div></div>
  <div class="card"><div class="label">Cache hit ratio</div><div class="value green" id="ratio">0%</div></div>
  <div class="card"><div class="label">Hits / Misses</div><div class="value"><span class="green" id="hits">0</span> / <span class="amber" id="misses">0</span></div></div>
  <div class="card"><div class="label">Rate limited (429)</div><div class="value red" id="limited">0</div></div>
  <div class="card"><div class="label">Cache usage</div><div class="value blue" id="cacheuse">0/128</div><div class="bar"><div id="cachebar" style="width:0%"></div></div></div>
</div>

<div class="origins" id="origins"></div>

<div class="row">
  <div class="card">
    <div class="label" style="margin-bottom:10px">Recent requests</div>
    <table><thead><tr><th>Time</th><th>Path</th><th>Result</th><th>Origin</th><th>Latency</th></tr></thead>
    <tbody id="recent"></tbody></table>
  </div>
  <div class="card">
    <div class="label" style="margin-bottom:10px">Cache contents (most recent first)</div>
    <div id="keys"><span class="chip">empty</span></div>
    <div class="label" style="margin:18px 0 10px">Evictions / Expirations</div>
    <div class="value" style="font-size:22px"><span id="evictions">0</span> / <span id="expirations">0</span></div>
  </div>
</div>

<script>
async function refresh() {
  try {
    const data = await (await fetch('/api/stats')).json();
    document.getElementById('uptime').textContent = data.uptime_seconds;
    document.getElementById('total').textContent = data.counters.total;
    document.getElementById('ratio').textContent = Math.round(data.cache.hit_ratio * 100) + '%';
    document.getElementById('hits').textContent = data.cache.hits;
    document.getElementById('misses').textContent = data.cache.misses;
    document.getElementById('limited').textContent = data.counters.rate_limited;
    document.getElementById('cacheuse').textContent = data.cache.size + '/' + data.cache.capacity;
    document.getElementById('cachebar').style.width = (data.cache.size / data.cache.capacity * 100) + '%';
    document.getElementById('evictions').textContent = data.cache.evictions;
    document.getElementById('expirations').textContent = data.cache.expirations;

    document.getElementById('origins').innerHTML = data.origins.map(o =>
      '<div class="card"><div class="label">Origin server</div>' +
      '<div class="value" style="font-size:22px"><span class="dot ' + (o.healthy ? 'up' : 'down') + '"></span>:' + o.port + ' ' + (o.healthy ? 'UP' : 'DOWN') + '</div>' +
      '<div style="color:#8b93b8;margin-top:6px">' + o.requests + ' requests served</div></div>'
    ).join('');

    document.getElementById('recent').innerHTML = data.recent.map(r => {
      const cls = r.result === 'HIT' ? 'hit' : (r.result === 'MISS' ? 'miss' : 'blocked');
      return '<tr><td>' + r.time + '</td><td>' + r.path + '</td><td><span class="pill ' + cls + '">' + r.result + '</span></td><td>' + (r.origin || '-') + '</td><td>' + r.latency_ms + ' ms</td></tr>';
    }).join('');

    document.getElementById('keys').innerHTML = data.cache_keys.length
      ? data.cache_keys.map(k => '<span class="chip">' + k + '</span>').join('')
      : '<span class="chip">empty</span>';
  } catch (e) { /* Relay restarting, keep polling */ }
}
async function sendOne() {
  await fetch('/demo-page').catch(() => {});
  refresh();
}
async function sendBurst() {
  const jobs = [];
  for (let i = 0; i < 30; i++) jobs.push(fetch('/burst' + i).catch(() => {}));
  await Promise.all(jobs);
  refresh();
}
refresh();
setInterval(refresh, 1000);
</script>
</body>
</html>
"""