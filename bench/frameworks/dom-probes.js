// The adapter inserts this block into a private copy of the worker bootstrap
// before it freezes the prototypes. Only outermost DOM calls own CPU samples.
const probes = (() => {
  const now = globalThis.__cpuNs;
  let active = false, depth = 0, dom = 0, start, rendered, view, methods;
  function wrap(fn, name) {
    return function (...args) {
      if (!active || depth) return Reflect.apply(fn, this, args);
      methods[name] = (methods[name] || 0) + 1;
      depth++;
      const from = now();
      try { return Reflect.apply(fn, this, args); }
      finally { dom += now() - from; depth--; }
    };
  }
  function install(target) {
    for (const [name, descriptor] of Object.entries(Object.getOwnPropertyDescriptors(target))) {
      if (!descriptor.configurable || name === 'constructor') continue;
      for (const key of ['value', 'get', 'set']) {
        if (typeof descriptor[key] === 'function') {
          descriptor[key] = wrap(descriptor[key], key === 'value' ? name : key + ' ' + name);
        }
      }
      Object.defineProperty(target, name, descriptor);
    }
  }
  globalThis.__stages = {
    begin() {
      methods = Object.create(null);
      dom = 0;
      active = true;
      start = now();
    },
    viewReady() {
      view = now() - start;
      rendered = now();
    },
    end() {
      const render = now() - rendered;
      active = false;
      return {view, render, dom, methods};
    },
  };
  return {install};
})();
for (const proto of [HTMLElement, Element, Text, Node, EventTarget]) probes.install(proto.prototype);
