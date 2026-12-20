const fs = require('node:fs');
const {widths} = require('./local-cache.cjs');
const {counts} = require('./cache-throughput.cjs');
const {summarize} = require('./batch-cache-report.cjs');
const {modes} = require('./hybrid-cache.cjs');
const {validate} = require('./hybrid-cache-report.cjs');

function chart(data) {
  validate(data);
  const panels = widths.map(width => counts.map(count => modes.map(mode =>
    summarize(data.trials.filter(t => t.width === width && t.count === count && t.mode === mode)).rate)));
  const step = 5 * Math.ceil(Math.max(...panels.flat(2)) / 20);
  const colors = ['#8594a6', '#267595', '#7652aa', '#017c61'];
  const labels = ['Source', 'Shared memfd', 'Local', 'Hybrid'];
  const y = rate => 400 - 57 * rate / step;
  const out = [
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 472" role="img" aria-labelledby="title desc">',
    '<title id="title">Whole-batch throughput by cache mode</title>',
    '<desc id="desc">Jobs per second at 16 and 32 workers. Each bar includes startup and shutdown across four cold batches. Higher is faster.</desc>',
    '<rect width="1120" height="472" fill="white"/>',
    '<g font-family="system-ui, sans-serif" fill="#1c3047" font-size="15">',
    '<text x="30" y="40" font-size="24" font-weight="700">Whole-batch throughput</text>',
    '<text x="30" y="71" fill="#465d73">Jobs/s across four cold batches, including startup and shutdown</text>',
  ];
  labels.forEach((label, i) => {
    const x = [615, 723, 895, 990][i];
    out.push('<rect x="' + x + '" y="38" width="15" height="15" rx="2" fill="' + colors[i] + '"/>',
      '<text x="' + (x + 23) + '" y="51">' + label + '</text>');
  });
  panels.forEach((panel, p) => {
    const left = 66 + 550 * p;
    out.push('<text x="' + left + '" y="121" font-size="19" font-weight="700">' + widths[p] + ' workers</text>');
    for (let tick = 0; tick <= 4; tick++) {
      const top = y(tick * step);
      out.push('<path d="M' + left + ' ' + top + 'h474" stroke="#d7e0e9"/>',
        '<text x="' + (left - 12) + '" y="' + (top + 5) + '" text-anchor="end">' + tick * step + '</text>');
    }
    panel.forEach((rates, index) => {
      const center = left + 79 + 158 * index;
      out.push('<text x="' + center + '" y="430" text-anchor="middle">' +
        counts[index].toLocaleString('en-US') + ' jobs</text>');
      rates.forEach((rate, i) => {
        const x = center + (i - 1.5) * 36;
        const top = y(rate);
        out.push('<rect x="' + (x - 15) + '" y="' + top.toFixed(2) + '" width="30" height="' +
          (400 - top).toFixed(2) + '" fill="' + colors[i] + '"/>',
          '<text x="' + x + '" y="' + (top - 9).toFixed(2) + '" text-anchor="middle" font-size="13">' +
          Math.round(rate) + '</text>');
      });
    });
  });
  out.push('</g>', '</svg>');
  return out.join('\n') + '\n';
}

module.exports = {chart};
if (require.main === module) process.stdout.write(chart(JSON.parse(fs.readFileSync(process.argv[2]))));
