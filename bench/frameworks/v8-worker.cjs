// Trusted, synchronous benchmark fixtures only. A Node vm context is not a
// security boundary. Never wire this adapter into a browsing session.
const fs = require('node:fs');
const vm = require('node:vm');
const {isPromise} = require('node:util').types;
const limit = 1024 * 1024;

function read(n) {
  const data = Buffer.allocUnsafe(n);
  for (let i = 0; i < n;) {
    const count = fs.readSync(0, data, i, n - i);
    if (!count) throw Error('missing frame data');
    i += count;
  }
  return data;
}

function receive() {
  const header = read(5);
  const length = header.readUInt32BE(1);
  if (length > limit) throw Error('oversized frame');
  return [String.fromCharCode(header[0]), read(length).toString()];
}

function send(type, value = '') {
  const length = Buffer.byteLength(value);
  if (length > limit) throw Error('oversized frame');
  const frame = Buffer.allocUnsafe(length + 5);
  frame[0] = type.charCodeAt(0);
  frame.writeUInt32BE(length, 1);
  frame.write(value, 5);
  for (let i = 0; i < frame.length;) {
    const count = fs.writeSync(1, frame, i, frame.length - i);
    if (!count) throw Error('short frame write');
    i += count;
  }
}

function bridge(request) {
  send('Q', request);
  const [kind, reply] = receive();
  if (kind !== 'R') throw Error('expected DOM reply');
  return reply;
}

function run() {
  const context = vm.createContext({__certus: bridge}, {microtaskMode: 'afterEvaluate'});
  const evaluate = source => vm.runInContext(source, context, {filename: 'certus.js'});
  const [kind, bootstrap] = receive();
  if (kind !== 'B') throw Error('expected offline DOM bootstrap');
  const drive = evaluate(bootstrap);
  if (typeof drive !== 'function') throw Error('missing DOM driver');
  send('N');
  for (;;) {
    const [action, source] = receive();
    if (action === 'X') return;
    if (action !== 'L') throw Error('expected synchronous evaluation');
    const value = evaluate(source);
    if (isPromise(value)) throw Error('unsupported Promise result');
    const json = JSON.stringify(value) ?? 'null';
    if (Buffer.byteLength(json) > 65536) throw Error('JavaScript result exceeds 64 KiB');
    drive('B');
    send('D', json);
  }
}

try {
  run();
} catch (error) {
  send('E', String(error).slice(0, 512));
  process.exitCode = 1;
}
