((bridge) => {
  "use strict";
  delete globalThis.__certus;
  const networkTask = globalThis.__networkTask;
  delete globalThis.__networkTask;
  const {parse, stringify} = JSON;
  const call = (...args) => parse(bridge(stringify(args)));
  const elements = new Map();
  const handles = new WeakMap();
  const listeners = new WeakMap();
  const state = new WeakMap();

  class Event {
    constructor(type, options = {}) {
      this.type = String(type);
      this.bubbles = Boolean(options.bubbles);
      this.cancelable = Boolean(options.cancelable);
      state.set(this, {target: null, current: null, canceled: false});
    }
    get target() { return state.get(this).target; }
    get currentTarget() { return state.get(this).current; }
    get defaultPrevented() { return state.get(this).canceled; }
    preventDefault() { if (this.cancelable) state.get(this).canceled = true; }
    stopPropagation() { state.get(this).stop = true; }
    stopImmediatePropagation() {
      this.stopPropagation();
      state.get(this).immediate = true;
    }
  }
  class CustomEvent extends Event {
    constructor(type, options = {}) {
      super(type, options);
      this.detail = options.detail ?? null;
    }
  }

  class EventTarget {
    addEventListener(type, fn, options = {}) {
      if (fn == null) return;
      if (typeof fn !== "function") throw new TypeError("expected a listener function");
      if (options === true || options?.capture) throw new TypeError("capture unsupported");
      if (!listeners.has(this)) listeners.set(this, new Map());
      const list = listeners.get(this);
      const name = String(type);
      if (!list.has(name)) list.set(name, new Map());
      const entries = list.get(name);
      if (!entries.has(fn)) entries.set(fn, {once: Boolean(options?.once)});
    }
    removeEventListener(type, fn) {
      listeners.get(this)?.get(String(type))?.delete(fn);
    }
    dispatchEvent(event) {
      const data = state.get(event);
      if (!data || data.current) throw new TypeError("invalid or active event");
      data.target = this;
      data.stop = data.immediate = false;
      const path = [this];
      let id = handles.get(this);
      if (event.bubbles && id) {
        while ((id = call("parent", id))) path.push(element(id));
        path.push(document);
      }
      if (event.bubbles && path.at(-1) === document) path.push(globalThis);
      try {
        for (const target of path) {
          data.current = target;
          const entries = listeners.get(target)?.get(event.type);
          if (entries) {
            for (const [fn, entry] of [...entries]) {
              if (entries.get(fn) !== entry) continue;
              if (entry.once) entries.delete(fn);
              fn.call(target, event);
              if (data.immediate) break;
            }
          }
          if (data.stop) break;
        }
      } finally {
        data.current = null;
      }
      return !data.canceled;
    }
  }
  function click(target) {
    return target.dispatchEvent(new Event("click", {bubbles: true, cancelable: true}));
  }
  class Element extends EventTarget {
    #handle;
    constructor(handle) {
      super();
      this.#handle = handle;
      handles.set(this, handle);
    }
    get textContent() { return call("text", this.#handle); }
    set textContent(value) { call("set-text", this.#handle, String(value ?? "")); }
    getAttribute(name) { return call("attr", this.#handle, String(name).toLowerCase()); }
    setAttribute(name, value) { call("set-attr", this.#handle, String(name).toLowerCase(), String(value)); }
    get id() { return this.getAttribute("id") ?? ""; }
    set id(value) { this.setAttribute("id", value); }
    get className() { return this.getAttribute("class") ?? ""; }
    set className(value) { this.setAttribute("class", value); }
    click() { click(this); }
  }
  Object.freeze(EventTarget.prototype);
  Object.freeze(Element.prototype);
  function element(id) {
    if (!elements.has(id)) elements.set(id, Object.freeze(new Element(id)));
    return elements.get(id);
  }
  function find(css) {
    return call("lookup", String(css)).map(element);
  }
  const document = Object.freeze(Object.assign(new EventTarget(), {
    querySelector(css) { return find(css)[0] ?? null; },
    querySelectorAll(css) { return find(css); },
    getElementById(id) {
      if (!/^[\w-]+$/.test(String(id))) throw new TypeError("unsupported id");
      return find("#" + id)[0] ?? null;
    }
  }));
  Object.defineProperty(globalThis, "document", {value: document});

  // The host advances a virtual clock. Run one due callback at a time so the
  // engine can drain its Promise queue before the next timer fires.
  let now = 0, until = 0, serial = 0;
  const timers = new Map();
  function schedule(repeat, fn, delay = 0, ...args) {
    if (typeof fn !== "function") throw new TypeError("expected a timer function");
    if (timers.size >= 256) throw new RangeError("too many timers");
    const ms = Math.max(repeat ? 1 : 0, Math.min(2147483647, Math.trunc(Number(delay)) || 0));
    timers.set(++serial, {fn, args, due: now + ms, interval: repeat ? ms : 0});
    return serial;
  }
  const cancel = id => { timers.delete(Number(id)); };
  Object.assign(globalThis, {
    window: globalThis, Event, CustomEvent, EventTarget,
    performance: Object.freeze({now: () => now}),
    setTimeout: schedule.bind(null, false), clearTimeout: cancel,
    setInterval: schedule.bind(null, true), clearInterval: cancel,
    queueMicrotask(fn) {
      if (typeof fn !== "function") throw new TypeError("expected a microtask function");
      Promise.resolve().then(() => fn());
    }
  });
  for (const name of ["addEventListener", "removeEventListener", "dispatchEvent"]) {
    globalThis[name] = EventTarget.prototype[name].bind(globalThis);
  }
  // C retains this function, outside the page's globals.
  return function drive(kind, arg) {
    if (kind === "F") return networkTask();
    if (kind === "C") return !click(element(arg));
    if (kind === "T") until = now + arg;
    let chosen, key;
    for (const [id, timer] of timers) {
      if (timer.due <= until && (!chosen || timer.due < chosen.due)) {
        chosen = timer;
        key = id;
      }
    }
    if (!chosen) {
      now = until;
      return false;
    }
    if (kind === "t" && !arg) throw new RangeError("JavaScript timer limit exceeded");
    now = chosen.due;
    if (chosen.interval) chosen.due += chosen.interval;
    else timers.delete(key);
    chosen.fn.apply(globalThis, chosen.args);
    return true;
  };
})(globalThis.__certus);
