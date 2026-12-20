// Recreate the checkpoint chart from the same observations as the report.
const fs = require('node:fs');
const {widths} = require('./local-cache.cjs');
const {counts, rounds} = require('./cache-throughput.cjs');
const {prefixes, validate} = require('./cache-throughput-report.cjs');

function series(trials, width) {
  const points = mode => prefixes(trials.filter(t =>
    t.count === counts.at(-1) && t.mode === mode && t.width === width));
  const source = points('source');
  const local = points('local');
  return Array.from({length: rounds + 1}, (_, r) => {
    const rate = point => r === rounds ? point.rate : point.rates[r];
    return local.map((p, i) => 100 * (rate(p) / rate(source[i]) - 1));
  });
}

function chart(data) {
  validate(data);
  const panels = widths.map(width => series(data.trials, width));
  const values = panels.flat(2);
  const step = Math.max(10, 10 * Math.ceil((Math.max(...values, 0) - Math.min(...values, 0)) / 60));
  const lo = step * Math.min(-1, Math.floor(Math.min(...values) / step));
  const hi = step * Math.max(1, Math.ceil(Math.max(...values) / step));
  const y = v => (142 + (hi - v) / (hi - lo) * 242).toFixed(1);
  const out = [
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 472" role="img" aria-labelledby="title desc">',
    '<title id="title">Local cache throughput relative to source</title>',
    '<desc id="desc">Cumulative jobs per second at 16 and 32 workers. Positive percentages favor local caching. The dark line pools elapsed time across three rounds. Gray lines show individual rounds.</desc>',
    '<rect width="1040" height="472" fill="#fff"/>',
    '<g font-family="system-ui, sans-serif" fill="#1c3047" font-size="15">',
    '<text x="32" y="40" font-size="24" font-weight="700">Local cache throughput relative to source</text>',
    '<text x="32" y="70" fill="#465d73">Cumulative jobs/s from dispatcher start. Values above zero favor local caching.</text>',
    '<path d="M714 34h32" stroke="#005dc0" stroke-width="4"/><text x="756" y="39">Pooled</text>',
    '<path d="M840 34h32" stroke="#91a4b7" stroke-width="2"/><text x="882" y="39">Each round</text>',
  ];
  panels.forEach((lines, panel) => {
    const x = i => 84 + 502 * panel + 27 * i;
    out.push('<text x="' + x(0) + '" y="113" font-size="18" font-weight="700">' + widths[panel] + ' workers</text>');
    for (let v = lo; v <= hi; v += step) {
      out.push('<path d="M' + x(0) + ' ' + y(v) + 'h405" stroke="' + (v ? '#e0e7ef' : '#334d69') + '"/>',
        '<text x="' + (x(0) - 10) + '" y="' + y(v) + '" dy="5" text-anchor="end">' + v + '%</text>');
    }
    for (const i of [0, 3, 7, 11, 15]) {
      out.push('<text x="' + x(i) + '" y="412" text-anchor="middle">' + ((i + 1) * counts[0]).toLocaleString('en-US') + '</text>');
    }
    lines.forEach((line, r) => {
      const points = line.map((v, i) => x(i) + ',' + y(v)).join(' ');
      const style = r === rounds ? 'stroke="#005dc0" stroke-width="4"' : 'stroke="#91a4b7" stroke-width="2"';
      out.push('<polyline points="' + points + '" fill="none" stroke-linejoin="round" ' + style + '/>');
    });
  });
  out.push('<text x="520" y="451" text-anchor="middle">Completed jobs in a 1,536-job batch</text>', '</g>', '</svg>');
  return out.join('\n') + '\n';
}

module.exports = {chart};
if (require.main === module) process.stdout.write(chart(JSON.parse(fs.readFileSync(process.argv[2]))));
