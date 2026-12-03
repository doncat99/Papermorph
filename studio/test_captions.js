const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');

test('caption bridge reports real cues and accepts commands only from Studio', () => {
  let listener, tick, message;
  let pressed = 'false';
  const parent = {postMessage: data => { message = data; }};
  const context = {
    URL, parent,
    window: {parent, addEventListener: (_, fn) => { listener = fn; }},
    document: {URL:'http://127.0.0.1:8768/generated/book/ch01/', getElementById: () => ({getAttribute: () => pressed})},
    ENGINE: {P:{i:0}, setCaptions: (enabled, save) => { assert.equal(save, false); pressed = String(enabled); }},
    TIMINGS: {first:{cues:[[0, 'Hello']]}, second:{cues:[]}},
    BEATS: [{id:'first'}, {id:'second'}],
    setInterval: fn => { tick = fn; }
  };
  runInNewContext(readFileSync(__dirname + '/caption-bridge.js', 'utf8'), context);
  assert.equal(message.available, true);
  assert.equal(message.current, true);
  const command = {source:parent, origin:'http://127.0.0.1:8768', data:{type:'studio:set-captions', enabled:true}};
  listener({...command, source:{}});
  assert.equal(pressed, 'false');
  listener({...command, origin:'https://other.example'});
  assert.equal(pressed, 'false');
  listener(command);
  assert.equal(message.enabled, true);
  context.ENGINE.P.i = 1; tick();
  assert.equal(message.current, false);
  assert.equal(message.available, true);
  context.TIMINGS = {}; tick();
  assert.equal(message.available, false);
  delete context.ENGINE; tick();
  assert.equal(message.supported, false);
});
