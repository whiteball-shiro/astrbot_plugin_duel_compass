// Place in the public Duel Compass checkout root. Loopback only, read-only.
import { createServer } from 'node:http';
import { createModelToolHost } from './skill/backend/model-tool-host.mjs';
const host = createModelToolHost();
let busy = false;
createServer(async (req,res) => {
  res.setHeader('Content-Type','application/json; charset=utf-8');
  const reply = (status, data) => { res.writeHead(status); res.end(JSON.stringify(data)); };
  if (req.method === 'GET' && req.url === '/health') return reply(200,{ok:true, mode:'read-only'});
  if (req.method !== 'POST' || req.url !== '/execute') return reply(404,{ok:false});
  if (busy) return reply(429,{ok:false,error:'Busy'});
  busy = true;
  try {
    const chunks = []; let size = 0;
    for await (const chunk of req) {
      if ((size += chunk.length) > 16384) return reply(413,{ok:false,error:'Too large'});
      chunks.push(chunk);
    }
    const {name,input} = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if (name !== 'queryRulings' || !input || !['get','search'].includes(input.action))
      return reply(403,{ok:false,error:'Read-only ruling search only'});
    const safe = input.action === 'get' ? {
      action:'get', evidenceId:String(input.evidenceId || '').slice(0,200),
      offset:Math.min(10000,Math.max(0,Number(input.offset)||0)),maxChars:6000
    } : {
      action:'search', query:String(input.query||'').slice(0,800),
      cardNames:Array.isArray(input.cardNames)?input.cardNames.slice(0,4).map(x=>String(x).slice(0,120)):[],
      ruleset:'OCG',live:true,limit:3
    };
    const result = await host.execute({name,input:safe},{sessionId:'astrbot-readonly'});
    reply(200,result);
  } catch { reply(400,{ok:false,error:'Invalid request or source unavailable'}); }
  finally { busy = false; }
}).listen(19982,'127.0.0.1',()=>console.log('Duel Compass read-only bridge: 127.0.0.1:19982'));
