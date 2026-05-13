const app = {
  state: null,
  dimensionId: null,
  metric: 'score',
  view: { tile: 8, offsetX: 0, offsetY: 0, fitted: null },
  dragging: false,
  lastMouse: null,
  hoverChunk: null,
  selectedChunk: null,
  chunkIndex: new Map(),
};

const el = (id) => document.getElementById(id);
const canvas = el('heatmap');
const ctx = canvas.getContext('2d');
const tooltip = el('tooltip');

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;'
  }[ch]));
}

function fmt(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(value)) return '--';
  return Number(value).toLocaleString('ru-RU', { maximumFractionDigits: digits });
}

function ageText(iso) {
  if (!iso) return 'нет данных';
  const age = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (age < 60) return `${Math.round(age)} сек назад`;
  if (age < 3600) return `${Math.round(age / 60)} мин назад`;
  return `${Math.round(age / 3600)} ч назад`;
}

async function loadState() {
  const response = await fetch('/api/state', { cache: 'no-store' });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  app.state = await response.json();
  const dimensions = app.state.dimensions || [];
  if (!app.dimensionId && dimensions.length) app.dimensionId = dimensions[0].id;
  if (!dimensions.some((dim) => dim.id === app.dimensionId) && dimensions.length) app.dimensionId = dimensions[0].id;
  populateControls();
  updateDashboard();
  fitIfNeeded();
  draw();
}

function currentDimension() {
  return (app.state?.dimensions || []).find((dim) => dim.id === app.dimensionId) || null;
}

function populateControls() {
  const select = el('dimensionSelect');
  const previous = select.value;
  select.innerHTML = '';
  for (const dim of app.state.dimensions || []) {
    const option = document.createElement('option');
    option.value = dim.id;
    option.textContent = `${dim.name} (${fmt(dim.totals?.chunks)} chunks)`;
    select.appendChild(option);
  }
  select.value = app.dimensionId || previous;
  el('metricSelect').value = app.metric;
}

function updateDashboard() {
  const totals = app.state?.world?.totals || {};
  const live = app.state?.live || {};
  const tps = live.tps || {};
  const players = live.players || {};
  const disk = app.state?.system?.disk || {};
  const scan = app.state?.scan || {};
  const rconPill = el('liveStatus');
  const scanPill = el('scanStatus');

  rconPill.className = `status-pill ${live.online ? 'good' : 'bad'}`;
  rconPill.textContent = live.online ? 'RCON: online' : `RCON: ${live.error || 'offline'}`;
  const scanAge = ageText(scan.finished_at || app.state.generated_at);
  const stale = scan.finished_at && (Date.now() - new Date(scan.finished_at).getTime()) / 1000 > (scan.interval_seconds || 300) * 2;
  scanPill.className = `status-pill ${stale ? 'warn' : 'good'}`;
  scanPill.textContent = `Scan: ${scanAge}, ${fmt(scan.duration_seconds, 1)}s`;

  el('tpsValue').textContent = tps.available ? fmt(tps.min, 2) : '--';
  el('tpsMeta').textContent = tps.available ? `${tps.command || 'TPS'}, min/avg ${fmt(tps.min, 2)}/${fmt(tps.avg, 2)}` : (live.error || 'нет RCON');
  el('onlineValue').textContent = players.max ? `${players.online}/${players.max}` : fmt(players.online || 0);
  el('onlineMeta').textContent = (players.names || []).join(', ') || 'никого онлайн';
  el('scoreValue').textContent = fmt(totals.score, 0);
  el('entityValue').textContent = fmt(totals.entities);
  el('entityMeta').textContent = `items ${fmt(totals.items)} / falling ${fmt(totals.falling_blocks)}`;
  el('blockEntityValue').textContent = fmt(totals.block_entities);
  el('blockEntityMeta').textContent = `Create ${fmt(totals.create_block_entities)}`;
  el('diskValue').textContent = disk.free_gb !== undefined ? `${fmt(disk.free_gb, 1)} GB` : '--';
  el('diskMeta').textContent = disk.used_percent !== undefined ? `занято ${fmt(disk.used_percent, 1)}%` : 'диск';

  updateHotChunks();
  updatePlayers();
  updateTopTypes();
  updateWarnings();
  if (app.selectedChunk) showChunkDetails(app.selectedChunk);
}

