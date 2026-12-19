// The server and all three clients use the same React component and data.
const assert = require('node:assert/strict');
const React = require('react');
const {renderToString} = require('react-dom/server');
const {program} = require('./run.cjs');

function inbox(React, size) {
  const h = React.createElement;
  const topics = ['Invoice', 'Delivery', 'Refund', 'Exchange'];
  const tickets = Array.from({length: size}, (_, i) => ({
    id: i + 1, title: topics[(i + 1) % topics.length] + ' #' + (i + 1), open: (i + 1) % 3 !== 0,
  }));
  return function Inbox() {
    const [query, search] = React.useState('');
    const [open, filter] = React.useState(false);
    const [page, go] = React.useState(0);
    const [star, pin] = React.useState(null);
    const [draft, type] = React.useState('');
    const [notes, save] = React.useState({});
    const [status, announce] = React.useState('');
    const term = query.trim().toLowerCase();
    const matches = tickets.filter(t => (!open || t.open) && t.title.toLowerCase().includes(term));
    const visible = matches.slice(page * 8, page * 8 + 8);
    function submit(event) {
      event.preventDefault();
      const text = draft.trim();
      if (!text || !visible.length) return announce('Enter a note and select a page');
      const id = visible[0].id;
      save({...notes, [id]: text});
      announce('Saved #' + id);
      type('');
    }
    return h('main', null,
      h('input', {id: 'search', value: query, onInput(e) { search(e.target.value); go(0); }}),
      h('button', {id: 'filter', onClick() { filter(!open); go(0); }}, open ? 'Open only' : 'All tickets'),
      h('p', null, matches.length + ' tickets, page ' + (page + 1)),
      h('ul', null, visible.map(t => h('li', {key: t.id},
        h('button', {onClick() { pin(star === t.id ? null : t.id); }},
          (star === t.id ? '★ ' : '') + t.title + (notes[t.id] ? ' — ' + notes[t.id] : ''))))),
      h('button', {id: 'prev', onClick() { if (page) go(page - 1); }}, 'Previous'),
      h('button', {id: 'next', onClick() { if ((page + 1) * 8 < matches.length) go(page + 1); }}, 'Next'),
      h('form', {onSubmit: submit},
        h('input', {id: 'note', value: draft, onInput(e) { type(e.target.value); }}),
        h('button', {type: 'submit'}, 'Save note on first ticket')),
      h('output', null, status));
  };
}

function prepare(component, size) {
  const root = document.getElementById('app');
  const find = selector => document.querySelector(selector);
  const rows = () => Array.from(document.querySelectorAll('main li'));
  const controls = ['main', '#search', '#filter', 'ul', '#prev', '#next', 'form', '#note'];
  const original = controls.map(find);
  function visible() {
    return rows().map(node => {
      const text = node.textContent;
      return {node, text, key: text.match(/#\d+/)[0]};
    });
  }
  let previous = visible();
  const App = component(React, size);
  globalThis.hydrate = () => {
    ReactDOM.flushSync(() => {
      ReactDOM.hydrateRoot(root, React.createElement(App), {onRecoverableError(error) { throw error; }});
    });
  };
  globalThis.act = (selector, value) => {
    const target = find(selector);
    ReactDOM.flushSync(() => {
      if (selector === 'form') {
        if (target.dispatchEvent(new Event('submit', {bubbles: true, cancelable: true}))) {
          throw Error('uncanceled submission');
        }
      } else if (value === undefined) {
        target.click();
      } else {
        target.value = value;
        target.dispatchEvent(new Event('input', {bubbles: true}));
      }
    });
  };
  globalThis.inspectInbox = () => {
    const list = visible();
    const prior = new Map(previous.map(row => [row.key, row.node]));
    const retained = list.every(row => !prior.has(row.key) || prior.get(row.key) === row.node);
    previous = list;
    return {
      controls: controls.every((selector, i) => original[i] && original[i] === find(selector)),
      retained, rows: list.map(row => row.text), summary: find('main p').textContent,
      query: find('#search').value, filter: find('#filter').textContent,
      draft: find('#note').value, status: find('output').textContent,
    };
  };
}

const sizes = [240, 4800];

function plan(size) {
  if (!sizes.includes(size)) throw Error('unsupported ticket count');
  const markup = renderToString(React.createElement(inbox(React, size)));
  const html = '<!doctype html><html><head></head><body><div id="app">' + markup + '</div></body></html>';
  const loads = program('react', 'event').steps.filter(s => s.name.startsWith('load ')).map(s => s.source);
  const setup = '(' + prepare.toString() + ')(' + inbox.toString() + ',' + size + ')';
  const steps = [];
  // Independent expected pages for the deterministic ticket sequence.
  const a = [4, 8, 16, 20, 28, 32, 40, 44].map(id => 'Invoice #' + id);
  const b = [52, 56, 64, 68, 76, 80, 88, 92].map(id => 'Invoice #' + id);
  const saved = 'Call Ana ✓';
  const state = {
    controls: true, retained: true, query: '', filter: 'All tickets', draft: '', status: '',
    summary: size + ' tickets, page 1',
    rows: ['Delivery #1', 'Refund #2', 'Exchange #3', 'Invoice #4',
      'Delivery #5', 'Refund #6', 'Exchange #7', 'Invoice #8'],
  };
  function step(name, source, updates) {
    Object.assign(state, updates);
    steps.push({name, source, inspect: 'inspectInbox()', expected: {...state}});
  }
  step('hydrate', 'hydrate()');
  step('search', "act('#search','INvoice')", {query: 'INvoice', summary: size / 4 + ' tickets, page 1',
    rows: [4, 8, 12, 16, 20, 24, 28, 32].map(id => 'Invoice #' + id)});
  step('filter', "act('#filter')", {filter: 'Open only', summary: size / 6 + ' tickets, page 1', rows: a});
  step('next', "act('#next')", {summary: size / 6 + ' tickets, page 2', rows: b});
  step('star', "act('li button')", {rows: ['★ Invoice #52', ...b.slice(1)]});
  step('invalid', "act('form')", {status: 'Enter a note and select a page'});
  step('type', "act('#note','  Call Ana ✓  ')", {draft: '  Call Ana ✓  '});
  const edited = ['★ Invoice #52 — ' + saved, ...b.slice(1)];
  step('submit', "act('form')", {status: 'Saved #52', draft: '', rows: edited});
  step('previous', "act('#prev')", {summary: size / 6 + ' tickets, page 1', rows: a});
  step('return', "act('#next')", {summary: size / 6 + ' tickets, page 2', rows: edited});
  step('empty', "act('#search','missing')", {query: 'missing', summary: '0 tickets, page 1', rows: []});
  step('clear', "act('#search','')", {query: '', summary: 2 * size / 3 + ' tickets, page 1',
    rows: ['Delivery #1', 'Refund #2', 'Invoice #4', 'Delivery #5',
      'Exchange #7', 'Invoice #8', 'Refund #10', 'Exchange #11']});
  return {html, loads, setup, steps};
}

// Keep observations outside the timed driver calls. Check against the
// independent expectations even if all three engines agree with one another.
async function replay(input, evaluate, run = (_, source) => evaluate(source)) {
  await run('react', input.loads[0]);
  await run('react-dom', input.loads[1]);
  await run('setup', input.setup);
  const snapshots = {};
  for (const {name, source, inspect, expected} of input.steps) {
    await run(name, source);
    snapshots[name] = await evaluate(inspect);
    assert.deepEqual(snapshots[name], expected, name);
  }
  return snapshots;
}

module.exports = {plan, sizes, replay};
