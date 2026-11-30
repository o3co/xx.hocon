#!/usr/bin/env python3
"""Publish the sibling set and the concatenation-join set as a fetched corpus (testdata/model-corpora/sibling-set/,
testdata/model-corpora/concat-join-set/), for the implementations' CI to fetch with `make testdata` and run.
They sit outside testdata/hocon/, whose groups every implementation's runner reads as .conf fixture groups.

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
OUT = {'sibling': os.path.join(ROOT, 'testdata', 'model-corpora', 'sibling-set'),
       'concat-join': os.path.join(ROOT, 'testdata', 'model-corpora', 'concat-join-set')}
CATEGORIES = {'parse', 'ResolveError', 'CycleError', 'NotResolved', 'TypeError', 'ResolutionLimit'}   # the READMEs'
ALLOWED = {'README.md', 'excluded.json'}       # with the <family>.jsonl shards, the only files in a group


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + '.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


sg = load('sibling_gate')            # its model evaluates both sets: one model, one definition of the fields
cj = load('concat_join_gate')        # only its documents() are used


def records():
    """(set, family, name, line) for every document, sibling set first, in generator order."""
    status = json.load(open(sg.LBSTATUS))['cases']
    def rec(name, fam, doc, extra):
        e = sg.plain(doc)
        for mode in ('strict', 'allowUnresolved'):          # never publish a category the READMEs do not define
            if e[mode]['outcome'] == 'error' and e[mode]['category'] not in CATEGORIES:
                sys.exit('publish: %s (%s): category %r is not one of %s' % (name, mode, e[mode]['category'], sorted(CATEGORIES)))
        r = {'name': name, 'family': fam, 'document': doc}
        r.update(extra); r['strict'] = e['strict']; r['allowUnresolved'] = e['allowUnresolved']
        return json.dumps(r, ensure_ascii=False)
    for name, doc in sg.documents():
        fam = sg.family_of(name)
        yield 'sibling', fam, name, rec(name, fam, doc, {'lbStatus': {m: status[name][m] for m in ('strict', 'allowUnresolved')}})
    for name, doc in cj.documents():
        fam = name.rsplit('_', 1)[0]
        yield 'concat-join', fam, name, rec(name, fam, doc, {})


def published():
    """The records split into the published lines and, per set, the excluded ones (name, family, bytes)."""
    excluded = {s: [] for s in OUT}
    def lines():
        for s, fam, name, line in records():
            n = len(line.encode('utf-8'))
            if n > MAX_RECORD: excluded[s].append({'name': name, 'family': fam, 'bytes': n})
            else: yield s, fam, name, line
    return lines(), excluded


def excluded_text(entries):
    return json.dumps(entries, indent=1, ensure_ascii=False) + '\n'


def write():
    files, counts = {}, {}
    lines, excluded = published()
    try:
        for s, fam, _, line in lines:
            key = (s, fam)
            if key not in files:
                os.makedirs(OUT[s], exist_ok=True)
                files[key] = open(os.path.join(OUT[s], fam + '.jsonl'), 'w', encoding='utf-8', newline='\n')
            files[key].write(line + '\n'); counts[key] = counts.get(key, 0) + 1
    finally:
        for f in files.values(): f.close()
    for s in OUT:
        for f in os.listdir(OUT[s]):                       # a shard no family writes any more is stale
            if f.endswith('.jsonl') and (s, f[:-len('.jsonl')]) not in counts: os.remove(os.path.join(OUT[s], f))
        with open(os.path.join(OUT[s], 'excluded.json'), 'w', encoding='utf-8', newline='\n') as f: f.write(excluded_text(excluded[s]))
    for (s, fam), n in sorted(counts.items()): print('%-12s %-28s %6d documents' % (s, fam, n))
    for s in OUT: print('%-12s excluded (over %d bytes): %d' % (s, MAX_RECORD, len(excluded[s])))


def check():
    """Stream: one open shard per family, compared line by line with the generator; then the exclusion lists
    and the files present in each group."""
    open_files, bad, n = {}, [], 0
    lines, excluded = published()
    try:
        for s, fam, name, line in lines:
            key = (s, fam)
            if key not in open_files:
                p = os.path.join(OUT[s], fam + '.jsonl')
                if not os.path.exists(p): sys.exit('corpora check: %s is missing (run publish_corpora.py)' % os.path.relpath(p, ROOT))
                open_files[key] = open(p, encoding='utf-8')
            n += 1
            if open_files[key].readline().rstrip('\n') != line: bad.append('%s/%s.jsonl: the line for %s' % (s, fam, name))
        for (s, fam), f in open_files.items():
            if f.readline(): bad.append('%s/%s.jsonl: lines the generator does not produce' % (s, fam))
    finally:
        for f in open_files.values(): f.close()
    for s in OUT:
        for f in sorted(os.listdir(OUT[s])):
            if f.endswith('.jsonl'):
                if (s, f[:-len('.jsonl')]) not in open_files: bad.append('%s/%s: a shard no family produces' % (s, f))
            elif f not in ALLOWED: bad.append('%s/%s: a file the generator does not write' % (s, f))
        p = os.path.join(OUT[s], 'excluded.json')
        if not os.path.exists(p) or open(p, encoding='utf-8').read() != excluded_text(excluded[s]):
            bad.append('%s/excluded.json differs from the generator' % s)
    if bad:
        for b in bad[:10]: print('corpora check: differs: ' + b, file=sys.stderr)
        sys.exit('corpora check: %d difference(s) from the generator (run publish_corpora.py)' % len(bad))
    print('corpora check: %d documents published in %d shards and %d excluded, all as generated'
          % (n, len(open_files), sum(len(v) for v in excluded.values())))


if __name__ == '__main__':
    check() if '--check' in sys.argv[1:] else write()
