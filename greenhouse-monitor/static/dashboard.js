const formatTime = new Intl.DateTimeFormat([], {hour: 'numeric', minute: '2-digit', second: '2-digit'});
const shortTime = new Intl.DateTimeFormat([], {hour: 'numeric', minute: '2-digit'});
const settings = {
  temperature: {unit: '°C', color: '#b66b35', threshold: 32},
  humidity: {unit: '%', color: '#456b98'},
  soil: {unit: '%', color: '#427a4e', threshold: 30},
};
const canvas = document.querySelector('#chart');
const metric = document.querySelector('#metric');
const status = document.querySelector('#status');
let mode = 'demo';
let values = [];
let requestInFlight;

function setStatus(message, warning = false) {
  status.querySelector('span').textContent = message;
  status.dataset.tone = warning ? 'warning' : 'normal';
}

function renderChart() {
  const {width, height} = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const scale = window.devicePixelRatio || 1;
  canvas.width = width * scale;
  canvas.height = height * scale;
  const ctx = canvas.getContext('2d');
  ctx.scale(scale, scale);
  if (!values.length) {
    canvas.setAttribute('aria-label', 'No sensor readings');
    return;
  }
  const config = settings[metric.value];
  const series = values.map(row => row[metric.value]);
  const times = values.map(row => Date.parse(row.timestamp));
  const last = series[series.length - 1];
  canvas.setAttribute('aria-label', `${metric.selectedOptions[0].text}: ${series.length} readings, latest ${last} ${config.unit}`);
  const extent = config.threshold === undefined ? series : [...series, config.threshold];
  const step = Math.max(1, Math.ceil((Math.max(...extent) - Math.min(...extent)) / 4));
  const min = Math.floor(Math.min(...extent) / step) * step - step;
  const max = Math.ceil(Math.max(...extent) / step) * step + step;
  const left = 43, right = width - 12, top = 12, bottom = height - 31;
  const t0 = times[0], t1 = times[times.length - 1];
  const x = t => t1 === t0 ? (left + right) / 2 : left + (t - t0) * (right - left) / (t1 - t0);
  const y = v => bottom - (v - min) * (bottom - top) / (max - min);
  ctx.font = '12px system-ui, sans-serif';
  ctx.fillStyle = '#52665c';
  ctx.textAlign = 'right';
  for (let i = 0; i <= 4; i++) {
    const level = min + (max - min) * i / 4;
    const row = y(level);
    ctx.strokeStyle = '#e3ebe5';
    ctx.beginPath(); ctx.moveTo(left, row); ctx.lineTo(right, row); ctx.stroke();
    ctx.fillText(`${Number(level.toFixed(1))}${config.unit}`, left - 6, row + 4);
  }
  const labels = t0 === t1 ? [t0] : [t0, (t0 + t1) / 2, t1];
  labels.forEach((time, index) => {
    ctx.textAlign = labels.length === 1 ? 'center' : ['left', 'center', 'right'][index];
    ctx.fillText(shortTime.format(time), x(time), height - 8);
  });
  if (config.threshold !== undefined) {
    ctx.strokeStyle = '#b48369';
    ctx.setLineDash([5, 5]);
    ctx.beginPath(); ctx.moveTo(left, y(config.threshold)); ctx.lineTo(right, y(config.threshold)); ctx.stroke();
    ctx.setLineDash([]);
  }
  const trace = () => series.forEach((value, i) => {
    const plotX = x(times[i]), plotY = y(value);
    if (i === 0) ctx.moveTo(plotX, plotY);
    else ctx.lineTo(plotX, plotY);
  });
  ctx.beginPath(); trace();
  ctx.lineTo(x(t1), bottom); ctx.lineTo(x(t0), bottom); ctx.closePath();
  const fill = ctx.createLinearGradient(0, top, 0, bottom);
  fill.addColorStop(0, config.color + '45');
  fill.addColorStop(1, config.color + '05');
  ctx.fillStyle = fill; ctx.fill();
  ctx.beginPath(); trace();
  ctx.strokeStyle = config.color; ctx.lineWidth = 2.5; ctx.stroke();
  ctx.beginPath(); ctx.arc(x(t1), y(last), 4, 0, Math.PI * 2);
  ctx.fillStyle = config.color; ctx.fill();
}

function render(data) {
  values = data.readings;
  const latest = values[values.length - 1];
  for (const field of Object.keys(settings)) {
    document.getElementById(field).textContent = latest ? latest[field].toFixed(1) : '—';
  }
  for (const field of ['pump', 'fan']) {
    const badge = document.getElementById(field);
    badge.textContent = latest ? (latest[field] ? 'On' : 'Off') : '—';
    badge.classList.toggle('active', Boolean(latest?.[field]));
  }
  const alerts = document.querySelector('#alerts');
  const emptyLabel = latest ? 'No active alerts' : 'Waiting for readings';
  alerts.replaceChildren(...(data.alerts.length ? data.alerts : [{title: emptyLabel}]).map(alert => {
    const li = document.createElement('li');
    const title = document.createElement('strong');
    title.textContent = alert.title;
    li.append(title);
    if (alert.detail) {
      const detail = document.createElement('span');
      detail.textContent = alert.detail;
      li.append(detail);
    } else li.className = 'neutral';
    return li;
  }));
  const rows = document.querySelector('#rows');
  rows.replaceChildren(...values.slice(-5).reverse().map(row => {
    const tr = document.createElement('tr');
    [formatTime.format(Date.parse(row.timestamp)), `${row.temperature.toFixed(1)} °C`, `${row.humidity.toFixed(1)}%`, `${row.soil.toFixed(1)}%`].forEach(value => {
      tr.insertCell().textContent = value;
    });
    return tr;
  }));
  if (!latest) {
    const cell = rows.insertRow().insertCell();
    cell.colSpan = 4;
    cell.textContent = 'No readings yet.';
  }
  document.querySelector('#chart-empty').hidden = Boolean(latest);
  document.querySelector('#history-caption').textContent = latest ? `Last ${values.length} readings` : 'Recent readings';
  renderChart();
}

async function refresh() {
  requestInFlight?.abort();
  const controller = new AbortController();
  requestInFlight = controller;
  try {
    const response = await fetch(`/api/readings?mode=${mode}`, {signal: controller.signal});
    if (!response.ok) throw new Error('Refresh failed');
    const data = await response.json();
    if (controller.signal.aborted) return;
    render(data);
    const latest = values[values.length - 1];
    if (!latest) setStatus('Waiting for device', true);
    else if (mode === 'demo') setStatus('Simulated data');
    else {
      const stale = Date.now() - Date.parse(latest.timestamp) > 45000;
      setStatus(stale ? 'Device offline' : 'Device reporting', stale);
    }
  } catch (error) {
    if (error.name !== 'AbortError') setStatus('Connection interrupted', true);
  } finally {
    if (requestInFlight === controller) requestInFlight = null;
  }
}

document.querySelectorAll('button[data-mode]').forEach(button => button.addEventListener('click', () => {
  if (mode === button.dataset.mode) return;
  mode = button.dataset.mode;
  document.querySelectorAll('button[data-mode]').forEach(item => item.setAttribute('aria-pressed', item === button));
  document.querySelector('#subtitle').textContent = mode === 'demo'
    ? 'Showing simulated sensor readings.'
    : 'Showing readings received from your device.';
  render({readings: [], alerts: []});
  setStatus('Loading readings');
  refresh();
}));
metric.addEventListener('change', renderChart);
new ResizeObserver(renderChart).observe(canvas);
setInterval(() => { if (!requestInFlight) refresh(); }, 5000);
refresh();
