'use strict';
const http=require('node:http'),fs=require('node:fs'),crypto=require('node:crypto');
const [host,portText,directory,clipPath]=process.argv.slice(2);
if(!host || !/^\d+$/.test(portText||'') || !directory || !clipPath) throw Error('HOST PORT NEW_DIRECTORY ORIGINAL_MP4 required');
const clip=fs.readFileSync(clipPath);
const clipSHA=crypto.createHash('sha256').update(clip).digest('hex');
if(clipSHA!=='7e86aba09a5b7574be53d0bce14f99d166b3e5f3747564bc6d54adbb0c442fb1') throw Error('Original MP4 mismatch');
const prefix='/'+crypto.randomBytes(16).toString('hex');
const page=Buffer.from(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>River native H.264 check</title><style>body{font:18px system-ui;margin:16px;background:#181818;color:white}video{width:100%;background:black}</style><h1>River native video</h1><video id="clip" muted playsinline loop preload="none"></video><pre id="state">Waiting for capture</pre><script>
const prefix=${JSON.stringify(prefix)},clip=document.querySelector('#clip'),state=document.querySelector('#state');
let samples=0,started=false,timer;
function report(event){const data={event,time:clip.currentTime,ready:clip.readyState,width:clip.videoWidth,height:clip.videoHeight,error:clip.error?.code||0,message:clip.error?.message||'',frames:clip.getVideoPlaybackQuality?.().totalVideoFrames||0};state.textContent=JSON.stringify(data,null,2);fetch(prefix+'/status?'+new URLSearchParams(data),{cache:'no-store'}).catch(()=>{});}
for(const event of ['loadedmetadata','loadeddata','playing','waiting','error','stalled'])clip.addEventListener(event,()=>report(event));
async function gate(){try{const r=await fetch(prefix+'/gate',{cache:'no-store'}),s=await r.json();if(s.armed&&!started){started=true;clip.src=prefix+'/clip.mp4';clip.muted=true;clip.play().catch(e=>report(e.name));timer=setInterval(()=>{report('sample');if(++samples>=24){clearInterval(timer);clip.pause();report('stopped');}},500);return;}}catch(e){}if(!started)setTimeout(gate,150);}
fetch(prefix+'/dom-ready',{cache:'no-store'}).then(gate).catch(()=>{});
</script>`);
const manifest={host,port:Number(portText),prefix,pagePath:prefix+'/page',bytes:page.length,sha256:crypto.createHash('sha256').update(page).digest('hex'),clipSHA,startupBudgetSeconds:40,captureBudgetSeconds:18};
fs.mkdirSync(directory,{recursive:false,mode:0o700});
fs.writeFileSync(directory+'/manifest.json',JSON.stringify(manifest,null,2),{mode:0o600});
fs.writeFileSync(directory+'/page.html',page,{mode:0o600});
let domReady=false,armed=false;
const server=http.createServer((req,res)=>{
 const url=new URL(req.url,'http://river.test'),route=url.pathname.slice(prefix.length);
 const valid=url.pathname.startsWith(prefix+'/');
 const agent=req.headers['user-agent']||'';
 function log(type,status,extra={}){console.log(JSON.stringify({event:'request',type,status,agent,time:new Date().toISOString(),...extra}));}
 function reply(type,status,body,contentType='text/plain'){log(type,status);const bytes=Buffer.from(body);res.writeHead(status,{'Content-Type':contentType,'Content-Length':bytes.length,'Cache-Control':'no-store','Connection':'close'});res.end(bytes);}
 if(!valid)return reply('unknown',404,'unavailable');
 if(req.method==='GET' && route==='/page')return reply('page',200,page,'text/html; charset=utf-8');
 if(req.method==='GET' && route==='/dom-ready'){if(agent.includes('AppleWebKit'))domReady=true;return reply('dom-ready',200,'ready');}
 if(req.method==='GET' && route==='/gate')return reply('gate',200,JSON.stringify({armed}),'application/json');
 if(req.method==='POST' && route==='/arm'){if(!domReady)return reply('arm',409,'DOM not ready');armed=true;return reply('arm',200,'armed');}
 if(req.method==='GET' && route==='/status'){log('media',200,Object.fromEntries(url.searchParams));res.writeHead(204,{'Connection':'close'}).end();return;}
 if(req.method==='GET' && route==='/clip.mp4'){
   if(!armed)return reply('clip',409,'capture not armed');
   const match=req.headers.range?.match(/^bytes=(\d+)-(\d*)$/);
   if(req.headers.range && !match)return reply('clip',416,'invalid range');
   const first=match?Number(match[1]):0,last=match?.[2]?Math.min(Number(match[2]),clip.length-1):clip.length-1;
   if(first>last)return reply('clip',416,'invalid range');
   const headers={'Content-Type':'video/mp4','Accept-Ranges':'bytes','Cache-Control':'no-store','Content-Length':last-first+1,'Connection':'close'};
   if(match)headers['Content-Range']=`bytes ${first}-${last}/${clip.length}`;
   log('clip',match?206:200,{range:req.headers.range||''});res.writeHead(match?206:200,headers);res.end(clip.subarray(first,last+1));return;
 }
 return reply('unknown',404,'unavailable');
});
server.listen(Number(portText),host,()=>console.log(JSON.stringify({event:'ready',...manifest})));
setTimeout(()=>server.close(()=>process.exit(0)),90000).unref();
