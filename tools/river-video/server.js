const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');

const types = {
  html:'text/html', js:'text/javascript', wasm:'application/wasm',
  h264:'application/octet-stream', md:'text/plain'
};
const files = Object.assign(Object.create(null), {
  '/': {data:fs.readFileSync(path.join(__dirname,'index.html')), type:'text/html'},
  '/clip.mp4': {data:fs.readFileSync(path.join(__dirname,'clip.mp4')), type:'video/mp4'}
});
for (const name of ['software.html','software.js','clip.h264','h264bsd_wasm.js',
                    'h264bsd_wasm.wasm','h264bsd_decoder.js','h264bsd-LICENSE.md']) {
  files['/'+name] = {data:fs.readFileSync(path.join(__dirname,name)), type:types[name.split('.').at(-1)]};
}
const host = process.env.RIVER_VIDEO_BIND || '192.168.7.1';
const port = Number(process.env.RIVER_VIDEO_PORT || 8765);
if (!['192.168.7.1', '127.0.0.1'].includes(host)) throw new Error('Use the River USB link or loopback');

http.createServer((req,res) => {
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    res.writeHead(405, {Allow:'GET, HEAD'}).end();
    return;
  }
  const url = new URL(req.url, 'http://river.test');
  if (url.pathname === '/status') {
    console.log(JSON.stringify(Object.fromEntries(url.searchParams)));
    res.writeHead(204).end();
    return;
  }
  const file = files[url.pathname];
  if (!file) { res.writeHead(404).end(); return; }
  const size = file.data.length;
  const headers = {'Content-Type': file.type, 'Accept-Ranges':'bytes', 'Cache-Control':'no-store'};
  const range = req.headers.range;
  const parts = range?.match(/^bytes=(\d+)-(\d*)$/);
  console.log(req.method, url.pathname, range ?? '');
  if (range && !parts) { res.writeHead(416, {'Content-Range': 'bytes */'+size}).end(); return; }
  const first = parts ? Number(parts[1]) : 0;
  const last = parts?.[2] ? Math.min(Number(parts[2]),size-1) : size-1;
  if (first > last) { res.writeHead(416, {'Content-Range': 'bytes */'+size}).end(); return; }
  if (parts) headers['Content-Range'] = `bytes ${first}-${last}/${size}`;
  headers['Content-Length'] = last-first+1;
  res.writeHead(parts ? 206 : 200, headers);
  res.end(req.method === 'HEAD' ? undefined : file.data.subarray(first,last+1));
}).listen(port, host, () => console.log(`Serving River test at http://${host}:${port}/`));
