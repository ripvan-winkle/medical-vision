import {createServer,request} from 'node:http';
import {readFileSync,existsSync,unlinkSync,appendFileSync,statSync,realpathSync} from 'node:fs';
import path from 'node:path';
const [root,dist,portal,portString,apiString]=process.argv.slice(2),port=Number(portString),api=Number(apiString);
const origin=`http://vision-v081-acceptance.localhost:${port}`;
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.svg':'image/svg+xml','.json':'application/json','.jsonl':'text/plain; charset=utf-8','.txt':'text/plain; charset=utf-8','.log':'text/plain; charset=utf-8','.sha256':'text/plain','.pdf':'application/pdf'};
function serve(res,base,relative){
 try{const file=path.resolve(base,relative),real=realpathSync(file);if(!real.startsWith(realpathSync(base)+path.sep)||!statSync(real).isFile())return res.writeHead(404).end();res.writeHead(200,{'Content-Type':mime[path.extname(real)]||'application/octet-stream','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(readFileSync(real));}catch{res.writeHead(404).end();}
}
function flag(name){const p=path.join(root,'faults',name);if(!existsSync(p))return false;unlinkSync(p);return true}
createServer((req,res)=>{
 if(req.headers.host!==`vision-v081-acceptance.localhost:${port}`)return res.writeHead(421).end();
 let pathname;try{pathname=decodeURIComponent(new URL(req.url,origin).pathname)}catch{return res.writeHead(400).end()}
 if(pathname.includes('\0'))return res.writeHead(400).end();
 if(pathname==='/acceptance/scenarios.json')return serve(res,root,'scenarios.json');
 if(pathname.startsWith('/acceptance/materials/'))return serve(res,path.join(root,'materials'),pathname.slice('/acceptance/materials/'.length));
 if(pathname.startsWith('/acceptance/'))return serve(res,portal,pathname.slice('/acceptance/'.length)||'index.html');
 if(!pathname.startsWith('/api/'))return serve(res,dist,path.extname(pathname)?'.'+pathname:'index.html');
 if(req.headers.origin&&req.headers.origin!==origin)return res.writeHead(403).end();
 if(req.method==='GET'&&pathname==='/api/image-records'&&flag('records-error'))return res.writeHead(503,{'Content-Type':'application/json'}).end('{"detail":"合成验收：列表暂不可用，请重试"}');
 const forward=()=>{const headers={...req.headers};if(headers.origin===origin)headers.origin='http://127.0.0.1:15173';
 const key=req.method==='PUT'&&pathname.endsWith('/draft')?'draft-receipt':req.method==='POST'&&pathname.endsWith('/revisions')?'save-receipt':null;
 const upstream=request({hostname:'127.0.0.1',port:api,path:req.url,method:req.method,headers},reply=>{
   if(key&&reply.statusCode>=200&&reply.statusCode<300&&flag(key)){
     reply.on('end',()=>{appendFileSync(path.join(root,'fault-events.jsonl'),JSON.stringify({event:key,upstream:reply.statusCode,client:503,time:new Date().toISOString()})+'\n');res.writeHead(503,{'Content-Type':'application/json'}).end('{"detail":"合成验收：成功回执未到达，请查询原操作"}')});reply.resume();return;
   }
   res.writeHead(reply.statusCode,reply.headers);reply.pipe(res);
 });upstream.on('error',()=>{if(!res.headersSent)res.writeHead(502);res.end()});req.pipe(upstream)};
 if(req.method==='POST'&&pathname==='/api/auth/login'&&flag('slow-login'))setTimeout(forward,3000);else forward();
}).listen(port,'127.0.0.1');
