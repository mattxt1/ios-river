const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const H264bsd = require('./h264bsd_wasm.js');
const H264bsdDecoder = require('./h264bsd_decoder.js');

const events = [];
const scheduled = [];
const frame = new Uint8ClampedArray(320*192*4);
const canvas = {getContext: () => ({
    createImageData: (w,h) => {
        assert.equal(w*h*4, frame.length);
        return {data: frame};
    },
    putImageData: (image,x,y) => { assert.equal(image.data,frame); assert.equal(x+0,0); assert.equal(y+0,0); },
})};
const bytes = fs.readFileSync(path.join(__dirname,'clip.h264'));
async function test() {
    const module = await H264bsd({wasmBinary: fs.readFileSync(path.join(__dirname,'h264bsd_wasm.wasm'))});
    const text = {};
    vm.runInNewContext(fs.readFileSync(path.join(__dirname,'software.js'),'utf8'), {
        H264bsd: async () => module, H264bsdDecoder, URLSearchParams,
        document: {querySelector: name => name === 'canvas' ? canvas : text},
        requestAnimationFrame: callback => scheduled.push(callback),
        fetch: async url => {
            if (url.startsWith('/status?')) {
                events.push(Object.fromEntries(new URLSearchParams(url.split('?')[1])));
                return {ok: true};
            }
            return {ok: true, arrayBuffer: async () => new Uint8Array(bytes)};
        },
    });
    await new Promise(setImmediate);
    for (let tick=0; tick<1400 && scheduled.length; ++tick) scheduled.shift()(tick * (1000/60));
    assert.equal(events.filter(entry => entry.event === 'cpu-error').length,0,JSON.stringify(events));
    assert.equal(events.filter(entry => entry.event === 'cpu-complete').length,4);
    const hashes = events.filter(entry => entry.loop === '0').map(entry => entry.hash);
    assert.equal(new Set(hashes).size, 5);
    console.log('First-loop sampled pixel hashes', ...hashes);
    assert.equal(text.textContent,'Software playback complete');
    console.log('Four 96-frame runs, distinct decoded pixel hashes, and clean end of stream passed');
}
test().catch(error => { console.error(error); process.exitCode = 1; });
