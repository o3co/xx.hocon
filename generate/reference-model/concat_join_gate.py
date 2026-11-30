#!/usr/bin/env python3
"""The concatenation-join gate (docs/resolution-model.md §10.2 item 1): a concatenation's object joins build one
overlay, and its fields are folded join by join. That is a change of mechanism that must not change any
outcome, so this gate pins, per generated document, the outcome the model gave before it (main 9e4eac9, one
nested overlay per join) and fails unless the current model gives the same one.

Families, each built to exercise one property the fold must keep (fixed seeds, generated, not committed):
- `precedence`: overlapping keys, nested objects, a flagged object (F6) and F2 stops among the joined pieces;
- `lookback`: self-references and look-backs inside the joined pieces;
- `restriction`: restricted readers into the joined result, before and after it, through nested paths;
- `kept`: unresolved pieces and fields (allowUnresolved, §8.2) and a rule-0 conversion with kept items;
- `rule0`: §1.3 rule 0 conversions next to the joined objects;
- `duplicate`: the same object joined twice (item 9's skip, judged per join: a flat fold differs here);
- `armed`: rings of optional substitutions written twice whose values join objects, so the joins are
  charged while §10.3's limits are armed;
- `flagged`: the joined result over a scalar, a list or a string (F6 copies a resolved object as flagged),
  with the duplicate-join rings and readers into it.

The outcome of a document in a mode is a digest of: the value with its key order, flags and every entry of
every kept stack (or the full error text), and §10.3's lookups and weight. Usage:
  python3 generate/reference-model/concat_join_gate.py           # check (make generate-model-check)
  python3 generate/reference-model/concat_join_gate.py --write   # re-pin (a PR must justify a moved outcome)
"""
import hashlib, importlib.util, json, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PINNED = os.path.join(HERE, 'concat-join-gate.json')
spec = importlib.util.spec_from_file_location('resolution_model', os.path.join(HERE, 'resolution_model.py'))
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)
COUNT = 1000                                         # documents per family

FAMILIES = {
 'precedence': (['a = {k = 1, n {p = 1}}', 'b = {k = 2, n {q = 2}}', 'c = {k = 3, j = 3}', 'p = 5', 'p = {k = 9}',
                 'd = {n = 7}', 'e = {n {p = 0, q = 0}}'],
                ['${a}', '${b}', '${c}', '${p}', '${d}', '${e}', '{k = 4}', '{n {r = 4}}', '{}']),
 'lookback': (['a = {k = 1}', 'b = {j = ${?a.k}}', 'a = ${a} {m = ${a.k}}', 's = {x = 1}', 's = ${s} {y = ${?s.x}}'],
              ['${a}', '${b}', '${s}', '{z = ${?a.m}}', '{w = ${?x.k}}', '{v = ${?s.y}}', '{k = 5}']),
 'restriction': (['a = {k {v = 1}, u = 1}', 'b = {k {w = 2}}', 'c = {k = {v = 3}, t = ${?nope}}', 'r1 = ${x.k.v}',
                  'r2 = ${?x.k.w}', 'r3 = ${?x.u}', 'r4 = ${?x.t}'],
                 ['${a}', '${b}', '${c}', '{k {z = 0}}', '{u = 2}']),
 'kept': (['a = {k = ${missing}}', 'b = {k = 1, j = ${m2}}', 'n = {0 = ${missing}, 1 = 1}', 'c = {k = 2}'],
          ['${a}', '${b}', '${c}', '${?missing}', '{j = 3}', '{k = ${missing}}']),
 'rule0': (['n0 = {0 = a}', 'n1 = {1 = b}', 'n2 = {0 = c, foo = d}', 'l = [z]'],
           ['${n0}', '${n1}', '${n2}', '${l}', '[y]', '{2 = e}']),
}
RING_PIECES = ['${?a%d}', '{x = 1}', '{y = ${?a%d}}', '{z = [1, 2]}', '{k%d = 1}', '{w = "%d"}']


