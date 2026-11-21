'use strict';
const http=require('node:http'),fs=require('node:fs'),crypto=require('node:crypto');
const [host,directory,clipPath]=process.argv.slice(2);
if(!host||!directory||!clipPath)throw Error('HOST NEW_DIRECTORY ORIGINAL_MP4 required');
const clip=fs.readFileSync(clipPath),sha256=crypto.createHash('sha256').update(clip).digest('hex');
if(sha256!=='7e86aba09a5b7574be53d0bce14f99d166b3e5f3747564bc6d54adbb0c442fb1')throw Error('Original MP4 mismatch');
const path='/'+crypto.randomBytes(16).toString('hex')+'/clip.mp4';
const manifest={host,port:8772,path,url:`http://${host}:8772${path}`,bytes:clip.length,sha256};
fs.mkdirSync(directory,{recursive:false,mode:0o700});fs.writeFileSync(directory+'/manifest.json',JSON.stringify(manifest,null,2),{mode:0o600});
const server=http.createServer((req,res)=>{
 let status=404,first=0,last=clip.length-1;
 if(req.url===path && ['GET','HEAD'].includes(req.method)) {
   status=200;const range=req.headers.range?.match(/^bytes=(\d+)-(\d*)$/);
   if(req.headers.range && !range)status=416;
   if(range){status=206;first=Number(range[1]);if(range[2])last=Math.min(Number(range[2]),last);if(first>last)status=416;}
 }
 console.log(JSON.stringify({event:'request',time:new Date().toISOString(),method:req.method,path:req.url,status,range:req.headers.range||'',agent:req.headers['user-agent']||''}));
 if(status!==200 && status!==206){res.writeHead(status,{'Connection':'close'}).end();return;}
 const headers={'Content-Type':'video/mp4','Content-Length':last-first+1,'Accept-Ranges':'bytes','Cache-Control':'no-store','Connection':'close'};
 if(status===206)headers['Content-Range']=`bytes ${first}-${last}/${clip.length}`;
 res.writeHead(status,headers);res.end(req.method==='HEAD'?undefined:clip.subarray(first,last+1));
});
server.listen(8772,host,()=>console.log(JSON.stringify({event:'ready',...manifest})));
setTimeout(()=>server.close(()=>process.exit(0)),60000).unref();
