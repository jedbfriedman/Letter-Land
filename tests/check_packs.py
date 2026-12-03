"""Every recorded line, checked in a real browser (run after any voice change, takes a few minutes):

    python3 tests/check_packs.py

For every voice group the game can ask for, the browser fetches its pack files the way the game does and unpacks them
with the game's own code. Each clip must come out byte-for-byte equal to what is in the pack files on disk, and the
browser's sound engine must be able to decode it into sound with a sensible length."""
import asyncio, base64, contextlib, hashlib, http.server, json, os, socket, sys, threading
from playwright.async_api import async_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); import vpack

def free_port():
    with contextlib.closing(socket.socket()) as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]

JS = """async g=>{const out={};const res=await Promise.all(VPACK[g].map(vpFetch));const T={};let t=null;
  for(const b of res){const [tt,x]=vpApply(b);t=t||tt;if(tt!==t)throw new Error('mixed targets');Object.assign(T,x)}
  const ac=new OfflineAudioContext(1,44100,44100);const bad=[];
  for(const [k,v] of Object.entries(T)){const bin=atob(v),u=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);
    out[k]=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',u))).map(x=>x.toString(16).padStart(2,'0')).join('');
    try{const buf=await ac.decodeAudioData(u.buffer);if(!(buf.duration>0.05&&buf.duration<60))bad.push(k+' '+buf.duration)}catch(e){bad.push(k+' '+e)}}
  return {t,h:out,bad}}"""

async def main():
    port = free_port()
    class Q(http.server.SimpleHTTPRequestHandler):
        def __init__(s, *a, **k): super().__init__(*a, directory=ROOT, **k)
        def log_message(s, *a): pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), Q); threading.Thread(target=srv.serve_forever, daemon=True).start()
    G = vpack.groups(); fails = []; n = 0; nb = 0
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(service_workers='block'); pg = await ctx.new_page()
        await pg.goto(f'http://127.0.0.1:{port}/index.html'); await pg.wait_for_timeout(2000)
        page_groups = await pg.evaluate("c=>window.__LG.ev(c)", 'Object.keys(VPACK)')
        if sorted(page_groups) != sorted(G): fails.append('index.html VPACK does not match the pack files on disk (run tools/stamp.py)')
        for i, (g, parts) in enumerate(G.items()):
            want = {k: hashlib.sha256(v).hexdigest() for k, v in vpack.final_clips(parts).items()}
            r = await pg.evaluate('c=>window.__LG.ev(c)', '(' + JS + ')(' + json.dumps(g) + ')')
            if r['h'] != want: fails.append(f'{g}: clips differ ({len(set(want) ^ set(r["h"]))} keys, {sum(1 for k in want if r["h"].get(k) != want[k])} bytes)')
            if r['bad']: fails.append(f'{g}: {len(r["bad"])} clips do not decode: {r["bad"][:3]}')
            n += len(want); nb += len(r['bad'])
            if i % 20 == 0: print(f'  {i + 1}/{len(G)} groups, {n} clips', flush=True)
        await b.close()
    srv.shutdown()
    print(f'{len(G)} groups, {n} clips checked')
    print('ALL CLIPS GOOD' if not fails else 'PROBLEMS:\n - ' + '\n - '.join(fails)); sys.exit(1 if fails else 0)

asyncio.run(main())
