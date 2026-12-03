"""Stamp the voice packs into index.html: VPACK (each group's parts, in load order) and VHASH (each file's content hash).
Unchanged files keep the same address, so devices keep their offline copy across updates.
Run before every deploy:  python3 tools/stamp.py"""
import hashlib, json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); import vpack
G = vpack.groups()
files = ['words.js'] + [p for parts in G.values() for p in parts]
H = {f: hashlib.md5(open(os.path.join(ROOT, f), 'rb').read()).hexdigest()[:10] for f in files}
p = os.path.join(ROOT, 'index.html'); s = open(p).read()
s, n = re.subn(r'const VHASH=\{[^}]*\};/\*VHASH\*/', lambda m: 'const VHASH=' + json.dumps(H, separators=(',', ':')) + ';/*VHASH*/', s)
assert n == 1, 'VHASH marker not found'
s, n = re.subn(r'const VPACK=\{.*?\};/\*VPACK\*/', lambda m: 'const VPACK=' + json.dumps(G, separators=(',', ':')) + ';/*VPACK*/', s)
assert n == 1, 'VPACK marker not found'
open(p, 'w').write(s); print('stamped', len(G), 'groups,', len(H), 'files')
