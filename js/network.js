// Installed by the host only in --js-network mode. No native socket APIs.
((bridge) => {
  "use strict";
  const {parse, stringify} = JSON;
  const pending = [];
  class Response {
    #body;
    constructor(reply) {
      this.status = reply.status;
      this.ok = reply.status >= 200 && reply.status < 300;
      this.url = reply.url;
      this.redirected = reply.redirects > 0;
      this.headers = Object.freeze({
        get: key => String(key).toLowerCase() === "content-type" ? reply.media : null
      });
      this.#body = reply.body;
      Object.freeze(this);
    }
    get bodyUsed() { return this.#body === null; }
    async text() {
      if (this.bodyUsed) throw new TypeError("response body already used");
      const text = this.#body;
      this.#body = null;
      return text;
    }
    async json() { return parse(await this.text()); }
  }
  function validate(input, init) {
    if (input instanceof Request) input = input.url;
    if (typeof input !== "string" || !init || typeof init !== "object" ||
        Object.keys(init).some(k => !["method", "mode", "credentials", "redirect"].includes(k)) ||
        String(init.method ?? "GET").toUpperCase() !== "GET" ||
        (init.mode ?? "same-origin") !== "same-origin" ||
        (init.credentials ?? "omit") !== "omit" || (init.redirect ?? "follow") !== "follow") {
      throw new TypeError("only same-origin GET without credentials is supported");
    }
    if (input.length > 8192) throw new TypeError("fetch limit exceeded");
    return input;
  }
  class Request {
    constructor(input, init = {}) {
      const ref = validate(input, init);
      const reply = parse(bridge(stringify(["resolve-url", ref])));
      if (reply.error) throw new TypeError(reply.error);
      this.url = reply.url;
      this.method = "GET";
      this.mode = "same-origin";
      this.credentials = "omit";
      this.redirect = "follow";
      this.body = null;
      this.bodyUsed = false;
      Object.freeze(this);
    }
    clone() { return new Request(this); }
  }
  function fetch(input, init = {}) {
    return new Promise((resolve, reject) => {
      const ref = validate(input, init);
      if (pending.length >= 8) throw new TypeError("fetch limit exceeded");
      pending.push({input: ref, resolve, reject});
    });
  }
  Object.assign(globalThis, {fetch, Request, Response});
  globalThis.__networkTask = () => {
    if (!pending.length) return false;
    const {input, resolve, reject} = pending.shift();
    const reply = parse(bridge(stringify(["fetch", input])));
    if (reply.error) reject(new TypeError(reply.error));
    else resolve(new Response(reply));
    return true;
  };
})(globalThis.__certus);
