#!/usr/bin/env python3
"""The sibling gate: 5,000 mutations around the shapes that §10.2 items 8-10 once changed (docs/resolution-model.md §12).

The 40k fuzz corpus never met these shapes: §10.2 items 9 and 10 changed no document there, while a
mutation search around ts#249's repros found hundreds (rv159-rv162). This set is therefore part of the
parity gate. Each document is resolved twice, in strict mode and with allowUnresolved (§8.2), and the
outcome must equal the one pinned in sibling-gate.json:

- strict: a value (a digest of its canonical JSON), or the error category (§0, §12);
- allowUnresolved: a value (a digest of the kept form, every entry of every kept stack, in order), or
  the error category.

When the file was written, every pinned outcome was the round-2 model's (main 7e50a01, before §10.2
items 6-10), so the gate also says "items 6-10 change no outcome here". A change that moves an outcome
must update the file in the same PR and say why (`--write`).

The documents are generated, not committed: a fixed seed and the five seed documents below. The file
records a digest of every document, so a change to the generator is caught before any outcome is read.

Usage (from the repository root):
  python3 generate/reference-model/sibling_gate.py           # check (make generate-model-check)
  python3 generate/reference-model/sibling_gate.py --write   # pin the current outcomes
  python3 generate/reference-model/sibling_gate.py --dump DIR  # write the documents to DIR, to run elsewhere
"""
import hashlib, importlib.util, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PINNED = os.path.join(HERE, 'sibling-gate.json')
spec = importlib.util.spec_from_file_location('resolution_model', os.path.join(HERE, 'resolution_model.py'))
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)

# ts#249's repros: (a) A and B, (b) C, (d) F (rv159-rv162), and (c) E2 (limit_probes kept_duplicate_object).
SEEDS = {
    'A': ['c = ${b.x}', 'b.x.z = ${?b}', 'b.x.z = {}', 'b = ${b.x.z}'],
    'B': ['z = ${?b.x.y}', 'a = {x = {y = ${?b.x.y}}}', 'b.x.y = {x = ${a}}', 'b = ${a}', 'a = ${a}'],
    'C': ['b.x = ${?a.x}', 'b.x.y = ${b.x}', 'c.x = ${b.x.y}', 'c = ${?b.x.y}', 'b.x.y += ${?c.x.y}', 'a.x = [[]]'],
    'F': ['r = ${q.n.p}', 'q = ${a}', 'a = 5', 'a { n { p = 1 } }', 'a.n.z = ${c}', 'c = 7'],
    'E2': ['b = ${missing}', 'b = {x=1}', 'a = ${b}', 'a = ${b}'],
}
KEYS = ['a', 'b', 'c', 'z']
SUB = ['x', 'y', 'z']
VALS = ['{}', '[]', '[[]]', '1', '{x = 1}', '{y = {}}']
COUNT = 5000


def rpath(r):
    return '.'.join([r.choice(KEYS)] + [r.choice(SUB) for _ in range(r.choice([0, 1, 1, 2]))])


def mutate(r, lines):
    """One to three edits: delete, duplicate or swap a line; toggle `?`; retarget a substitution; change
    a key path, a value or an operator; insert an assignment."""
    lines = list(lines)
    for _ in range(r.randint(1, 3)):
        op = r.randrange(9); i = r.randrange(len(lines)); l = lines[i]
        if op == 0 and len(lines) > 2: del lines[i]
        elif op == 1: lines.insert(r.randrange(len(lines) + 1), l)
        elif op == 2:
            j = r.randrange(len(lines)); lines[i], lines[j] = lines[j], lines[i]
        elif op == 3: lines[i] = re.sub(r'\$\{(\??)', lambda m: '${' + ('' if m.group(1) else '?'), l, count=1)
        elif op == 4: lines[i] = re.sub(r'\$\{\??[a-z.]+\}', lambda m: '${' + ('?' if '?' in m.group(0) else '') + rpath(r) + '}', l, count=1)
        elif op == 5:
            m = re.match(r'^([a-z.]+)(\s*(\+?=|:|\{).*)$', l)
            if m: lines[i] = rpath(r) + m.group(2)
        elif op == 6:
            m = re.match(r'^([a-z.]+)\s*(\+?=|:)\s*(.*)$', l)
            if m: lines[i] = '%s %s %s' % (m.group(1), m.group(2), r.choice(VALS + ['${%s%s}' % (r.choice(['', '?']), rpath(r))]))
        elif op == 7:
            m = re.match(r'^([a-z.]+)\s*(\+?=|:)\s*(.*)$', l)
            if m: lines[i] = '%s %s %s' % (m.group(1), r.choice(['=', '+=', ':']), m.group(3))
        else: lines.insert(r.randrange(len(lines) + 1), '%s = %s' % (rpath(r), r.choice(VALS + ['${?%s}' % rpath(r), '${%s}' % rpath(r)])))
    return lines