function updateHotChunks() {
  const tbody = el('hotChunks');
  const chunks = app.state?.world?.hottest_chunks || [];
  tbody.innerHTML = chunks.slice(0, 30).map((chunk) => {
    const top = Object.entries(chunk.top_entities || chunk.top_block_entities || {})[0];
    const what = top ? `${escapeHtml(shortId(top[0]))} x${top[1]}` : 'нет данных';
    return `<tr class="hot-row" data-dim="${escapeHtml(chunk.dimension)}" data-x="${chunk.x}" data-z="${chunk.z}">
      <td>${fmt(chunk.score, 0)}</td><td>${escapeHtml(shortDim(chunk.dimension_name || chunk.dimension))}</td><td>${chunk.x}, ${chunk.z}</td><td>${what}</td>
    </tr>`;
  }).join('');
  tbody.querySelectorAll('tr').forEach((row) => row.addEventListener('click', () => {
    app.dimensionId = row.dataset.dim;
    app.view.fitted = null;
    populateControls();
    fitIfNeeded();
    centerChunk(Number(row.dataset.x), Number(row.dataset.z));
    const dim = currentDimension();
    app.selectedChunk = findChunk(dim, Number(row.dataset.x), Number(row.dataset.z));
    showChunkDetails(app.selectedChunk);
    draw();
  }));
}

function updatePlayers() {
  const liveNames = new Set(app.state?.live?.players?.names || []);
  const livePositions = new Map((app.state?.live?.players?.positions || []).map((p) => [p.name, p]));
  const players = app.state?.world?.players || [];
  el('players').innerHTML = players.map((player) => {
    const online = liveNames.has(player.name);
    const livePos = livePositions.get(player.name);
    const saved = player.saved || {};
    const pos = livePos?.x !== undefined ? { ...saved, ...livePos } : saved;
    const stats = player.stats || {};
    const coord = pos?.x !== undefined ? `${fmt(pos.x, 1)}, ${fmt(pos.y, 1)}, ${fmt(pos.z, 1)}` : 'координаты неизвестны';
    return `<div class="player">
      <strong>${escapeHtml(player.name)} <span class="online-dot ${online ? 'on' : ''}"></span></strong>
      <small>${escapeHtml(pos.dimension || saved.dimension || 'unknown')} | ${coord}</small>
      <small>play ${fmt(stats.play_hours, 1)}h | deaths ${fmt(stats.deaths)} | mobs ${fmt(stats.mob_kills)}</small>
    </div>`;
  }).join('') || '<div class="muted">Нет playerdata/stats.</div>';
}

function updateTopTypes() {
  const dim = currentDimension();
  renderChips('topEntities', dim?.top_entities || {});
  renderChips('topBlockEntities', dim?.top_block_entities || {});
}

function renderChips(id, data) {
  const entries = Object.entries(data).slice(0, 20);
  el(id).innerHTML = entries.map(([name, count]) => `<span class="chip">${escapeHtml(shortId(name))} <b>${fmt(count)}</b></span>`).join('') || '<span class="muted">Нет данных</span>';
}

function updateWarnings() {
  const warnings = [];
  const log = app.state?.world?.log || {};
  const scan = app.state?.scan || {};
  if (log.cant_keep_up_count_tail) warnings.push({ text: `Can't keep up в хвосте latest.log: ${log.cant_keep_up_count_tail}, max ${log.max_ms_behind_tail}ms`, bad: log.max_ms_behind_tail > 5000 });
  if (log.lootr_warning) warnings.push({ text: 'Lootr предупреждает о TPS issues без aggressive_mode', bad: false });
  if (log.memory_warning) warnings.push({ text: 'Пак предупреждает о завышенном heap', bad: false });
  if (scan.errors?.length) warnings.push({ text: `Ошибки сканирования: ${scan.errors.length}`, bad: true });
  el('warnings').innerHTML = warnings.map((w) => `<div class="warning ${w.bad ? 'bad' : ''}">${escapeHtml(w.text)}</div>`).join('') || '<div class="muted">Критичных предупреждений в текущем срезе нет.</div>';
}

function shortId(id) {
  return String(id || '').replace('minecraft:', 'mc:');
}

function shortDim(id) {
  return String(id || '').replace('minecraft:', 'mc:');
}

function resizeCanvas() {
  const rect = canvas.parentElement.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.floor(rect.width * dpr));
  canvas.height = Math.max(1, Math.floor(rect.height * dpr));
  canvas.style.width = `${rect.width}px`;
  canvas.style.height = `${rect.height}px`;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

