"""Letter Land regression checks. Run before every deploy:

    python3 tests/run_tests.py          # everything (takes a few minutes)
    python3 tests/run_tests.py quick    # skips the full audio + offline checks

Needs Python Playwright with Chromium. Starts its own local web server."""
import asyncio, json, os, re, subprocess, sys, time, socket, contextlib
from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUICK = 'quick' in sys.argv
FAIL = []
def check(ok, what):
    print(('  ok   ' if ok else '  FAIL ') + what, flush=True)
    if not ok: FAIL.append(what)

def free_port():
    with contextlib.closing(socket.socket()) as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]

GAMES = [  # (name, js that starts it, screen id)
    ('Find It', "startFind('A')", 'find'),
    ('Write It', "startWrite()", 'write'),
    ('Sound It Out', "startSound()", 'sound'),
    ('Mad Math Minute', "startMad(true,true)", 'mad'),
    ('Number Defender', "startDef(true,true)", 'def'),
    ('Time Teller', "startTime()", 'time'),
    ('Fill It In', "startAdv('fill')", 'fill'),
    ("What's That Word", "startAdv('mean')", 'fill'),
    ("That's Puzzling! (6 pieces)", "PZS().lv=0;startPuz(true)", 'puz'),
    ("That's Puzzling! (35 pieces)", "PZS().lv=PZ_LV.length-1;startPuz(true)", 'puz'),
    ('Mystery Match (easy)', "MYS().lv=0;startMys(true)", 'mys'),
    ('Mystery Match (hardest)', "MYS().lv=MY_LV.length-1;startMys(true)", 'mys'),
    ('Mystery Match (line-up)', "MYS().lv=8;MYS().done=2;MYS().intro=1;MYS().lineIntro=1;startMys(true)", 'mys'),
    ('Magic Keyboard', "show('room');S.kbTold2=1;typeView()", 'room'),
    ('Marble Playground', "S.mp=null;S.mpHi=1;startMarble()", 'marble'),
    ('Word Spotter (easy)', "SPS().lv=0;startSpot(true)", 'spot'),
    ('Word Spotter (hardest)', "SPS().lv=SPOT_LV.length-1;startSpot(true)", 'spot'),
    ('Practice problems', "S.age=6;startPlace()", 'place'),
    ('Treasure room', "show('room');renderRoom()", 'room'),
]

