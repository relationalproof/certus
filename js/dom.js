((bridge) => {
  "use strict";
  delete globalThis.__certus;
  const networkTask = globalThis.__networkTask;
  delete globalThis.__networkTask;
  const {parse, stringify} = JSON;
  const request = args => parse(bridge(stringify(args)));
  const elements = new Map();
  const handles = new WeakMap();
  const texts = new WeakSet();

  // Negative references only exist inside one construction batch. Flush
  // before consulting the host or accepting the result of a script turn.
  const pending = [], created = [], edits = [];
  // One parent, then up to 32 children. Removals always precede appends.
  let removed = 0;
  function flush() {
    if (edits.length) {
      applyMoves();
      if (removed) request(["edit-many", edits[0], removed, ...edits.slice(1)]);
      else request(["append-many", ...edits]);
      removed = edits.length = 0;
    }
    if (!pending.length) return;
    const ids = request(["build", pending]);
    for (let i = 0; i < created.length; i++) {
      handles.set(created[i], ids[i]);
      elements.set(ids[i], created[i]);
    }
    pending.length = created.length = 0;
  }
  function call(op, node, ...args) {
    flush();
    return request([op, handles.get(node), ...args.map(arg =>
      typeof arg === "string" ? arg : handles.get(arg))]);
  }
  function create(value, text) {
    const op = text ? "create-text" : "create";
    if (value.length > 4096) {
      flush();
      return newNode(element(request([op, value]), text));
    }
    // Leave room for the text child of a newly created element.
    if (edits.length || pending.length === 8 ||
        (!text && pending.length === 7 && pending.at(-1)[0] === "leaves")) flush();
    const ref = -1 - created.length;
    const node = text ? new Text(factory, ref) : new HTMLElement(factory, ref);
    pending.push([op, value]);
    created.push(node);
    return newNode(node);
  }
  function packLeaf(parent, child) {
    // Only fold adjacent creations. Their returned handles stay in the
    // original element/text order even when the outer attachment is folded.
    if (handles.get(parent) !== 1 - created.length || handles.get(child) !== -created.length ||
        pending.at(-2)?.[0] !== "create" || pending.at(-1)?.[0] !== "create-text" ||
        pending.at(-1)[1].length > 512) return false;
    const text = pending.pop()[1], tag = pending.pop()[1];
    let group = pending.at(-1);
    if (group?.[0] !== "leaves" || group[1].length === 4) {
      group = ["leaves", []];
      pending.push(group);
    }
    group[1].push([tag, text, null]);
    return true;
  }
  function queueEdit(parent, child, remove) {
    if (pending.length || edits.length === 33 ||
        (edits.length && (edits[0] !== handles.get(parent) || (remove && edits.length > removed + 1)))) flush();
    if (!edits.length) edits.push(handles.get(parent));
    edits.push(handles.get(child));
    if (remove) removed++;
  }
  function separateTree(parent, child) {
    if (parents.get(child) !== null || texts.has(parent)) return false;
    // Only a complete, cached path to another root rules out a cycle.
    // A missing link or deep path falls back to synchronous validation.
    for (let i = 0; i < 32; i++) {
      if (parent === child) return false;
      parent = parents.get(parent);
      if (parent === null) return true;
      if (parent === undefined) return false;
    }
    return false;
  }
  function append(parent, child) {
    invalidateReads();
    const ref = handles.get(child);
    const separate = (ref > 0 || parents.get(parent) === null) && separateTree(parent, child);
    if (separate && ref < 0) {
      const last = pending.at(-1);
      if (last[0] === "leaves" && ref === 1 - created.length && last[1].at(-1)[2] === null) {
        last[1].at(-1)[2] = handles.get(parent);
      } else if (!packLeaf(parent, child)) {
        if (pending.length < 8) pending.push(["append", handles.get(parent), ref]);
        else call("append", parent, child);
      }
    } else if (ref > 0 && (separate || parents.get(child) === parent)) {
      // Joining independent roots and moving a direct child to the end
      // cannot introduce a cycle. Other moves require a synchronous check.
      queueEdit(parent, child, false);
      if (!separate) {
        // A direct child stays under the same parent. Its entire subtree
        // keeps the same connectivity, even while the parent is detached.
        queueMove(childLists.get(parent), child);
        return;
      }
      applyMoves();
    } else {
      call("append", parent, child);
    }
    moved(child, parent);
  }

  // Only this worker can edit the page during its lifetime. A failed turn
  // discards the heap, and navigation starts a new one.
  const selectors = new Map(), textValues = new Map();
  function invalidateReads() {
    if (selectors.size) selectors.clear();
    if (textValues.size) textValues.clear();
  }
  function rememberText(node, value) {
    if (value.length <= 1024 && textValues.size < 64) textValues.set(node, value);
    return value;
  }
  let metadata = new WeakMap();
  function properties(node) {
    if (!metadata.has(node)) metadata.set(node, new Map());
    return metadata.get(node);
  }
  let parents = new WeakMap(), childLists = new WeakMap(), connected = new WeakMap();
  function parentOf(node) {
    if (!parents.has(node)) {
      const id = call("parent", node);
      parents.set(node, id ? element(id) : null);
    }
    return parents.get(node);
  }
  function newNode(node) {
    parents.set(node, null);
    childLists.set(node, []);
    connected.set(node, false);
    return node;
  }
  function resetTree() {
    invalidateReads();
    parents = new WeakMap();
    childLists = new WeakMap();
    connected = new WeakMap();
  }
  // At most one contiguous run can be pending within the current 32-child
  // append request. A local read can finish the run without host traffic.
  let moves = null;
  function applyMoves() {
    if (!moves) return;
    const {list, start, count} = moves;
    moves = null;
    if (start + count !== list.length) list.push(...list.splice(start, count));
  }
  function queueMove(list, child) {
    if (!list) return;
    if (moves && moves.list === list && list[moves.start + moves.count] === child) {
      moves.count++;
      return;
    }
    applyMoves();
    moves = {list, start: list.indexOf(child), count: 1};
  }
  function knownChildren(node) {
    const list = childLists.get(node);
    if (moves && list === moves.list) applyMoves();
    return list;
  }
  function loadChildren(root) {
    const [complete, rows] = call("child-tree", root);
    if (!complete) {
      const children = rows.map(([id, text]) => element(id, text));
      for (const child of children) parents.set(child, root);
      childLists.set(root, children);
      return;
    }
    // Every descendant is present, including text. A parent index refers
    // to the root or an earlier row, independently of stable handle order.
    const nodes = [root];
    childLists.set(root, []);
    for (const [id, index, tag] of rows) {
      const parent = nodes[index], child = element(id, !tag);
      nodes.push(child);
      childLists.get(parent).push(child);
      parents.set(child, parent);
      childLists.set(child, []);
      if (tag) properties(child).set(null, tag.toLowerCase());
    }
  }
  function moved(child, parent, before = null) {
    if (child === before) return;
    // Every cached list has a matching back link for each child.
    const oldParent = parents.get(child);
    const previous = childLists.get(oldParent);
    if (previous) previous.splice(previous.indexOf(child), 1);
    parents.set(child, parent);
    const next = childLists.get(parent);
    if (next === null) childLists.delete(parent);
    if (next) {
      if (before) next.splice(next.indexOf(before), 0, child);
      else next.push(child);
    }
    // Only a change of parent can cross the document boundary.
    if (oldParent !== parent) connected = new WeakMap();
  }
  function replacedContent(node, value) {
    // The supported selectors depend on elements and attributes only.
    // Keep hits when an edit is known to replace just text nodes.
    textValues.clear();
    if (texts.has(node)) return;
    const old = childLists.get(node);
    if (old === null || (old && old.every(child => texts.has(child)))) {
      for (const child of old ?? []) {
        parents.delete(child);
        connected.delete(child);
        childLists.delete(child);
      }
    } else {
      // Descendants retired by textContent must fail on their next host read.
      resetTree();
      metadata = new WeakMap();
    }
    // null means a single, unobserved text child. Fetch its actual handle
    // only if a caller asks for the children before the next replacement.
    childLists.set(node, value ? null : []);
  }
  const listeners = new WeakMap();
  const state = new WeakMap();
  const htmlNS = "http://www.w3.org/1999/xhtml";

  class Event {
    constructor(type, options = {}) {
      this.type = String(type);
      this.bubbles = Boolean(options.bubbles);
      this.cancelable = Boolean(options.cancelable);
      state.set(this, {target: null, current: null, phase: 0, canceled: false});
    }
    get target() { return state.get(this).target; }
    get currentTarget() { return state.get(this).current; }
    get eventPhase() { return state.get(this).phase; }
    get defaultPrevented() { return state.get(this).canceled; }
    preventDefault() { if (this.cancelable) state.get(this).canceled = true; }
    stopPropagation() { state.get(this).stop = true; }
    stopImmediatePropagation() {
      this.stopPropagation();
      state.get(this).immediate = true;
    }
  }
  for (const [name, value] of Object.entries({NONE: 0, CAPTURING_PHASE: 1, AT_TARGET: 2, BUBBLING_PHASE: 3})) {
    Object.defineProperty(Event, name, {value});
    Object.defineProperty(Event.prototype, name, {value});
  }
  class CustomEvent extends Event {
    constructor(type, options = {}) {
      super(type, options);
      this.detail = options.detail ?? null;
    }
  }

  const capture = options => options === true || Boolean(options?.capture);
  function invoke(target, event, data, capturing) {
    data.current = target;
    data.phase = target === data.target ? 2 : capturing ? 1 : 3;
    const entries = listeners.get(target)?.get(event.type)?.[Number(capturing)];
    if (!entries) return;
    // Snapshot the current phase. Removed callbacks stay removed during dispatch.
    for (const [fn, entry] of [...entries]) {
      if (entries.get(fn) !== entry) continue;
      if (entry.once) entries.delete(fn);
      fn.call(target, event);
      if (data.immediate) break;
    }
  }

  class EventTarget {
    addEventListener(type, fn, options = {}) {
      if (fn == null) return;
      if (typeof fn !== "function") throw new TypeError("expected a listener function");
      if (!listeners.has(this)) listeners.set(this, new Map());
      const list = listeners.get(this);
      const name = String(type);
      if (!list.has(name)) list.set(name, [new Map(), new Map()]);
      const entries = list.get(name)[Number(capture(options))];
      if (!entries.has(fn)) entries.set(fn, {once: Boolean(options?.once)});
    }
    removeEventListener(type, fn, options = {}) {
      listeners.get(this)?.get(String(type))?.[Number(capture(options))].delete(fn);
    }
    dispatchEvent(event) {
      const data = state.get(event);
      if (!data || data.current) throw new TypeError("invalid or active event");
      data.target = this;
      data.stop = data.immediate = false;
      const path = [this];
      if (handles.has(this)) {
        for (let node = parentOf(this); node; node = parentOf(node)) path.push(node);
        if (this.isConnected) path.push(document);
      }
      if (path.at(-1) === document) path.push(globalThis);
      try {
        for (let i = path.length - 1; i >= 0 && !data.stop; i--) {
          invoke(path[i], event, data, true);
        }
        for (let i = 0; i < path.length && !data.stop && (i === 0 || event.bubbles); i++) {
          invoke(path[i], event, data, false);
        }
      } finally {
        data.current = null;
        data.phase = 0;
      }
      return !data.canceled;
    }
  }
  for (const type of ["click", "input", "change"]) {
    const handlers = new WeakMap();
    Object.defineProperty(EventTarget.prototype, "on" + type, {
      get() { return handlers.get(this)?.fn ?? null; },
      set(fn) {
        const previous = handlers.get(this);
        if (typeof fn !== "function") {
          if (previous) this.removeEventListener(type, previous.listener);
          handlers.delete(this);
        } else if (previous) {
          previous.fn = fn;
        } else {
          const entry = {fn, listener: event => {
            if (entry.fn.call(this, event) === false) event.preventDefault();
          }};
          handlers.set(this, entry);
          this.addEventListener(type, entry.listener);
        }
      },
    });
  }
  function click(target) {
    return target.dispatchEvent(new Event("click", {bubbles: true, cancelable: true}));
  }
  const classLists = new WeakMap();
  const space = /[\t\n\f\r ]/;
  function validToken(value) {
    const token = String(value);
    if (!token || space.test(token)) {
      const error = new Error("Expected a nonempty class token without ASCII whitespace");
      error.name = token ? "InvalidCharacterError" : "SyntaxError";
      throw error;
    }
    return token;
  }

  // Always read through the element so saved lists observe later DOM edits.
  class DOMTokenList {
    constructor(owner) {
      Object.defineProperty(this, "owner", {value: owner});
    }
    get value() { return this.owner.className; }
    set value(value) { this.owner.className = value; }
    toString() { return this.value; }
    tokens() { return [...new Set(this.value.split(space).filter(Boolean))]; }
    get length() { return this.tokens().length; }
    item(index) { return this.tokens()[index >>> 0] ?? null; }
    contains(token) { return this.tokens().includes(String(token)); }
    add(...values) {
      const extra = values.map(validToken);
      this.store([...new Set([...this.tokens(), ...extra])]);
    }
    remove(...values) {
      const remove = new Set(values.map(validToken));
      this.store(this.tokens().filter(token => !remove.has(token)));
    }
    store(tokens) {
      const next = tokens.join(" ");
      if (this.value !== next) this.value = next;
    }
    toggle(value, force) {
      const token = validToken(value);
      const tokens = this.tokens();
      const present = tokens.includes(token);
      const wanted = force === undefined ? !present : Boolean(force);
      if (wanted !== present) this.store(wanted ? [...tokens, token] : tokens.filter(t => t !== token));
      return wanted;
    }
    replace(oldValue, newValue) {
      const old = validToken(oldValue), next = validToken(newValue);
      const tokens = this.tokens();
      if (!tokens.includes(old)) return false;
      this.store([...new Set(tokens.map(t => t === old ? next : t))]);
      return true;
    }
    entries() { return this.tokens().entries(); }
    keys() { return this.tokens().keys(); }
    values() { return this.tokens().values(); }
    [Symbol.iterator]() { return this.values(); }
    forEach(fn, thisArg) {
      this.tokens().forEach((token, i) => fn.call(thisArg, token, i, this));
    }
  }
  Object.freeze(DOMTokenList.prototype);
  function classList(owner) {
    if (!classLists.has(owner)) {
      classLists.set(owner, new Proxy(Object.freeze(new DOMTokenList(owner)), {
        get(list, key, receiver) {
          if (typeof key === "string" && /^(0|[1-9][0-9]*)$/.test(key)) return list.tokens()[key];
          return Reflect.get(list, key, receiver);
        }
      }));
    }
    return classLists.get(owner);
  }

  const factory = {};
  class Node extends EventTarget {
    constructor(token, handle) {
      super();
      if (token !== factory) throw new TypeError("Illegal constructor");
      handles.set(this, handle);
    }
    appendChild(child) {
      if (!handles.has(child)) throw new TypeError("expected an element");
      append(this, child);
      return child;
    }
    insertBefore(child, reference) {
      if (reference === null) return this.appendChild(child);
      if (!handles.has(child) || !handles.has(reference)) throw new TypeError("expected nodes");
      call("insert", this, child, reference);
      invalidateReads();
      moved(child, this, reference);
      return child;
    }
    removeChild(child) {
      if (!handles.has(child)) throw new TypeError("expected a node");
      if (parents.get(child) === this && handles.get(child) > 0 && handles.get(this) > 0) {
        queueEdit(this, child, true);
      } else {
        call("remove", this, child);
      }
      invalidateReads();
      moved(child, null);
      return child;
    }
    remove() { this.parentElement?.removeChild(this); }
    replaceWith(child) {
      if (arguments.length !== 1 || !handles.has(child)) throw new TypeError("expected one element");
      call("replace", this, child);
      resetTree();
    }
    get isConnected() {
      if (!connected.has(this)) connected.set(this, call("connected", this));
      return connected.get(this);
    }
    get parentElement() { return parentOf(this); }
    get textContent() {
      if (textValues.has(this)) return textValues.get(this);
      return rememberText(this, call("text", this));
    }
    set textContent(value) {
      const text = String(value ?? "");
      // Initial nonempty content on an unparented, empty element is exactly
      // one new text child. Replacements still retire old handles in Rattle.
      if (handles.get(this) < 0 && !texts.has(this) && parents.get(this) === null &&
          childLists.get(this)?.length === 0 && text.length && text.length <= 4096 &&
          pending.length <= 7 && !["script", "style", "base"].includes(properties(this).get(null))) {
        append(this, create(text, true));
        return;
      }
      call("set-text", this, text);
      replacedContent(this, text);
    }
    get ownerDocument() { return document; }
    get parentNode() { return this.parentElement ?? (this.isConnected ? document : null); }
    get childNodes() {
      // The public snapshot limit also applies to a locally assembled list.
      // Single-node navigation can use the existing links without copying it.
      const known = knownChildren(this);
      if (!known || known.length > 1024) loadChildren(this);
      return childLists.get(this).slice();
    }
    hasChildNodes() { return this.firstChild !== null; }
    get firstChild() { return (knownChildren(this) ?? this.childNodes)[0] ?? null; }
    get lastChild() { return (knownChildren(this) ?? this.childNodes).at(-1) ?? null; }
    // A slot is only a hint. A move, removal, replacement, or cache reset
    // can change it. Check the current list before following either link.
    #slot = -1;
    #sibling(offset) {
      const parent = this.parentElement;
      if (!parent) return null;
      const siblings = knownChildren(parent) ?? parent.childNodes;
      if (this.#slot < 0 || siblings[this.#slot] !== this) {
        // A renderer can ask for the next sibling after every append.
        // Resolve either boundary directly as the list grows.
        if (siblings[0] === this) this.#slot = 0;
        else if (siblings[siblings.length - 1] === this) this.#slot = siblings.length - 1;
        else {
          for (let i = 0; i < siblings.length; i++) siblings[i].#slot = i;
        }
      }
      return siblings[this.#slot + offset] ?? null;
    }
    get nextSibling() { return this.#sibling(1); }
    get previousSibling() { return this.#sibling(-1); }
    contains(other) {
      for (let node = other; node; node = node.parentNode) {
        if (node === this) return true;
      }
      return false;
    }
  }
  class Text extends Node {
    constructor(token, handle) {
      super(token, handle);
      texts.add(this);
    }
    get nodeType() { return 3; }
    get nodeName() { return "#text"; }
    get data() { return this.textContent; }
    set data(value) { this.textContent = value; }
    get nodeValue() { return this.data; }
    set nodeValue(value) { this.data = value; }
    get length() { return this.data.length; }
  }
  class Element extends Node {
    get nodeType() { return 1; }
    get nodeValue() { return null; }
    get firstElementChild() {
      const id = call("first-element", this);
      return id ? element(id) : null;
    }
    get nextElementSibling() {
      const id = call("next-element", this);
      return id ? element(id) : null;
    }
    get localName() {
      const props = properties(this);
      if (!props.has(null)) props.set(null, call("tag", this).toLowerCase());
      return props.get(null);
    }
    get tagName() { return this.localName.toUpperCase(); }
    get nodeName() { return this.tagName; }
    getAttribute(name) {
      const key = String(name).toLowerCase();
      const props = properties(this);
      if (props.has(key)) return props.get(key);
      const value = call("attr", this, key);
      // Bound retained values and cache misses as well as hits.
      if (props.size < 16 && (value === null || value.length <= 1024)) props.set(key, value);
      return value;
    }
    setAttribute(name, value) {
      const key = String(name).toLowerCase();
      call("set-attr", this, key, String(value));
      selectors.clear();
      metadata.get(this)?.delete(key);
    }
    hasAttribute(name) { return this.getAttribute(name) !== null; }
    removeAttribute(name) {
      const key = String(name).toLowerCase();
      call("remove-attr", this, key);
      selectors.clear();
      metadata.get(this)?.delete(key);
    }
    get id() { return this.getAttribute("id") ?? ""; }
    set id(value) { this.setAttribute("id", value); }
    get classList() { return classList(this); }
    set classList(value) { this.className = value; }
    get className() { return this.getAttribute("class") ?? ""; }
    set className(value) { this.setAttribute("class", value); }
    click() { click(this); }
  }
  // Parsed controls follow their value attribute until the first script edit.
  // Local edits belong to this page heap and do not change serialized markup.
  const inputValues = new WeakMap();
  function inputText(value) {
    return String(value).replace(/[\r\n]/g, "");
  }
  class HTMLElement extends Element {
    get value() {
      if (this.localName !== "input") return undefined;
      return inputValues.get(this) ?? inputText(this.getAttribute("value") ?? "");
    }
    set value(value) {
      if (this.localName === "input") inputValues.set(this, inputText(value === null ? "" : value));
      else Object.defineProperty(this, "value", {value, writable: true, enumerable: true, configurable: true});
    }
    get namespaceURI() { return htmlNS; }
    get style() { return emptyStyle; }
  }
  // The worker has no CSS engine or supported style properties.
  const emptyStyle = Object.freeze({});
  class SVGElement extends Element {}
  class HTMLIFrameElement extends HTMLElement {
    static [Symbol.hasInstance](value) {
      return value instanceof HTMLElement && value.localName === "iframe";
    }
  }
  Object.freeze(HTMLElement.prototype);
  Object.freeze(EventTarget.prototype);
  Object.freeze(Node.prototype);
  Object.freeze(Text.prototype);
  Object.freeze(Element.prototype);
  function element(id, text = false) {
    if (!elements.has(id)) elements.set(id, text ? new Text(factory, id) : new HTMLElement(factory, id));
    return elements.get(id);
  }
  function find(css, all = false) {
    const selector = String(css);
    flush();
    const hit = selectors.get(selector);
    // A text-only edit can leave the selector valid but its short values
    // stale. Refresh a previously batched group on the next full read.
    let ids = hit?.ids;
    if (!hit || (all && hit.batched && !textValues.has(element(ids[0])))) {
      const [matches, values] = all ? request(["lookup-text", selector]) : [request(["lookup", selector]), []];
      ids = matches;
      if (selector.length <= 256 && ids.length <= 32 && (hit || selectors.size < 32)) {
        selectors.set(selector, {ids, batched: values.length > 0});
      }
      for (let i = 0; i < values.length; i++) rememberText(element(ids[i]), values[i]);
    }
    // Never expose the cached array. Resolve stable handles to existing wrappers.
    return ids.map(id => element(id));
  }
  const document = Object.assign(new EventTarget(), {
    nodeType: 9, nodeName: "#document", defaultView: globalThis,
    createTextNode(value) { return create(String(value), true); },
    createElementNS(namespace, name) {
      if (namespace !== htmlNS) throw new TypeError("unsupported namespace");
      return this.createElement(name);
    },
    createElement(name) {
      const tag = String(name).toLowerCase();
      if (!/^[a-z][a-z0-9-]{0,127}$/.test(tag)) throw new TypeError("invalid element name");
      const node = create(tag, false);
      properties(node).set(null, tag);
      return node;
    },
    querySelector(css) { return find(css)[0] ?? null; },
    querySelectorAll(css) { return find(css, true); },
    getElementById(id) {
      if (!/^[\w-]+$/.test(String(id))) throw new TypeError("unsupported id");
      return find("#" + id)[0] ?? null;
    }
  });
  Object.defineProperties(document, {
    documentElement: {get: () => document.querySelector("html")},
    body: {get: () => document.querySelector("body")},
    activeElement: {get: () => document.body},
  });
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
    window: globalThis, self: globalThis, Node, Element, Text, HTMLElement, SVGElement, HTMLIFrameElement,
    Event, CustomEvent, EventTarget, DOMTokenList,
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
    if (kind === "B") return flush();
    if (kind === "F") {
      flush();
      return networkTask();
    }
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