function fitIfNeeded() {
  const dim = currentDimension();
  if (!dim || app.view.fitted === dim.id) return;
  resizeCanvas();
  const rect = canvas.getBoundingClientRect();
  const b = dim.bounds || {};
  if (b.min_x === null || b.min_x === undefined) {
    app.view = { tile: 8, offsetX: rect.width / 2, offsetY: rect.height / 2, fitted: dim.id };
    return;
  }
  const widthChunks = Math.max(1, b.max_x - b.min_x + 1);
  const heightChunks = Math.max(1, b.max_z - b.min_z + 1);
  const tile = Math.max(2, Math.min(28, Math.min((rect.width - 80) / widthChunks, (rect.height - 80) / heightChunks)));
  app.view = {
    tile,
    offsetX: 40 - b.min_x * tile,
    offsetY: 40 - b.min_z * tile,
    fitted: dim.id,
  };
  rebuildChunkIndex(dim);
}

function rebuildChunkIndex(dim) {
  app.chunkIndex = new Map();
  for (const chunk of dim?.chunks || []) app.chunkIndex.set(`${chunk.x},${chunk.z}`, chunk);
}

function valueForChunk(chunk) {
  return Number(chunk?.[app.metric] || 0);
}

function maxMetric(chunks) {
  const values = chunks.map(valueForChunk).filter((value) => value > 0).sort((a, b) => a - b);
  if (!values.length) return 1;
  const p95 = values[Math.floor(values.length * 0.95)] || values[values.length - 1];
  return Math.max(1, p95);
}

function colorFor(value, max) {
  if (value <= 0) return 'rgba(30, 41, 59, 0.38)';
  const t = Math.min(1, Math.log1p(value) / Math.log1p(max));
  if (t < 0.28) return `rgba(34, 197, 94, ${0.35 + t})`;
  if (t < 0.52) return `rgba(234, 179, 8, ${0.35 + t})`;
  if (t < 0.76) return `rgba(249, 115, 22, ${0.35 + t})`;
  return `rgba(225, 29, 72, ${0.55 + t * 0.45})`;
}

function draw() {
  resizeCanvas();
  const rect = canvas.getBoundingClientRect();
  ctx.clearRect(0, 0, rect.width, rect.height);
  const dim = currentDimension();
  if (!dim) {
    ctx.fillStyle = '#94a3b8';
    ctx.fillText('Нет данных измерений', 32, 32);
    return;
  }
  rebuildChunkIndex(dim);
  const chunks = dim.chunks || [];
  const max = maxMetric(chunks);
  drawRegionGrid(dim);
  for (const chunk of chunks) {
    const value = valueForChunk(chunk);
    const x = chunk.x * app.view.tile + app.view.offsetX;
    const z = chunk.z * app.view.tile + app.view.offsetY;
    const size = Math.max(1, app.view.tile - 0.5);
    if (x + size < 0 || z + size < 0 || x > rect.width || z > rect.height) continue;
    ctx.fillStyle = colorFor(value, max);
    ctx.fillRect(x, z, size, size);
  }
  drawSpawnMarker(dim);
  drawPlayers(dim);
  if (app.hoverChunk) outlineChunk(app.hoverChunk, '#f8fafc', 2);
  if (app.selectedChunk) outlineChunk(app.selectedChunk, '#38bdf8', 3);
}

function drawRegionGrid(dim) {
  const rect = canvas.getBoundingClientRect();
  const b = dim.bounds || {};
  if (b.min_x === null || b.min_x === undefined || app.view.tile < 3) return;
  ctx.save();
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.16)';
  ctx.lineWidth = 1;
  const minRegionX = Math.floor(b.min_x / 32) * 32;
  const maxRegionX = Math.ceil(b.max_x / 32) * 32;
  const minRegionZ = Math.floor(b.min_z / 32) * 32;
  const maxRegionZ = Math.ceil(b.max_z / 32) * 32;
  for (let x = minRegionX; x <= maxRegionX; x += 32) {
    const sx = x * app.view.tile + app.view.offsetX;
    ctx.beginPath(); ctx.moveTo(sx, 0); ctx.lineTo(sx, rect.height); ctx.stroke();
  }
  for (let z = minRegionZ; z <= maxRegionZ; z += 32) {
    const sz = z * app.view.tile + app.view.offsetY;
    ctx.beginPath(); ctx.moveTo(0, sz); ctx.lineTo(rect.width, sz); ctx.stroke();
  }
  ctx.restore();
}