def documents():
    rng = random.Random(20261130)
    for fam, (lines, pieces) in FAMILIES.items():
        for i in range(COUNT):
            ls = rng.sample(lines, rng.randint(1, len(lines)))
            concat = ' '.join(rng.choice(pieces) for _ in range(rng.randint(2, 6)))
            pos = rng.randint(0, len(ls))
            doc = '\n'.join(ls[:pos] + ['x = ' + concat] + ls[pos:]) + '\n'
            if rng.random() < 0.3: doc += 'x = ${x} ' + rng.choice(pieces) + '\n'
            yield '%s_%04d' % (fam, i), doc
    for fam, pieces in (('duplicate', ['{k%d = 1}', '${?a%d}', '{y = ${?a%d}}', '${?a%d}']), ('armed', RING_PIECES)):
        for i in range(COUNT):
            n = rng.randint(2, 6)
            body = ' '.join(rng.choice(pieces) for _ in range(rng.randint(2, 5)))
            if fam == 'duplicate': body += ' ${?a%d}'                    # the same object joined twice
            if '${?a%d}' not in body: body = '${?a%d} ' + body
            lines = ['a%d = %s' % (j, body.replace('%d', str((j + 1) % n))) for j in range(n)]
            yield '%s_%04d' % (fam, i), '\n'.join(lines * 2) + '\n' + ('pad = [1, 1]\n' if rng.random() < 0.5 else '')
    pieces = ['{k%d = 1}', '${?a%d}', '{y = ${?a%d}}', '{z = {w = %d}}']
    for i in range(COUNT):
        n = rng.randint(2, 4)
        body = ' '.join(rng.choice(pieces) for _ in range(rng.randint(2, 5))) + ' ${?a%d}'
        lines = ['a%d = %s' % (j, body.replace('%d', str((j + 1) % n))) for j in range(n)]
        under = rng.choice(['5', '[1]', '"s"', '{}', 'true'])
        b = ['b = ' + under, 'b = ' + body.replace('%d', '1')]
        readers = rng.sample(['r1 = ${?b.y.k0}', 'r2 = ${?b.k1}', 'r3 = ${?b.y}', 'r4 = ${?b.z.w}'], rng.randint(0, 2))
        doc = lines + b + readers
        if rng.random() < 0.5: doc = doc[::-1] if rng.random() < 0.5 else readers + lines + b
        yield 'flagged_%04d' % i, '\n'.join(doc) + '\n'


def form(v):
    if isinstance(v, model.Scalar): return ['s', v.kind, v.v]
    if isinstance(v, model.Lst): return ['l'] + [form(i) for i in v.items]
    if isinstance(v, model.Obj): return ['o', v.flag] + [[k, [form(x) for x in f.stack]] for k, f in v.fields.items()]
    if isinstance(v, model.Unres): return ['u', form(v.src) if not v.pieces else [form(p) for p in v.pieces]]
    if isinstance(v, model.Subst): return ['subst', repr(v)]
    if isinstance(v, model.Concat): return ['concat'] + [form(p) for p in v.pieces]
    if isinstance(v, model.Partial): return ['stack'] + [form(x) for x in v.stack]
    return ['?', type(v).__name__]


def outcome(text, au):
    sys.setrecursionlimit(20000)
    model.PHASE[0] = 'parse'; model.NOTES.clear(); del model.KEEP[:]; model.INERT.clear()
    try: root = model.parse_file('concat-join.conf', text)
    except SyntaxError as e: return 'parse ' + str(e)
    except model.HardError as e: return 'ERR ' + str(e)
    model.PHASE[0] = 'resolve'
    R = model.Resolver(root, {}, au)
    try: r = 'value ' + json.dumps(form(R.resolve_obj(root, model.View(), None)))
    except model.HardError as e: r = 'ERR ' + str(e)
    except (model.ReEntry, RecursionError) as e: r = 'CRASH ' + type(e).__name__
    return hashlib.sha256(('%s|%d|%d' % (r, R.lookups, R.weight)).encode()).hexdigest()[:16]


def main():
    got = {name: [outcome(doc, False), outcome(doc, True)] for name, doc in documents()}
    if '--write' in sys.argv[1:]:
        with open(PINNED, 'w') as f:
            json.dump(got, f, indent=0, sort_keys=True); f.write('\n')
        print('concat-join gate: %d documents pinned' % len(got)); return
    with open(PINNED) as f: pinned = json.load(f)
    if set(pinned) != set(got): sys.exit('concat-join gate: the document set changed (a generator change?)')
    bad = [(n, m) for n in sorted(got) for m in (0, 1) if got[n][m] != pinned[n][m]]
    for n, m in bad[:20]: print('concat-join gate: %s (%s) moved' % (n, 'allowUnresolved' if m else 'strict'), file=sys.stderr)
    if bad: sys.exit('concat-join gate: %d outcome(s) moved of %d' % (len(bad), 2 * len(got)))
    print('concat-join gate: %d documents x 2 modes, all as pinned' % len(got))


if __name__ == '__main__':
    main()
