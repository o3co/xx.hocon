#!/usr/bin/env python3
"""lbStatus for the sibling gate (docs/resolution-model.md §12): how each pinned outcome relates to Lightbend.

The pinned outcomes (sibling-gate.json) are the reference model's, and every implementation must match
them on every document, whatever the label. The label only says what Lightbend 1.4.10 does there:

- `agrees`: the same outcome (strict: the same value, or an error; allowUnresolved: the same kind,
  error / resolved / unresolved), and for an error the same category;
- `agrees-except-category:#153`: both error, one a cycle, an unresolved substitution or NotResolved and
  the other another of these three (the categories Lightbend does not reliably tell apart, #153);
- `explained:<cite>`: a documented decision explains the difference: `explained:E23` (Lightbend's answer
  depends on key names and the model gives one of its answers: consistent with some Lightbend order,
  #163 samples whether E23's rules pick it), `explained:J8`, `explained:J10` (each found by rerunning
  the model with that rule switched off: Lightbend's outcome comes back);
- `no-oracle:lb-crash`: Lightbend throws BugOrBroken;
- `no-oracle:lb-name-dependent`: Lightbend's answer depends on key names and the model gives none of
  its answers (#163 samples their attribution to E23's rules);
- `unexplained:#NNN`: none of the above. Not contract: the pinned outcome may change in a later fix,
  which that issue tracks.

How it is computed, reproducibly:
1. `--docs DIR` writes each document, and each under 10 deterministic key renamings, with list files.
2. `make sibling-lightbend` runs Lightbend 1.4.10 on them (generate/src/main/java/SiblingLightbend.java,
   gradle task siblingLightbend) and `--collect DIR` stores the outcomes in sibling-lightbend.json
   (committed: one key per document and mode, for the original and each renaming).
3. `--write` computes the labels from sibling-lightbend.json and the current model and writes
   sibling-lbstatus.json; `--check` (in make generate-model-check) recomputes them and fails on any
   difference. The attributions to J8 and J10 rerun the model with that rule switched off: if Lightbend's
   outcome comes back, the rule explains the difference.

Usage (from the repository root):
  python3 generate/reference-model/sibling_lbstatus.py --docs DIR
  python3 generate/reference-model/sibling_lbstatus.py --collect DIR
  python3 generate/reference-model/sibling_lbstatus.py --write | --check
"""
import hashlib, importlib.util, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LB_FILE = os.path.join(HERE, 'sibling-lightbend.json')
STATUS_FILE = os.path.join(HERE, 'sibling-lbstatus.json')
RENAMINGS = 10

# Issues tracking each unexplained group (root-cause round, #67).
ISSUE_NAME_DEP = 163
ISSUES = {
    'strict value / Lightbend ResolveError': 157,
    'strict value / Lightbend value': 158,
    'strict value / Lightbend CycleError': 159,
    'strict error / Lightbend value': 160,
    'allowUnresolved cycle error / Lightbend loads': 161,
    'allowUnresolved other': 162,
    'error category beyond cycle / unresolved': 165,
}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


gate = load('sibling_gate', os.path.join(HERE, 'sibling_gate.py'))
model = gate.model
sys.setrecursionlimit(20000)

IDENT = re.compile(r'(?<![A-Za-z0-9_$"])([a-z][a-z0-9]*)(?![A-Za-z0-9_"])')


def renaming(text, i, j):
    """The j-th renaming of document i: every unquoted lower-case name, consistently (a key-name change
    that keeps the document order)."""
    toks = sorted(set(IDENT.findall(text)))
    r = random.Random(j * 1000003 + i); perm = list(toks); r.shuffle(perm)
    mp = {k: ('k' * (1 + r.randrange(3))) + v + '_' + str(r.randrange(100)) for k, v in zip(toks, perm)}   # '_' never occurs in a token: injective
    return IDENT.sub(lambda m: mp.get(m.group(1), m.group(1)), text), mp


def digest(v): return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()[:16]


def unmap(v, mp):
    inv = {b: a for a, b in mp.items()}
    if isinstance(v, dict): return {inv.get(k, k): unmap(x, mp) for k, x in v.items()}
    if isinstance(v, list): return [unmap(x, mp) for x in v]
    return v


