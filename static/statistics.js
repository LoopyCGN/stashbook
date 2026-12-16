document.querySelectorAll('[data-stat-interactive]').forEach((panel) => {
  const output = panel.querySelector('[data-stat-output]');
  function showDetail(event) {
    const button = event.target.closest('[data-stat-detail]');
    if (!button) return;
    output.hidden = false;
    output.textContent = button.dataset.statDetail;
  }
  panel.addEventListener('focusin', showDetail);
  panel.addEventListener('click', showDetail);
});

document.querySelectorAll('[data-chart]').forEach((chart) => {
  const canvas = chart.querySelector('canvas');
  const context = canvas.getContext('2d');
  if (!context) return;
  const points = Array.from(chart.querySelectorAll('.dash-column'), (column) => column.dataset.line);
  if (!points.some((point) => point !== undefined)) return;
  function draw() {
    const { width, height } = canvas.getBoundingClientRect();
    const scale = window.devicePixelRatio || 1;
    canvas.width = width * scale;
    canvas.height = height * scale;
    context.scale(scale, scale);
    context.strokeStyle = getComputedStyle(chart).getPropertyValue('--trend').trim();
    context.lineWidth = 2;
    context.setLineDash([5, 3]);
    context.beginPath();
    let connected = false;
    points.forEach((value, index) => {
      if (value === undefined) {
        connected = false;
        return;
      }
      const x = (index + 0.5) * width / points.length;
      const y = 2 + (1 - Number(value) / 100) * (height - 4);
      if (connected) context.lineTo(x, y);
      else {
        context.moveTo(x - 1, y);
        context.lineTo(x + 1, y);
      }
      connected = true;
    });
    context.stroke();
  }
  window.addEventListener('stashbook-theme', draw);
  new ResizeObserver(draw).observe(canvas);
});
