// Test-only loopback reverse proxy: never expose outside the isolated A environment.
import {createServer, request} from 'node:http';
import {readFileSync} from 'node:fs';
import path from 'node:path';
const root=path.resolve('storage/local/v08-a/web/dist');
const site='http://127.0.0.1:15148';
const mime={'.js':'application/javascript','.css':'text/css','.html':'text/html; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.ico':'image/x-icon'};
createServer((req,res)=>{
  if(req.headers.host!=='127.0.0.1:15148'){res.writeHead(421).end();return;}
  const url=new URL(req.url,site), pathname=url.pathname;
  res.setHeader('Cache-Control','no-store');
  if(pathname.startsWith('/api/')){
    if(req.headers.origin && req.headers.origin!==site){res.writeHead(403).end();return;}
    const headers={...req.headers};
    if(headers.origin===site) headers.origin='http://127.0.0.1:15173';
    const upstream=request({hostname:'127.0.0.1',port:18248,path:req.url,method:req.method,headers},reply=>{res.writeHead(reply.statusCode,reply.headers);reply.pipe(res)});
    upstream.on('error',()=>{if(!res.headersSent)res.writeHead(502);res.end()});req.pipe(upstream);return;
  }
  const file=path.resolve(root,'.'+pathname);
  if(!file.startsWith(root+path.sep)&&file!==root){res.writeHead(404).end();return;}
  try {const entry=path.extname(pathname)?file:path.join(root,'index.html');res.setHeader('Content-Type',mime[path.extname(entry)]??'application/octet-stream');res.end(readFileSync(entry));} catch {res.writeHead(404).end()}
}).listen(15148,'127.0.0.1',()=>console.log('v0.8 A isolated test proxy listening on 127.0.0.1:15148'));
