// Render directly into a separate root to isolate keyed DOM work from the counter.
function prepare(framework, size) {
  const host = document.createElement('div');
  host.id = 'list-bench';
  document.body.appendChild(host);
  const h = framework === 'preact' ? preact.h : framework === 'vue' ? Vue.h : React.createElement;
  const root = framework === 'react' ? ReactDOM.createRoot(host) : null;
  const keys = Array.from({length: size}, (_, i) => String(i));
  const refs = new Map();
  function render(labels) {
    const view = h('ul', null, labels.map(label => h('li', {key: label}, label)));
    if (root) ReactDOM.flushSync(() => root.render(view));
    else if (framework === 'preact') preact.render(view, host);
    else Vue.render(view, host);
  }
  globalThis.listBench = {
    mount() { render(keys); },
    insert() { render([keys.at(-1), 'new', ...keys.slice(0, -1)]); },
    remove() { render(['new', ...keys.slice(0, -1)]); },
    inspect() {
      const nodes = Array.from(document.querySelectorAll('#list-bench > ul > li'));
      const labels = nodes.map(node => node.textContent);
      const retained = nodes.every((node, i) => !refs.has(labels[i]) || refs.get(labels[i]) === node);
      nodes.forEach((node, i) => refs.set(labels[i], node));
      return {labels, retained};
    },
    close() { host.remove(); },
  };
}

function listPlan(framework, size) {
  const labels = Array.from({length: size}, (_, i) => String(i));
  const inserted = [String(size - 1), 'new', ...labels.slice(0, size - 1)];
  const operations = [];
  for (const [name, expected] of [
    ['mount', labels], ['insert', inserted], ['remove', inserted.slice(1)],
  ]) {
    operations.push({name, source: 'listBench.' + name + '()',
      expected: {labels: expected, retained: true}});
  }
  return {
    setup: '(' + prepare.toString() + ')(' + JSON.stringify(framework) + ',' + size + ')',
    operations, inspect: 'listBench.inspect()', close: 'listBench.close()',
  };
}

module.exports = {listPlan};
