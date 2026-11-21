'use strict';
// Deliberately contains no media. A Safari DOM beacon is independent of CLI fetch.
const http = require('node:http');
const crypto = require('node:crypto');
const fs = require('node:fs');
const [host, portText, directory] = process.argv.slice(2);
if (!host || !/^\d+$/.test(portText || '') || !directory) throw Error('HOST PORT NEW_DIRECTORY required');
const nonce = crypto.randomBytes(16).toString('hex');
const pagePath = `/${nonce}/page`;
const beaconPath = `/${nonce}/dom-ready`;
const page = Buffer.from(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>River connection check</title><style>body{background:#181818;color:white;font:22px system-ui;margin:20px}</style><h1>River connection check</h1><p id="state">Page loaded</p><script>
fetch(${JSON.stringify(beaconPath)},{cache:'no-store'}).then(r=>{document.querySelector('#state').textContent=r.ok?'Safari connection verified':'Connection check failed';}).catch(()=>{document.querySelector('#state').textContent='Connection check failed';});
</script>`);
const manifest = {host,port:Number(portText),pagePath,beaconPath,bytes:page.length,sha256:crypto.createHash('sha256').update(page).digest('hex'),mediaEnabled:false};
fs.mkdirSync(directory, {recursive:false,mode:0o700});
fs.writeFileSync(`${directory}/page.html`,page,{mode:0o600});
fs.writeFileSync(`${directory}/manifest.json`,JSON.stringify(manifest,null,2),{mode:0o600});
const server=http.createServer((req,res)=>{
  const type=req.url===pagePath?'page':req.url===beaconPath?'dom-ready':'unknown';
  const status=req.method==='GET' && type!=='unknown'?200:404;
  console.log(JSON.stringify({event:'request',method:req.method,path:req.url,type,status,agent:req.headers['user-agent']||'',time:new Date().toISOString()}));
  const body=status===200 && type==='page'?page:Buffer.from(status===200?'verified':'unavailable');
  res.writeHead(status,{'Content-Type':type==='page'?'text/html; charset=utf-8':'text/plain','Content-Length':body.length,'Cache-Control':'no-store','Connection':'close'});
  res.end(body);
});
server.listen(Number(portText),host,()=>console.log(JSON.stringify({event:'ready',...manifest})));
// Every device slot must also terminate its own server during cleanup.
setTimeout(()=>server.close(()=>process.exit(0)),60000).unref();