def lb_key(result, au, mp=None):
    if result.startswith('ERR '):
        n = result[4:].split()[0].split('$')[-1]
        if n == 'BugOrBroken': return 'crash'
        if result.endswith(' cycle'): return 'error:CycleError'
        return 'error:' + {'UnresolvedSubstitution': 'ResolveError', 'WrongType': 'TypeError', 'Parse': 'parse'}.get(n, n)
    if result == 'TIMEOUT': return 'timeout'
    if result.startswith('CRASH '): return 'crash'
    if au: return 'resolved' if result.startswith('R ') else 'unresolved'
    v = json.loads(result)
    return 'value:' + digest(unmap(v, mp) if mp else v)


def model_key(text, au, m=None):
    """(key, message): the model's outcome as a key comparable with lb_key. A variant is stopped by a
    deterministic step cap (J8 off can recurse without bound), which gives 'crash', never a wall clock."""
    m = m or model
    if m is not model: m.STEPS[0] = 0; m.STEP_CAP[0] = 5000000
    try: return _model_key(text, au, m)
    except RecursionError: return 'crash', 'recursion'
    finally:
        if m is not model: m.STEP_CAP[0] = None


def _model_key(text, au, m):
    m.PHASE[0] = 'parse'; m.NOTES.clear(); del m.KEEP[:]
    try: root = m.parse_file('sibling.conf', text)
    except SyntaxError: return 'error:parse', 'parse'
    except m.HardError as e: return 'error:' + gate.category(str(e)), str(e)
    m.PHASE[0] = 'resolve'
    R = m.Resolver(root, {}, au)
    try:
        out = R.resolve_obj(root, m.View(), None)
        if au: return ('resolved' if out.is_resolved() else 'unresolved'), ''
        return 'value:' + digest(m.to_json(out)), ''
    except m.HardError as e: return 'error:' + gate.category(str(e)), str(e)
    except (m.ReEntry, RecursionError) as e: return 'crash', type(e).__name__


def variant(name):
    """The model with one decision switched off, to attribute a difference to it."""
    m = load('rm_' + name, os.path.join(HERE, 'resolution_model.py'))
    if name == 'no-J10':                              # a document list is not inert (§10.2 item 9, J10)
        orig = m.inert
        m.inert = lambda v: (v.built and m.resolved(v)) if isinstance(v, m.Lst) else orig(v)
    elif name == 'no-J8':                             # a created reference is marked by instance (§6.1, J8)
        m.Substituted.created_mark = lambda s, k: None
    return m


def label(text, mode, lb):
    au = mode == 'allowUnresolved'
    mk, msg = model_key(text, au)
    keys = lb[mode]
    l0 = keys[0]
    if mk == l0: return 'agrees'
    if l0 == 'crash': return 'no-oracle:lb-crash'
    # both error: a cycle, an unresolved substitution and NotResolved are the categories Lightbend does not
    # reliably tell apart (#153); any other pair (a type error, a parse error) is a real difference
    soft = {'error:CycleError', 'error:ResolveError', 'error:NotResolved'}
    if mk in soft and l0 in soft: return 'agrees-except-category:#153'
    answers = set(k for k in keys if k not in ('crash', 'timeout'))
    if len(answers) > 1:
        return 'explained:E23' if mk in answers else 'no-oracle:lb-name-dependent'
    for name, cite in (('no-J10', 'explained:J10'), ('no-J8', 'explained:J8')):
        if VARIANTS.setdefault(name, None) is None: VARIANTS[name] = variant(name)
        vk, _ = model_key(text, au, VARIANTS[name])
        if vk == l0: return cite
    if mk.startswith('error:') and l0.startswith('error:'):
        group = 'error category beyond cycle / unresolved'
    elif not au:
        group = 'strict %s / Lightbend %s' % ('value' if mk.startswith('value') else 'error',
                                              'value' if l0.startswith('value') else l0.split(':')[-1])
    else:
        group = ('allowUnresolved cycle error / Lightbend loads' if mk == 'error:CycleError' and l0 in ('resolved', 'unresolved')
                 else 'allowUnresolved other')
    if group not in ISSUES: raise SystemExit('sibling lbstatus: a new unexplained group %r: file an issue and add it to ISSUES' % group)
    return 'unexplained:#%d' % ISSUES[group]


