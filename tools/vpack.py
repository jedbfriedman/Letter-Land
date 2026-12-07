"""Letter Land voice packs.

Every recorded line is an mp3 clip. Clips live in binary pack files under a/ :
  a/<name>.<n>.bin      e.g. a/voice.0.bin, a/v/w_s.0.bin, a/v/w_s.1.bin
Each pack file:  b'LLV1' + uint32 (little-endian) header length + JSON header + the mp3 bytes back to back.
  header = {"t": "VOICE_CLIPS" or "SAY_CLIPS", "k": [[key, byte_length], ...]}
A "group" (the name the game asks for, like 'v/w_s.js') is a list of parts loaded in order; a later part wins for a key
it repeats. Old parts are never rewritten: new or re-recorded clips go into a NEW part, so the git history only grows
by what is new.

Commands
  python3 tools/vpack.py add DIR [DIR ...]   put every DIR/*.mp3 (file name = clip key) into new parts.
                                             A key that already exists goes to the group that holds it (re-record);
                                             a new key goes where route() says.
  python3 tools/vpack.py list                groups, parts, clip counts, sizes
  python3 tools/vpack.py dump OUT.json       every clip's final md5, by group (for checking)
Then run  python3 tools/stamp.py  (it writes the part list and hashes into index.html).
"""
import glob, hashlib, json, os, re, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, 'a')
MAGIC = b'LLV1'


def write_pack(path, clips, target='VOICE_CLIPS'):
    """clips: list of (key, bytes)."""
    head = json.dumps({'t': target, 'k': [[k, len(b)] for k, b in clips]}, separators=(',', ':'), ensure_ascii=False).encode('utf8')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(MAGIC + struct.pack('<I', len(head)) + head)
        for _, b in clips: f.write(b)


def read_pack(path):
    d = open(path, 'rb').read()
    assert d[:4] == MAGIC, path
    n = struct.unpack('<I', d[4:8])[0]
    h = json.loads(d[8:8 + n].decode('utf8'))
    out, o = [], 8 + n
    for k, ln in h['k']:
        out.append((k, d[o:o + ln])); o += ln
    assert o == len(d), f'{path}: {len(d) - o} stray bytes'
    return h['t'], out


def group_of_part(rel):
    """a/v/w_s.1.bin -> v/w_s.js ; a/voice.0.bin -> voice.js"""
    m = re.match(r'^a/(.+)\.(\d+)\.bin$', rel); return m.group(1) + '.js', int(m.group(2))


def groups():
    """{group: [part paths in load order]}"""
    g = {}
    for p in glob.glob(os.path.join(A, '**', '*.bin'), recursive=True):
        rel = os.path.relpath(p, ROOT).replace(os.sep, '/')
        name, n = group_of_part(rel); g.setdefault(name, []).append((n, rel))
    return {k: [r for _, r in sorted(v)] for k, v in sorted(g.items())}


def final_clips(parts):
    m = {}
    for p in parts:
        _, cl = read_pack(os.path.join(ROOT, p))
        for k, b in cl: m[k] = b
    return m


def route(k):
    """where a brand-new key goes (mirrors chunkOf in index.html)"""
    if k.startswith('ww_') and re.match(r'[a-z]', k[3:4] or ''): return f'v/w_{k[3]}.js'
    if k.startswith('df_') and re.match(r'[a-z]', k[3:4] or ''): return f'v/d_{k[3]}.js'
    m = re.match(r'^fi_(\d)_(\d+)f?$', k)
    if m: return f'v/f{m.group(1)}_{int(m.group(2)) // 72}.js'
    m = re.match(r'^wm_(\d)_(\d+)$', k)
    if m: return f'v/m{m.group(1)}_{int(m.group(2)) // 120}.js'
    m = re.match(r'^stq_(.+)_\d+$', k) or re.match(r'^sa_(.+)_\d+_\d+$', k)
    if m: return f'v/sw_{m.group(1)}.js'
    if re.match(r'^(cons_|wm[yn]\d)', k): return 'v/misc.js'
    if re.match(r'^(mc_|ln_)', k): return 'v/mc.js'
    if k.startswith('sl_st_'): return 'v/sl.js'
    if re.match(r'^(sl|cl|tt|mys|sup|mp|cb|dgk|pzl|tele|swg|pl)_', k): return 'v/x.js'
    if k.startswith('upn_'): return 'v/up.js'
    if re.match(r'^(stq|stw|sty)_', k): return 'v/s.js'
    if re.match(r'^(wf|wfw|wfm|mt|mtp|mta|mtm|mth|mtn|mte|mte3|mtx|mtg|mtl|mtw|mtq|mtty|mts|chalk|chs|chw)_', k) or re.match(r'^num_(12[1-9]|1[3-9]\d|2\d\d|300)$', k): return 'v/t.js'
    return 'voice.js'


def add(dirs, extra_groups=None):
    G = groups(); where = {}
    for g, parts in G.items():
        for p in parts:
            for k, _ in read_pack(os.path.join(ROOT, p))[1]: where.setdefault(k, set()).add(g)
    by = {}
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, '*.mp3'))):
            k = os.path.basename(f)[:-4]
            gs = where.get(k) or {(extra_groups or {}).get(k) or route(k)}
            for g in gs: by.setdefault(g, []).append((k, open(f, 'rb').read()))
    for g, clips in sorted(by.items()):
        parts = G.get(g, [])
        n = (group_of_part(parts[-1])[1] + 1) if parts else 0
        tgt = read_pack(os.path.join(ROOT, parts[0]))[0] if parts else 'VOICE_CLIPS'
        rel = f'a/{g[:-3]}.{n}.bin'; write_pack(os.path.join(ROOT, rel), clips, tgt)
        print(f'{rel}: {len(clips)} clips')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'list'
    if cmd == 'add': add(sys.argv[2:])
    elif cmd == 'list':
        for g, parts in groups().items():
            print(g, ' '.join(f'{p}({os.path.getsize(os.path.join(ROOT, p)) // 1024}K,{len(read_pack(os.path.join(ROOT, p))[1])})' for p in parts))
    elif cmd == 'dump':
        out = {g: {k: hashlib.md5(b).hexdigest() for k, b in final_clips(parts).items()} for g, parts in groups().items()}
        json.dump(out, open(sys.argv[2], 'w'), sort_keys=True); print(sum(len(v) for v in out.values()), 'clips')
