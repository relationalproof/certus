// The same view, initial state and updates run in both engines.
const bundles = {
  preact: ['preact/dist/preact.umd.js'],
  vue: ['vue/dist/vue.runtime.global.prod.js'],
  react: ['react/umd/react.production.min.js', 'react-dom/umd/react-dom.production.min.js'],
};
const scenarios = ['render', 'event', 'list', 'hydration'];
const initial = '<section><button>Count 0</button><ul><li>A</li><li>B</li></ul></section>';

function start(engine, hydrate) {
  const root = document.getElementById('app');
  const button = () => document.querySelector('#app button');
  const rows = () => Array.from(document.querySelectorAll('#app li'));
  let original, a, b, update;
  function remember() {
    original = button();
    [a, b] = rows();
  }
  if (hydrate) remember();
  function view(h, count, items, increment) {
    return h('section', null, [
      h('button', {key: 'counter', onClick: increment}, 'Count ' + count),
      h('ul', {key: 'items'}, items.map(label => h('li', {key: label}, label))),
    ]);
  }
  const flush = action => engine === 'react' ? ReactDOM.flushSync(action) : action();
  const initial = ['A', 'B'];
  if (engine === 'preact') {
    class App extends preact.Component {
      constructor(props) {
        super(props);
        this.state = {count: 0, items: initial};
        update = items => this.setState({items});
      }
      render() {
        return view(preact.h, this.state.count, this.state.items,
          () => this.setState({count: this.state.count + 1}));
      }
    }
    (hydrate ? preact.hydrate : preact.render)(preact.h(App, null), root);
  } else if (engine === 'vue') {
    const app = (hydrate ? Vue.createSSRApp : Vue.createApp)({
      setup() {
        const count = Vue.ref(0), items = Vue.ref(initial);
        update = next => { items.value = next; };
        return () => view(Vue.h, count.value, items.value, () => { count.value++; });
      },
    });
    app.mount(root);
  } else {
    function App() {
      const [count, setCount] = React.useState(0);
      const [items, setItems] = React.useState(initial);
      update = setItems;
      return view(React.createElement, count, items, () => setCount(count + 1));
    }
    const app = React.createElement(App);
    flush(() => {
      if (hydrate) ReactDOM.hydrateRoot(root, app, {onRecoverableError(e) { throw e; }});
      else ReactDOM.createRoot(root).render(app);
    });
  }
  globalThis.actions = {
    inspect(first) {
      if (first && !hydrate) remember();
      const list = rows();
      const labels = list.map(el => el.textContent);
      return {
        button: button()?.textContent ?? null, labels,
        sameButton: Boolean(original) && original === button(),
        sameA: Boolean(a) && a === list[labels.indexOf('A')],
        sameB: labels.includes('B') ? Boolean(b) && b === list[labels.indexOf('B')] : null,
      };
    },
    click() { flush(() => button().click()); },
    insert() { flush(() => update(['B', 'C', 'A'])); },
    remove() { flush(() => update(['C', 'A'])); },
  };
}

function plan(engine, scenario) {
  const hydrate = scenario === 'hydration';
  const html = '<!doctype html><html><head></head><body><div id="app">' +
    (hydrate ? initial : '') + '</div></body></html>';
  const steps = [{name: hydrate ? 'hydrate' : 'mount',
    source: '(' + start.toString() + ')(' + JSON.stringify(engine) + ',' + hydrate + ')'}];
  function check(name, button, labels, first = false) {
    steps.push({name, source: 'actions.inspect(' + first + ')', expected: {
      button: 'Count ' + button, labels, sameButton: true, sameA: true,
      sameB: labels.includes('B') ? true : null,
    }});
  }
  check('initial', 0, ['A', 'B'], true);
  if (scenario === 'event' || hydrate) {
    steps.push({name: 'click', source: 'actions.click()'});
    check('updated', 1, ['A', 'B']);
  } else if (scenario === 'list') {
    steps.push({name: 'insert', source: 'actions.insert()'});
    check('inserted', 0, ['B', 'C', 'A']);
    steps.push({name: 'remove', source: 'actions.remove()'});
    check('removed', 0, ['C', 'A']);
  }
  return {html, steps};
}

module.exports = {bundles, scenarios, plan};