VARIANTS = {}


def main():
    args = sys.argv[1:]
    docs = list(gate.documents())
    if args[:1] == ['--docs']:
        d = args[1]
        for j in range(RENAMINGS + 1):
            os.makedirs(os.path.join(d, 'r%d' % j), exist_ok=True)
        maps = {}
        lists = {j: [] for j in range(RENAMINGS + 1)}
        for i, (name, text) in enumerate(docs):
            for j in range(RENAMINGS + 1):
                t, mp = (text, None) if j == 0 else renaming(text, i, j)
                if mp: maps.setdefault(name, {})[j] = mp
                p = os.path.abspath(os.path.join(d, 'r%d' % j, name + '.conf'))
                open(p, 'w').write(t); lists[j].append(p)
        for j, l in lists.items(): open(os.path.join(d, 'r%d.txt' % j), 'w').write('\n'.join(l) + '\n')
        json.dump(maps, open(os.path.join(d, 'maps.json'), 'w'))
        print('sibling lbstatus: %d documents x %d variants written to %s' % (len(docs), RENAMINGS + 1, d)); return
    if args[:1] == ['--collect']:
        d = args[1]; maps = json.load(open(os.path.join(d, 'maps.json')))
        out = {name: {'strict': [], 'allowUnresolved': []} for name, _ in docs}
        for j in range(RENAMINGS + 1):
            for mode, au in (('strict', False), ('allowUnresolved', True)):
                for line in open(os.path.join(d, 'r%d-%s.tsv' % (j, 'au' if au else 'strict'))):
                    p, _, r = line.rstrip('\n').partition('\t')
                    name = os.path.basename(p)[:-5]
                    out[name][mode].append(lb_key(r, au, maps[name][str(j)] if j else None))
        bad = [(n, m) for n, v in out.items() for m, keys in v.items() if len(keys) != RENAMINGS + 1]
        if bad: sys.exit('sibling lbstatus: %d document/mode pairs lack Lightbend outcomes (e.g. %s): a run was cut short' % (len(bad), bad[0]))
        # kept compact: the original's outcome, then the other outcomes the renamings gave (usually none)
        for v in out.values():
            for mode, keys in v.items(): v[mode] = [keys[0]] + sorted(set(keys[1:]) - {keys[0]})
        with open(LB_FILE, 'w') as f:
            f.write('{"about": %s,\n "cases": {\n' % json.dumps('Lightbend 1.4.10 outcomes of the sibling-gate documents '
                    '(sibling_lbstatus.py; SiblingLightbend.java): per document and mode, the outcome of the document, '
                    'then the other outcomes %d key renamings of it gave' % RENAMINGS))
            f.write(',\n'.join('  %s: %s' % (json.dumps(n), json.dumps(out[n], sort_keys=True)) for n in sorted(out)))
            f.write('\n }\n}\n')
        print('sibling lbstatus: Lightbend outcomes collected in %s' % LB_FILE); return
    lb = json.load(open(LB_FILE))['cases']
    got = {name: {mode: label(text, mode, lb[name]) for mode in ('strict', 'allowUnresolved')} for name, text in docs}
    counts = {}
    for v in got.values():
        for mode, l in v.items(): counts.setdefault(mode, {}).setdefault(l, 0); counts[mode][l] += 1
    if '--write' in args:
        with open(STATUS_FILE, 'w') as f:
            json.dump({'about': 'lbStatus of each sibling-gate document and mode (sibling_lbstatus.py). Every implementation '
                                'matches the pinned outcome whatever the label; unexplained:#NNN is not contract.',
                       'counts': counts, 'cases': got}, f, indent=0, sort_keys=True)
            f.write('\n')
        print(json.dumps(counts, indent=1, sort_keys=True)); return
    old = json.load(open(STATUS_FILE))['cases']
    bad = [n for n in got if got[n] != old.get(n)]
    if bad: sys.exit('sibling lbstatus: %d labels changed (e.g. %s: %s -> %s); rerun --write and justify' % (len(bad), bad[0], old.get(bad[0]), got[bad[0]]))
    print('sibling lbstatus: %d documents x 2 modes, labels as committed' % len(got))


if __name__ == '__main__':
    main()
