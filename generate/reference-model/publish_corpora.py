#!/usr/bin/env python3
"""Publish the sibling set and the concatenation-join set as a fetched corpus (testdata/hocon/sibling-set/,
testdata/hocon/concat-join-set/), so the implementations' CI runs them through `make testdata`.

Each set is sharded by family into JSON Lines files, `<family>.jsonl`. A line is one document with the
reference model's expected outcomes in both modes, keys in the order the model gives them (the order of a
value's keys is an outcome, resolution-model §8.3):

  {"name": ..., "family": ..., "document": <HOCON text>,
   "lbStatus": {"strict": label, "allowUnresolved": label},     # sibling set only; metadata, never compared
   "strict": {...}, "allowUnresolved": {...}}

A mode's object is sibling_gate.plain()'s, the fields the sibling gate compares: `outcome` ("value" or
"error"); for an error its `category`; for a strict value the `value`; for an allowUnresolved value
`isResolved`, `getters` (the getter result at every path, as the scenario runners probe them), `keptForm` and
`keptWeight` (§8.2, §10.3). Every field present must match.

A record whose JSON line is longer than MAX_RECORD bytes (UTF-8, without the newline) is not published:
theoretically those are the accepted exponential kept-value class (resolution-model §10.2 item 9, xx#156;
the duplicate-join rings), and their size grows without bound with the ring. Each set's `excluded.json` lists
them (name, family, bytes), in generator order. The gates (sibling_gate.py, concat_join_gate.py) keep them all.

The files are generated, never edited: `--check` (in `make generate-model-check` and `make corpora-check`)
regenerates every line from the pinned seeds and fails on any difference in a shard or an exclusion list,
streaming one document at a time.

Usage (from the repository root):
  python3 generate/reference-model/publish_corpora.py           # write the shards
  python3 generate/reference-model/publish_corpora.py --check   # fail if a shard differs from the generator
"""
import importlib.util, json, os, sys

MAX_RECORD = 16 * 1024          # bytes per published line; larger records are listed in excluded.json

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = {'sibling': os.path.join(ROOT, 'testdata', 'hocon', 'sibling-set'),
       'concat-join': os.path.join(ROOT, 'testdata', 'hocon', 'concat-join-set')}


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + '.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


sg = load('sibling_gate')            # its model evaluates both sets: one model, one definition of the fields
cj = load('concat_join_gate')        # only its documents() are used


def records():
    """(set, family, line) for every document, sibling set first, in generator order."""
    status = json.load(open(sg.LBSTATUS))['cases']
    for name, doc in sg.documents():
        e = sg.plain(doc)
        rec = {'name': name, 'family': sg.family_of(name), 'document': doc,
               'lbStatus': {m: status[name][m] for m in ('strict', 'allowUnresolved')},
               'strict': e['strict'], 'allowUnresolved': e['allowUnresolved']}
        yield 'sibling', rec['family'], json.dumps(rec, ensure_ascii=False)
    for name, doc in cj.documents():
        e = sg.plain(doc)
        fam = name.rsplit('_', 1)[0]
        rec = {'name': name, 'family': fam, 'document': doc, 'strict': e['strict'], 'allowUnresolved': e['allowUnresolved']}
        yield 'concat-join', fam, json.dumps(rec, ensure_ascii=False)


def excluded_text(entries):
    return json.dumps(entries, indent=1, ensure_ascii=False) + '\n'


def size_of(line): return len(line.encode('utf-8'))


def write():
    files, counts, excluded = {}, {}, {s: [] for s in OUT}
    try:
        for s, fam, line in records():
            if size_of(line) > MAX_RECORD:
                excluded[s].append({'name': json.loads(line)['name'], 'family': fam, 'bytes': size_of(line)}); continue
            key = (s, fam)
            if key not in files:
                os.makedirs(OUT[s], exist_ok=True)
                files[key] = open(os.path.join(OUT[s], fam + '.jsonl'), 'w', encoding='utf-8', newline='\n')
            files[key].write(line + '\n'); counts[key] = counts.get(key, 0) + 1
    finally:
        for f in files.values(): f.close()
    for s in OUT:                                           # a shard no family writes any more is stale
        for f in os.listdir(OUT[s]):
            if f.endswith('.jsonl') and (s, f[:-len('.jsonl')]) not in counts: os.remove(os.path.join(OUT[s], f))
    for s in OUT:
        with open(os.path.join(OUT[s], 'excluded.json'), 'w', encoding='utf-8', newline='\n') as f: f.write(excluded_text(excluded[s]))
    for (s, fam), n in sorted(counts.items()): print('%-12s %-28s %6d documents' % (s, fam, n))
    for s in OUT: print('%-12s excluded (over %d bytes): %d' % (s, MAX_RECORD, len(excluded[s])))


def check():
    """Stream: one open shard per family, compared line by line with the generator."""
    open_files, bad, n, seen, excluded = {}, [], 0, set(), {s: [] for s in OUT}
    try:
        for s, fam, line in records():
            if size_of(line) > MAX_RECORD:
                excluded[s].append({'name': json.loads(line)['name'], 'family': fam, 'bytes': size_of(line)}); continue
            key = (s, fam)
            if key not in open_files:
                p = os.path.join(OUT[s], fam + '.jsonl')
                if not os.path.exists(p): sys.exit('corpora check: %s is missing (run publish_corpora.py)' % os.path.relpath(p, ROOT))
                open_files[key] = open(p, encoding='utf-8'); seen.add(key)
            have = open_files[key].readline().rstrip('\n')
            n += 1
            if have != line and len(bad) < 10: bad.append('%s/%s.jsonl line for %s' % (s, fam, json.loads(line)['name']))
            elif have != line: bad.append(None)
        for key, f in open_files.items():
            if f.readline(): bad.append('%s/%s.jsonl has lines the generator does not produce' % key)
    finally:
        for f in open_files.values(): f.close()
    for s in OUT:
        for f in sorted(os.listdir(OUT[s])):
            if f.endswith('.jsonl') and (s, f[:-len('.jsonl')]) not in seen: bad.append('%s/%s is a shard no family produces' % (s, f))
        p = os.path.join(OUT[s], 'excluded.json')
        if not os.path.exists(p) or open(p, encoding='utf-8').read() != excluded_text(excluded[s]):
            bad.append('%s/excluded.json differs from the generator' % s)
    if bad:
        for b in [b for b in bad if b][:10]: print('corpora check: differs: ' + b, file=sys.stderr)
        sys.exit('corpora check: %d published line(s) differ from the generator (run publish_corpora.py)' % len(bad))
    print('corpora check: %d documents published in %d shards and %d excluded, all as generated'
          % (n, len(seen), sum(len(v) for v in excluded.values())))


if __name__ == '__main__':
    check() if '--check' in sys.argv[1:] else write()