def documents():
    r = random.Random(7); names = list(SEEDS); seen = set(); k = 0
    while k < COUNT:
        s = names[k % len(names)]
        d = '\n'.join(mutate(r, SEEDS[s])) + '\n'
        if d in seen: continue
        seen.add(d); yield '%s_%05d' % (s, k), d; k += 1


def digest(text): return hashlib.sha256(text.encode()).hexdigest()[:16]


def category(message):
    """The error category (§0): the deferred-resolution fixture vocabulary, ResolutionLimit, parse."""
    if message.startswith('parse'): return 'parse'
    if message.startswith(model.LIMIT_ERROR): return 'ResolutionLimit'
    if 'part of a cycle' in message: return 'CycleError'
    head = message.split(':')[0]
    return {'UnresolvedSubstitution': 'ResolveError', 'WrongType': 'TypeError', 'NotResolved': 'NotResolved'}.get(head, 'OTHER ' + message[:60])


def kept_form(v):
    if isinstance(v, model.Scalar): return v.v
    if isinstance(v, model.Lst): return [kept_form(i) for i in v.items]
    if isinstance(v, model.Obj): return {k: [kept_form(x) for x in f.stack] for k, f in v.fields.items()}
    if isinstance(v, model.Unres): return ['unresolved', kept_form(v.src) if not v.pieces else [kept_form(p) for p in v.pieces]]
    if isinstance(v, model.Subst): return ['subst', repr(v)]                   # ${?a.b}: no instance address
    if isinstance(v, model.Concat): return ['concat'] + [kept_form(p) for p in v.pieces]
    if isinstance(v, model.Partial): return ['stack'] + [kept_form(x) for x in v.stack]
    return ['?', type(v).__name__]


def outcome(text, allow_unresolved):
    sys.setrecursionlimit(20000)
    model.PHASE[0] = 'parse'; model.NOTES.clear(); del model.KEEP[:]
    try: root = model.parse_file('sibling.conf', text)
    except SyntaxError: return 'ERR parse'
    except model.HardError as e: return 'ERR ' + category(str(e))
    model.PHASE[0] = 'resolve'
    R = model.Resolver(root, {}, allow_unresolved)
    try:
        out = R.resolve_obj(root, model.View(), None)
        v = kept_form(out) if allow_unresolved else model.to_json(out)
    except model.HardError as e: return 'ERR ' + category(str(e))
    except (model.ReEntry, RecursionError) as e: return 'CRASH ' + type(e).__name__
    return 'value ' + digest(json.dumps(v, sort_keys=True))


def main():
    args = sys.argv[1:]
    if args[:1] == ['--dump']:
        os.makedirs(args[1], exist_ok=True)
        for name, d in documents():
            with open(os.path.join(args[1], name + '.conf'), 'w') as f: f.write(d)
        return
    got = {name: [digest(d), outcome(d, False), outcome(d, True)] for name, d in documents()}
    if '--write' in args:
        with open(PINNED, 'w') as f:
            json.dump({'about': 'Pinned outcomes of generate/reference-model/sibling_gate.py (docs/resolution-model.md §12): '
                                '[document digest, strict outcome, allowUnresolved outcome]. Written from the round-2 model '
                                "(7e50a01)'s outcomes, which the current model reproduces on every document.",
                       'cases': got}, f, indent=0, sort_keys=True)
            f.write('\n')
        print('sibling gate: %d documents pinned' % len(got)); return
    pinned = json.load(open(PINNED))['cases']
    if set(pinned) != set(got): sys.exit('sibling gate: the document set differs from sibling-gate.json')
    gen = [n for n in got if got[n][0] != pinned[n][0]]
    if gen: sys.exit('sibling gate: %d generated documents differ from the pinned ones (e.g. %s): the generator changed' % (len(gen), gen[0]))
    bad = [(n, mode, pinned[n][i], got[n][i]) for n in sorted(got) for i, mode in ((1, 'strict'), (2, 'allowUnresolved')) if got[n][i] != pinned[n][i]]
    for n, mode, want, have in bad[:20]: print('sibling gate: %s (%s): pinned %s, the model gives %s' % (n, mode, want, have), file=sys.stderr)
    if bad: sys.exit('sibling gate: %d outcome(s) changed of %d (run with --dump DIR to get the documents)' % (len(bad), 2 * len(got)))
    print('sibling gate: %d documents x 2 modes, all as pinned' % len(got))


if __name__ == '__main__':
    main()