function drawSpawnMarker(dim) {
  const spawn = app.state?.world?.level?.spawn;
  if (!spawn || dim.id !== 'minecraft:overworld' || spawn.x === null || spawn.z === null) return;
  const cx = Math.floor(spawn.x / 16);
  const cz = Math.floor(spawn.z / 16);
  const x = cx * app.view.tile + app.view.offsetX + app.view.tile / 2;
  const z = cz * app.view.tile + app.view.offsetY + app.view.tile / 2;
  ctx.save();
  ctx.strokeStyle = '#a78bfa';
  ctx.fillStyle = 'rgba(167, 139, 250, 0.18)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(x, z, Math.max(8, app.view.tile * 4), 0, Math.PI * 2);
  ctx.fill(); ctx.stroke();
  ctx.fillStyle = '#ddd6fe';
  ctx.fillText('spawn', x + 8, z - 8);
  ctx.restore();
}

function drawPlayers(dim) {
  const livePositions = new Map((app.state?.live?.players?.positions || []).map((p) => [p.name, p]));
  for (const player of app.state?.world?.players || []) {
    const live = livePositions.get(player.name);
    const pos = live?.x !== undefined ? { ...(player.saved || {}), ...live } : (player.saved || {});
    if (pos.dimension !== dim.id || pos.x === undefined || pos.z === undefined) continue;
    const cx = Math.floor(pos.x / 16);
    const cz = Math.floor(pos.z / 16);
    const x = cx * app.view.tile + app.view.offsetX + app.view.tile / 2;
    const z = cz * app.view.tile + app.view.offsetY + app.view.tile / 2;
    ctx.save();
    ctx.fillStyle = live ? '#22c55e' : '#38bdf8';
    ctx.strokeStyle = '#020617';
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(x, z, 5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#e5eefc';
    ctx.fillText(player.name, x + 7, z - 7);
    ctx.restore();
  }
}

function outlineChunk(chunk, color, width) {
  const x = chunk.x * app.view.tile + app.view.offsetX;
  const z = chunk.z * app.view.tile + app.view.offsetY;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.strokeRect(x - 1, z - 1, Math.max(2, app.view.tile + 1), Math.max(2, app.view.tile + 1));
  ctx.restore();
}

function screenToChunk(clientX, clientY) {
  const rect = canvas.getBoundingClientRect();
  const x = clientX - rect.left;
  const y = clientY - rect.top;
  return {
    cx: Math.floor((x - app.view.offsetX) / app.view.tile),
    cz: Math.floor((y - app.view.offsetY) / app.view.tile),
    x,
    y,
  };
}

function findChunk(dim, cx, cz) {
  if (!dim || app.view.fitted !== dim.id) rebuildChunkIndex(dim);
  return app.chunkIndex.get(`${cx},${cz}`) || null;
}

function showTooltip(chunk, x, y) {
  if (!chunk) {
    tooltip.classList.add('hidden');
    return;
  }
  tooltip.innerHTML = chunkHtml(chunk, true);
  tooltip.style.left = `${Math.min(x + 16, canvas.getBoundingClientRect().width - 360)}px`;
  tooltip.style.top = `${Math.max(8, y + 16)}px`;
  tooltip.classList.remove('hidden');
}

function showChunkDetails(chunk) {
  el('chunkDetails').innerHTML = chunk ? chunkHtml(chunk, false) : '<div class="muted">Наведи или кликни по чанку на карте.</div>';
}

function chunkHtml(chunk, compact) {
  const blockX = `${chunk.block_min_x}..${chunk.block_min_x + 15}`;
  const blockZ = `${chunk.block_min_z}..${chunk.block_min_z + 15}`;
  const topEntities = chipsHtml(chunk.top_entities);
  const topBes = chipsHtml(chunk.top_block_entities);
  const topItems = chipsHtml(chunk.top_items);
  return `<div class="chunk-card">
    <div class="chunk-title"><strong>Chunk ${chunk.x}, ${chunk.z}</strong><span class="score-badge">${fmt(chunk.score, 0)}</span></div>
    <div class="muted">Blocks X ${blockX}, Z ${blockZ}</div>
    <div class="kv">
      <div><span>Entities</span>${fmt(chunk.entities)}</div>
      <div><span>Block entities</span>${fmt(chunk.block_entities)}</div>
      <div><span>Items</span>${fmt(chunk.items)}</div>
      <div><span>Create</span>${fmt(chunk.create_block_entities)}</div>
      <div><span>Falling</span>${fmt(chunk.falling_blocks)}</div>
      <div><span>Villagers/Corpses</span>${fmt(chunk.villagers)} / ${fmt(chunk.corpses)}</div>
    </div>
    ${compact ? '' : `<div><b>Entities</b><div class="chips">${topEntities}</div></div>`}
    ${compact ? '' : `<div><b>Block entities</b><div class="chips">${topBes}</div></div>`}
    ${compact ? '' : `<div><b>Items</b><div class="chips">${topItems}</div></div>`}
  </div>`;
}

function chipsHtml(data) {
  const entries = Object.entries(data || {}).slice(0, 8);
  return entries.map(([name, count]) => `<span class="chip">${escapeHtml(shortId(name))} ${fmt(count)}</span>`).join('') || '<span class="muted">нет</span>';
}

function centerChunk(cx, cz) {
  const rect = canvas.getBoundingClientRect();
  app.view.offsetX = rect.width / 2 - (cx + 0.5) * app.view.tile;
  app.view.offsetY = rect.height / 2 - (cz + 0.5) * app.view.tile;
}

canvas.addEventListener('mousemove', (event) => {
  if (app.dragging && app.lastMouse) {
    app.view.offsetX += event.clientX - app.lastMouse.x;
    app.view.offsetY += event.clientY - app.lastMouse.y;
    app.lastMouse = { x: event.clientX, y: event.clientY };
    draw();
    return;
  }
  const pos = screenToChunk(event.clientX, event.clientY);
  const dim = currentDimension();
  app.hoverChunk = findChunk(dim, pos.cx, pos.cz);
  showTooltip(app.hoverChunk, pos.x, pos.y);
  draw();
});

canvas.addEventListener('mouseleave', () => {
  app.hoverChunk = null;
  tooltip.classList.add('hidden');
  draw();
});

canvas.addEventListener('mousedown', (event) => {
  app.dragging = true;
  app.lastMouse = { x: event.clientX, y: event.clientY };
});

window.addEventListener('mouseup', () => {
  app.dragging = false;
  app.lastMouse = null;
});

canvas.addEventListener('click', (event) => {
  const pos = screenToChunk(event.clientX, event.clientY);
  const chunk = findChunk(currentDimension(), pos.cx, pos.cz);
  if (chunk) {
    app.selectedChunk = chunk;
    showChunkDetails(chunk);
    draw();
  }
});

canvas.addEventListener('wheel', (event) => {
  event.preventDefault();
  const rect = canvas.getBoundingClientRect();
  const mx = event.clientX - rect.left;
  const my = event.clientY - rect.top;
  const beforeX = (mx - app.view.offsetX) / app.view.tile;
  const beforeY = (my - app.view.offsetY) / app.view.tile;
  const factor = event.deltaY < 0 ? 1.18 : 0.85;
  app.view.tile = Math.max(1.4, Math.min(64, app.view.tile * factor));
  app.view.offsetX = mx - beforeX * app.view.tile;
  app.view.offsetY = my - beforeY * app.view.tile;
  draw();
}, { passive: false });

el('dimensionSelect').addEventListener('change', (event) => {
  app.dimensionId = event.target.value;
  app.selectedChunk = null;
  app.hoverChunk = null;
  app.view.fitted = null;
  fitIfNeeded();
  updateTopTypes();
  showChunkDetails(null);
  draw();
});

el('metricSelect').addEventListener('change', (event) => {
  app.metric = event.target.value;
  draw();
});

el('jumpButton').addEventListener('click', () => {
  const x = Number(el('jumpX').value);
  const z = Number(el('jumpZ').value);
  if (!Number.isFinite(x) || !Number.isFinite(z)) return;
  const cx = Math.floor(x / 16);
  const cz = Math.floor(z / 16);
  centerChunk(cx, cz);
  app.selectedChunk = findChunk(currentDimension(), cx, cz);
  showChunkDetails(app.selectedChunk || { x: cx, z: cz, block_min_x: cx * 16, block_min_z: cz * 16, score: 0, entities: 0, block_entities: 0, items: 0, create_block_entities: 0, falling_blocks: 0, villagers: 0, corpses: 0 });
  draw();
});

el('refreshButton').addEventListener('click', () => loadState().catch(showLoadError));

window.addEventListener('resize', () => {
  app.view.fitted = null;
  fitIfNeeded();
  draw();
});

function showLoadError(error) {
  el('liveStatus').className = 'status-pill bad';
  el('liveStatus').textContent = `Ошибка: ${error.message}`;
}

loadState().catch(showLoadError);
setInterval(() => loadState().catch(showLoadError), 30000);