async def main():
    # every name the game uses must exist (catches leftovers after renames)
    import subprocess, tempfile
    src = open(os.path.join(ROOT, 'index.html')).read()
    jp = os.path.join(ROOT, 'tests', '_game.js'); open(jp, 'w').write('\n'.join(re.findall(r'<script>(.*?)</script>', src, re.S)))
    r = subprocess.run(['eslint', '--no-ignore', '-c', 'eslint.config.js', '_game.js'], capture_output=True, text=True, cwd=os.path.join(ROOT, 'tests')); os.remove(jp)
    if 'error' not in r.stdout and r.returncode not in (0, 1): und = ['(eslint did not run)']
    und = sorted(set(re.findall(r"'([^']+)' is not defined", r.stdout)))
    if 'File ignored' in r.stdout: und = ['(eslint skipped the file)']
    check(not und, f'Code: no unknown names {und[:8]}')
    port = free_port()
    srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(port), '--bind', '127.0.0.1'], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    URL = f'http://localhost:{port}/index.html'
    time.sleep(0.8)
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
            # ---------- every game on iPad and iPhone: starts, no errors, no scrolling
            for vp, nm in [((820, 1180), 'iPad'), ((390, 844), 'iPhone')]:
                print(f'== {nm} screens')
                ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, service_workers='block')
                pg = await ctx.new_page(); errs = []
                pg.on('pageerror', lambda e: errs.append(str(e)))
                await pg.goto(URL); await pg.wait_for_timeout(1500)
                X = lambda c: pg.evaluate('c=>window.__LG.ev(c)', c)
                check(not errs, f'{nm}: page loads with no errors {errs[:2]}')
                for g, js, scr in GAMES:
                    errs.clear()
                    try:
                        await X("closeOv&&closeOv()"); await X(js); await pg.wait_for_timeout(900)
                        await X("closeOv&&closeOv()"); await pg.wait_for_timeout(200)
                        c = await X('cur')
                        sc = await X('document.scrollingElement.scrollHeight>innerHeight+2')
                        check(c == scr and not errs, f'{nm}: {g} starts (screen {c}) {errs[:1]}')
                        check(not sc, f'{nm}: {g} fits without scrolling')
                    except Exception as e:
                        check(False, f'{nm}: {g} crashed: {str(e)[:120]}')
                await ctx.close()

            # ---------- Mythics and the things they do
            print('== Mythics')
            ctx = await b.new_context(viewport={'width': 820, 'height': 1180}, service_workers='block')
            pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
            await pg.goto(URL); await pg.wait_for_timeout(1500)
            X = lambda c: pg.evaluate('c=>window.__LG.ev(c)', c)
            # ---------- rating safeguards: every rating table must be sane, so no game can quietly drain or inflate scores
            r = await X('''(()=>{const bad=[];const inc=(nm,a)=>{for(let i=1;i<a.length;i++)if(!(a[i]>a[i-1]))bad.push(nm+' level '+(i+1)+' not harder than level '+i);a.forEach((d,i)=>{if(!(d>=50&&d<=1000))bad.push(nm+' level '+(i+1)+' rating '+d+' off the scale')})};
              inc('Fill It In',ADV_D.fill);inc("What's That Word",ADV_D.mean);inc('Story Time',[1,2,3,4,5].map(l=>SK_D['st'+l]));inc('Write It',WF_D);
              Object.entries(SKL_GAMES).forEach(([g,G])=>{try{const ds=G.ds();if(!ds.length||ds.some(d=>!isFinite(d)))bad.push(g+' has missing ratings')}catch(e){bad.push(g+' ratings fail: '+e.message)}});
              /* every scoring game has a weight and a name in the score log */
              ['find','spotter','sound','write','math','train','fill','mean','story','mys'].forEach(g=>{if(SK_W[g]==null)bad.push(g+' has no weight');if(!SK_LBL[g])bad.push(g+' has no log name')});
              /* the math ladder: + to 10 < − to 20 < 2-digit < ×2 < ×3 < ×5 < ×6+ */
              const L=[skMathD(3,4,'+'),skMathD(17,9,'-'),skMathD(15,19,'+'),skMathD(2,7,'*'),skMathD(3,7,'*'),skMathD(5,7,'*'),skMathD(7,8,'*')];for(let i=1;i<L.length;i++)if(!(L[i]>L[i-1]))bad.push('math ladder step '+i+' out of order ('+L.join(',')+')');
              /* at a level's own rating, a right answer must earn about a third of what a miss costs (the 75% rule) */
              const P=1/(1+Math.exp((0-SK_C)/SK_S));if(Math.abs(P-.75)>.01)bad.push('expected % at your own level is '+Math.round(P*100)+', not 75');
              return bad})()''')
            check(not r, f'Ratings: tables are in order and on the scale {r[:4]}')
            # the score log records every scored answer with the expected chance and the change
            r = await X("(()=>{prof().kind='kid';const k=SK(),n=(k.log||[]).length,v=k.r.v;k.r.v=300;skillAdd('r',300,true,1,'fill',4);skillAdd('r',300,false,1,'fill',4);const L=k.log.slice(-2);k.r.v=v;prof().kind='test';return [k.log.length-n,L.map(e=>[e[7],e[6]])]})()")
            check(r[0] == 2 and all(e[0] > 0 for e in r[1]) and r[1][0][1] > 0 > r[1][1][1], f'Score log: answers recorded with expected % and change {r}')
            # Dec 9: Story Time stays closed below literacy 450; spotter boards never hold a sound-alike of the word
            r = await X("(()=>{const k0=prof().kind;prof().kind='kid';SK().r.v=240;S.storyUnl=0;renderHome();const h=document.querySelector('.m-story').hidden;SK().r.v=460;renderHome();const o=!document.querySelector('.m-story').hidden;prof().kind=k0;return [h,o]})()")
            check(r == [True, True], f'Story Time: closed at literacy 240, open at 460 {r}')
            r = await X("(()=>{const P=SPS(),lv0=P.lv;let bad=0;for(let lv=0;lv<SPOT_LV.length;lv++){P.lv=lv;for(let k=0;k<40;k++){spotRound();const c=P.cur;(c.seq?c.tiles:[c.w]).forEach(t=>{const h=spotHomo(t);if(c.tiles.some(u=>u!==t&&h.has(u.toLowerCase())))bad++})}}P.lv=lv0;P.cur=null;return bad})()")
            check(r == 0, f'Word Spotter: no sound-alike words on a board ({r} found)')
            # the 80% rule: Fill It In / What's That Word strikes and the Story Time level are set so about 80% of rounds are won
            r = await X("""(()=>{const k=SK(),out=[];for(const v of [350,480,580,720]){k.r.v=v;k.r.n=500;for(const m of ['fill','mean']){advS(m).lv=advPickLv(m,ADV_D[m]);AV.mx=null;AV.ok=0;AV.strikes=0;const x=advMaxX(m);out.push([m,v,x,+advWinP(m,x).toFixed(2)])}
              const L=stPickLv([1,2,3,4,5].map(l=>SK_D['st'+l]));if(v>=480)out.push(['story',v,L+1,+stPassP(sklP('r',SK_D['st'+(L+1)],L?4:3)).toFixed(2)])}return out})()""")
            check(all(e[3] >= .8 and (e[0] == 'story' or 3 <= e[2] <= 5) for e in r), f'80% rule: strikes and story level give 80%+ round wins {r}')
            r = await X("(()=>{const k=SK();k.r.v=800;k.r.n=500;const v0=k.r.v;skillAdd('r',660,false,1,'fill',4);return [k.r.v===v0,k.log[k.log.length-1][8]]})()")
            check(r[0], f'Too-easy items: a miss costs nothing when a right answer would earn under 0.1 {r}')
            # a Mythic is only given when its goal is done (the test profile is exempt, so the checks below use it)
            await X("closeOv();prof().kind='kid';S.capP=S.capP||{};S.capP.mad=10;S.eggGiven=0;S.owned=S.owned.filter(x=>x!=='dragonegg.gold.plain');superReward(()=>{},'egg')")
            check(not await X("S.owned.includes('dragonegg.gold.plain')"), 'Mythic guard: no Dragon Egg without 50 Mad Math Minute treasures')
            await X("S.eggGiven=1;S.owned.unshift('dragonegg.gold.plain');mythGuard()")
            check(not await X("S.owned.includes('dragonegg.gold.plain')"), 'Mythic guard: a Dragon Egg without its goal is taken back')
            check(await X("Object.keys(MYTHIC).every(k=>typeof MYTH_GOAL[k]==='function')"), 'Mythic guard: every Mythic has a goal')
            await X("prof().kind='test'")
            myth = await X("Object.entries(MYTHIC).map(([k,m])=>[k,m.id,PRIZE_BY[m.id]?PRIZE_BY[m.id].key:null])")
            for k, mid, key in myth:
                errs.clear()
                check(key is not None, f'Mythic {k}: prize {mid} exists')
                await X(f"closeOv();S['{k}Given']=0;superReward(()=>{{}},'{k}')"); await pg.wait_for_timeout(900)
                shown = await X("!$('#ov').hidden")
                check(shown and not errs, f'Mythic {k}: award screen shows {errs[:1]}')
                act = await X(f"!!(ACT['{key}']&&ACT['{key}'].snd)")
                if act:
                    await X(f"closeOv();ACT['{key}'].snd({{}})"); await pg.wait_for_timeout(1200); await X("typeof fwAimStop==='function'&&fwAimStop()")
                    check(not errs, f'Mythic {k}: its action runs ({key}) {errs[:1]}')
            await X('closeOv()')
            # new games: every mystery has exactly one answer, and both games can be won
            bad = await X("""(()=>{const perms=a=>a.length<=1?[a]:a.flatMap((x,i)=>perms(a.slice(0,i).concat(a.slice(i+1))).map(p=>[x,...p]));
              const tr=(pz,sol,k)=>{const R=pz.bots,own=(c,it)=>R[sol[c].indexOf(it)],ri=b=>R.indexOf(b);if(k.t==='p')return sol[k.c][ri(k.b)]===k.it;if(k.t==='n')return sol[k.c][ri(k.b)]!==k.it;if(k.t==='o'){const v=sol[k.c][ri(k.b)];return v===k.a||v===k.x}const same=own(k.c1,k.a)===own(k.c2,k.x);return k.t==='l'?same:!same};
              let bad=0;for(let lv=0;lv<MY_LV.length;lv++)for(let i=0;i<25;i++){let pz=null;for(let q=0;q<6&&!pz;q++)pz=myGen(lv);if(!pz){bad++;continue}const ps=pz.cats.map(c=>perms(pz.items[c]));let n=0;const rec=(ci,sol)=>{if(ci===pz.cats.length){if(pz.clues.every(k=>tr(pz,sol,k)))n++;return}for(const p of ps[ci])rec(ci+1,{...sol,[pz.cats[ci]]:p})};rec(0,{});if(n!==1)bad++}return bad})()""")
            check(bad == 0, f'Mystery Match: every puzzle has exactly one answer ({bad} bad)')
            errs.clear(); await X("MYS().lv=2;startMys(true)"); await pg.wait_for_timeout(500)
            await X("(()=>{const c=MYS().cur,pz=c.pz;pz.cats.forEach(cc=>pz.bots.forEach((b,r)=>{c.mk[b+'.'+cc+'.'+pz.sol[cc][r]]='o'}));$('#mySolve').click()})()"); await pg.wait_for_timeout(2600)
            check(await X("!$('#ov').hidden&&/prize/i.test($('#ov').innerText)") and not errs, f'Mystery Match: solving it wins a prize {errs[:1]}')
            await X('closeOv()'); errs.clear(); await X("PZS().lv=0;startPuz(true)"); await pg.wait_for_timeout(1200)
            await X("PZS().cur.p.forEach((q,n)=>{if(!q[3]){const g=$(`#pzLoose .pzp[data-n=\"${n}\"]`);pzLock(n)}})"); await pg.wait_for_timeout(2600)
            await X("$('#pzNext')&&$('#pzNext').click()"); await pg.wait_for_timeout(400)
            check(await X("!$('#ov').hidden&&/prize/i.test($('#ov').innerText)") and not errs, f"That's Puzzling!: finishing a puzzle wins a prize {errs[:1]}")
            await X('closeOv()')
            # marble run: the example track gets a marble to the goal
            errs.clear(); await X("closeOv();S.mp=null;S.mpHi=1;startMarble();mpDrop()"); await pg.wait_for_timeout(7000)
            check(await X("!MPV.run||MPV.run.goaled") and not errs, f'Marble Playground: the example run reaches the goal {errs[:1]}')
            await X("mpClose();closeOv()")
            # Word Spotter: tapping every copy 5 times wins a prize
            errs.clear(); await X("closeOv();S.spot=null;S.sklMan=Object.assign(S.sklMan||{},{spot:1});startSpot(true)"); await pg.wait_for_timeout(400)
            for _ in range(5):
                await X("(()=>{const c=SPS().cur;document.querySelectorAll('#spotGrid .spot-t').forEach((b,i)=>{if(c.tiles[i]===c.w)b.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}))})})()"); await pg.wait_for_timeout(400)
                for _w in range(40):
                    if await X("!SP.busy||!$('#ov').hidden"): break
                    await pg.wait_for_timeout(200)
            await pg.wait_for_timeout(1200)
            await X("(()=>{const b=[...document.querySelectorAll('#ovCard .ov-btns button')].find(x=>/Keep going/.test(x.textContent));if(b)b.click()})()"); await pg.wait_for_timeout(500)
            check(await X("!$('#ov').hidden&&/prize/i.test($('#ov').innerText)&&SPS().lv===0&&SPS().acc.length===5") and not errs, f'Word Spotter: 5 found words win a prize {errs[:1]}')
            await X('closeOv()')
            # Prize Combiner: 3 of a kind -> shiny, 5 shiny -> golden, 3 golden -> diamond
            errs.clear()
            for tier, tool in [('s','cb3'),('g','cbs'),('d','cbg')]:
                await X(f"closeOv();S.cb=null;runTool('{tool}');show('room');comboView()"); await pg.wait_for_timeout(300)
                # five fast drops: only three may go in
                await X("(()=>{for(let k=0;k<5;k++){const b=document.querySelector('#cbTray .cb-t:not(.dim)');if(!b)break;const ids=cbGroups()[cbGroup(b.dataset.id)].filter(i=>!CBS().ins.includes(i));const g=b.cloneNode(true);g.style.left='0px';g.style.top='0px';document.body.appendChild(g);cbDrop(ids[k%ids.length],g)}})()"); await pg.wait_for_timeout(700)
                await X("(()=>{for(let k=0;k<3;k++){const b=document.querySelector('#cbTray .cb-t:not(.dim)');if(!b)break;const g=b.cloneNode(true);g.style.left='0px';g.style.top='0px';document.body.appendChild(g);cbDrop(b.dataset.id,g)}})()"); await pg.wait_for_timeout(700)
                await X("(()=>{const b=document.querySelector('#cbTray .cb-t:not(.dim)');if(b){const g=b.cloneNode(true);document.body.appendChild(g);cbDrop(b.dataset.id,g)}})()"); await pg.wait_for_timeout(600)
                await X("(()=>{const b=document.querySelector('#cbTray .cb-t:not(.dim)');if(b){const g=b.cloneNode(true);document.body.appendChild(g);cbDrop(b.dataset.id,g)}})()"); await pg.wait_for_timeout(600)
                n_in = await X("CBS().ins.length"); ready = await X("$('#cbLever').classList.contains('ready')")
                before = await X("S.owned.length")
                await X("cbLeverPull({preventDefault(){}},$('#cbLever'))"); await pg.wait_for_timeout(3700)
                ok = await X(f"(S.upMade||{{}})['{tier}']>=1&&S.owned.some(i=>PRIZE_BY[i]&&PRIZE_BY[i].up==='{tier}')&&!!document.querySelector('#cbOut.on svg.up-{tier},#cbPop svg.up-{tier}')")
                after = await X("S.owned.length")
                check(ok and n_in==3 and ready and after==before-2 and not errs, f'Prize Combiner: 3 in (got {n_in}), lever, makes one {tier} treasure {errs[:1]}')
                await X("$('#cbSend').click()"); await pg.wait_for_timeout(700)
                check(await X("!CBS().out&&!$('#cbOut').classList.contains('on')"), f'Prize Combiner: send to toy chest clears the machine ({tier})')
            await X("closeOv();runTool('cbd');runTool('cbs');runTool('cbg');show('room');renderRoom();openStorage()"); await pg.wait_for_timeout(300)
            check(await X("!!document.querySelector('.sgroup.supd')&&!!document.querySelector('.sgroup.supg')&&!!document.querySelector('.sgroup.sups')"), 'Prize Combiner: storage has Shiny, Golden and Diamond sections')
            await X('closeOv()')
            # the dragon shows its grown-up look in the toy chest (not an egg); every move runs
            errs.clear(); await X("closeOv();runTool('dgking');delete S.placed[DG_ID];S.chestOrder=[DG_ID];show('room');setChest(true);renderChest()"); await pg.wait_for_timeout(500)
            check(await X("(()=>{const e=document.querySelector(`#chestRow .citem[data-id=\"${DG_ID}\"] .baby`);return !!e&&getComputedStyle(e).display!=='none'})()"), 'Dragon: grown dragon (not an egg) in the toy chest')
            await X("S.placed[DG_ID]={x:1200,y:600};const s=dgk();s.dt=DG_TRICKS;s.dm=40;save();setChest(false);renderRoom()"); await pg.wait_for_timeout(400)
            for c in ['left','front','fly','hop','flame','hug','nap','sky','toast','dance','roar','flip']:
                await X(f"dgBusy=0;dgQ=[];dgRun('{c}')"); await pg.wait_for_timeout(300)
            await pg.wait_for_timeout(500)
            check(not errs, f'Dragon: all 14 moves run without errors {errs[:1]}')
            check(await X("DG_CMDS.length===14&&PET_CMDS.find(c=>c[0]==='front')[2]==='Forward'"), 'Dragon: 14 moves; robot says Forward')
            # a won prize can be skipped to keep playing
            await X("closeOv();lastGame='spot';ov('<h2>x</h2>',[{label:'Pick my prize',cls:'yellow big',fn:()=>{}}])"); await pg.wait_for_timeout(200)
            check(await X("[...document.querySelectorAll('#ovCard .ov-btns button')].some(b=>/keep playing/i.test(b.textContent))"), 'Prize popups have a Skip / keep playing button')
            await X('closeOv()')
            # every Mythic can go into the toy chest
            bad=await X("(()=>{const out=[];Object.values(MYTHIC).forEach(m=>{const id=m.id;if(!S.owned.includes(id))S.owned.push(id);S.placed[id]={x:400,y:500};show('room');renderRoom();closeOv();if(typeof DG_ID!=='undefined'&&id===DG_ID)dgPanelOk=1;openItem(id);const b=[...document.querySelectorAll('#ovCard .ov-btns button')].find(x=>/toy chest/.test(x.textContent));if(!b){out.push(id+':nobutton');return}b.click();if(S.placed[id])out.push(id)});closeOv();return out})()")
            check(not bad, f'Toy chest: every Mythic can be put away {bad}')
            # line-up mysteries are always solvable with one answer
            bad=await X("(()=>{let bad=0;for(let lv=3;lv<12;lv++)for(let i=0;i<8;i++){const pz=lnGen(lv);if(!pz){bad++;continue}if(lnPerms(pz.bots).filter(o=>pz.clues.every(k=>lnTrue(o,k))).length!==1)bad++}return bad})()")
            check(bad==0, f'Line-Up mysteries: every one has exactly one answer ({bad} bad)')
            # music: every song plays on a band without errors
            errs.clear(); await X("(()=>{for(const k of ['piano','xylo','harp','triangle','drumkit']){const id=PRIZES.find(p=>p.key===k).id;if(!S.owned.includes(id))S.owned.push(id)}const id=PRIZES.find(p=>p.key==='xylo').id;SONG_LIB.forEach(sg=>{S.songSel={xylo:sg.id};playSong(id,()=>{});stopSong()});TRI_LIB.forEach(sg=>{S.songSel={triangle:sg.id};playSong(PRIZES.find(p=>p.key==='triangle').id,()=>{});stopSong()})})()")
            check(not errs, f'Songs: all songs schedule without errors {errs[:1]}')
            # practice problems finish and set levels
            errs.clear(); await X("closeOv();S.age=9;startPlace()"); await pg.wait_for_timeout(400)
            for _ in range(40):
                if await X("cur!=='place'||!$('#ov').hidden"): break
                await X("(()=>{const q=PL.q;if(!q||PL.busy)return;const i=q.opts.findIndex(o=>o.ok);document.querySelectorAll('#plOpts .pl-opt')[i].click()})()"); await pg.wait_for_timeout(450)
            check(await X("!!S.place&&S.place.r>=80&&S.place.m>=80&&!!S.hideBasics") and not errs, f'Practice problems: a strong player is placed high {errs[:1]}')
            await X("closeOv();S.hideBasics=0;S.place=null")
            # telescope shapes: every star index valid, every star used, no line drawn twice
            geo = await X("""[...CONSTEL.map(c=>[c[0],c[2].length,c[3]]),...TELE_SHAPES.map(t=>[t[0],t[2].length,t[3]||[...t[2].keys(),...(t[1]?[0]:[])]])]""")
            for name, n, seq in geo:
                lines = [tuple(sorted((seq[i - 1], seq[i]))) for i in range(1, len(seq))]
                ok = all(0 <= i < n for i in seq) and set(seq) == set(range(n)) and len(lines) == len(set(lines))
                check(ok, f'Telescope: {name} connects cleanly')
            # play one constellation all the way through by tapping
            await X("const R=Math.random;Math.random=()=>0.01;starView();Math.random=R"); await pg.wait_for_timeout(400)
            for _ in range(20):
                ring = await pg.query_selector('#scGo circle')
                if not ring: break
                bb = await ring.bounding_box(); await pg.mouse.click(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2); await pg.wait_for_timeout(120)
            await pg.wait_for_timeout(900)
            check(await X("!!$('#conBtn')"), 'Telescope: finishing a constellation shows its story button')
            await X('closeOv()')
            # bubble wand: bubbles appear and stay on screen (fresh page)
            await pg.reload(); await pg.wait_for_timeout(1500)
            await X("if(!S.owned.includes(BW_ID))S.owned.push(BW_ID);S.placed[BW_ID]={x:300,y:300};S.bwP={s:0,w:0};show('room');renderRoom()")
            await pg.wait_for_timeout(700)
            el = await pg.query_selector('#items [data-id="bubblewand.gold.plain"]')
            if el:
                bb = await el.bounding_box(); x = bb['x'] + bb['width'] / 2; y = bb['y'] + bb['height'] / 2
                await pg.mouse.move(x, y); await pg.mouse.down()
                for i in range(60): await pg.mouse.move(x + i * 6, y - 60 + 40 * ((i % 10) - 5) / 5, steps=2); await pg.wait_for_timeout(30)
                await pg.mouse.up(); await pg.wait_for_timeout(300); await X('closeOv()')
                n1 = await X('BW.b.length'); await pg.wait_for_timeout(6000); n2 = await X('BW.b.length')
                check(n1 > 0 and n2 == n1, f'Bubble wand: {n1} bubbles blown, still {n2} after 6 s')
            else:
                check(False, 'Bubble wand: wand found in the room')
            # grown-up pages
            for js, what in [("showProgress()", 'Progress report'), ("showStats('find')", 'Letter stats'), ("showMathStats()", 'Math stats'), ("show('settings')", 'Settings')]:
                errs.clear(); await X('closeOv()'); await X(js); await pg.wait_for_timeout(500)
                check(not errs, f'{what} opens {errs[:1]}')
            await ctx.close()

            if not QUICK:
                # ---------- every voice line has a recording
                print('== Audio')
                ctx = await b.new_context(service_workers='block'); pg = await ctx.new_page(); errs = []
                pg.on('pageerror', lambda e: errs.append(str(e)))
                await pg.goto(URL); await pg.wait_for_timeout(1500)
                X = lambda c: pg.evaluate('c=>window.__LG.ev(c)', c)
                await X("needChunks(Object.keys(LINES))"); await pg.wait_for_timeout(500)
                for _ in range(120):
                    if await X("Object.values(VCH).length&&true"): pass
                    await pg.wait_for_timeout(500)
                    if await X("typeof PV_LOADED!=='undefined'"): break
                await X("Promise.all(Object.values(VCH))"); await pg.wait_for_timeout(20000)
                miss = await X("Object.keys(LINES).filter(k=>!(clips()||{})[k]&&!(window.SAY_CLIPS||{})[k])")
                # keys only spoken by the device voice on purpose (made up on the fly)
                miss = [k for k in miss if not re.match(r'^(pz_|x_|tmp_)', k)]
                await X("needChunks(myAllClues().map(myKey))"); await pg.wait_for_timeout(3000)
                miss += await X("myAllClues().map(myKey).filter(k=>!(clips()||{})[k])")
                check(len(miss) == 0, f'Audio: every voice line has a recording ({len(miss)} missing: {miss[:12]})')
                files = await X("OFF_FILES()")
                check(all(os.path.exists(os.path.join(ROOT, f)) for f in files), f'Audio: all {len(files)} voice files exist')
                await ctx.close()

                # ---------- offline: save everything, unplug, reload
                print('== Offline')
                # a normal (non-incognito) browser profile: incognito storage is capped low and can't hold the whole game
                import tempfile; _ud = tempfile.mkdtemp()
                ctx = await p.chromium.launch_persistent_context(_ud, viewport={'width': 820, 'height': 1180}); pg = await ctx.new_page(); errs = []
                pg.on('pageerror', lambda e: errs.append(str(e)))
                await pg.goto(URL); await pg.wait_for_timeout(2500); await pg.reload(); await pg.wait_for_timeout(2500)
                X = lambda c: pg.evaluate('c=>window.__LG.ev(c)', c)
                check(await X("!!navigator.serviceWorker.controller"), 'Offline: helper is running')
                await X("offlineSync(true)")
                for _ in range(600):
                    st = await X("[OFF.done,OFF.total,OFF.busy]")
                    if st[1] and not st[2]: break
                    await pg.wait_for_timeout(1000)
                st = await X("[OFF.done,OFF.total]")
                check(st[1] > 0 and st[0] == st[1], f'Offline: saved {st[0]} of {st[1]} files')
                await ctx.set_offline(True)
                await pg.reload(); await pg.wait_for_timeout(3000)
                ok = await X("typeof startAdv==='function'")
                await X("needChunks(['fi_5_400f','ww_stripes'])"); await pg.wait_for_timeout(6000)
                aud = await X("!!(clips()['fi_5_400f']&&clips()['ww_stripes'])")
                check(ok and aud and not errs, f'Offline: game and voices load with no internet {errs[:1]}')
                await ctx.close()
            await b.close()
    finally:
        srv.terminate()
    print()
    print('ALL GOOD' if not FAIL else f'{len(FAIL)} PROBLEM(S):\n - ' + '\n - '.join(FAIL))
    sys.exit(1 if FAIL else 0)

asyncio.run(main())
