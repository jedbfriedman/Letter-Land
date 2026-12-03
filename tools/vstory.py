"""Build the voice pack for new Story Time stories (one group per story: v/sw_<id>.js).

    python3 tools/vstory.py WORDS.json CLIPDIR
WORDS.json: [[story_id, [every word in the story], [words with a meaning]], ...]
The story's pack gets its questions (stq_<id>_n), the meanings of its hard words (stw_<word>), and a copy of every word in the
story (ww_<word>), so tapping words while reading never waits for the big word files. Clips come from CLIPDIR (new recordings)
or from the packs already in the game. Run this after tools/vpack.py add (so new words are also in the main word files),
then python3 tools/stamp.py."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vpack

def main():
    stories = json.load(open(sys.argv[1])); clipdir = sys.argv[2]
    have = {}
    for g, parts in vpack.groups().items():
        for k, b in vpack.final_clips(parts).items(): have.setdefault(k, b)
    for f in os.listdir(clipdir):
        if f.endswith('.mp3'): have[f[:-4]] = open(os.path.join(clipdir, f), 'rb').read()
    for sid, words, defs in stories:
        keys = sorted(k for k in have if re.match(rf'^stq_{re.escape(sid)}_\d+$', k))
        keys += ['stw_' + w for w in defs]
        keys += sorted({'ww_' + re.sub('[^a-z]', '', w.lower()) for w in words})
        missing = [k for k in keys if k not in have]
        if missing: print(sid, 'MISSING', missing[:10]); sys.exit(1)
        rel = f'a/v/sw_{sid}.0.bin'
        vpack.write_pack(os.path.join(vpack.ROOT, rel), [(k, have[k]) for k in dict.fromkeys(keys)])
        print(rel, len(keys), 'clips')

if __name__ == '__main__':
    main()
