#!/usr/bin/env python3
"""Complexity probes for docs/resolution-model.md §10.2 (not fixtures).

Each shape is generated for a doubling series of N, written to a temporary directory and
resolved by the reference model. The script prints the CPU time (the best of three runs)
and the growth factor per doubling.

| shape         | document                                                                 | bound  | factor |
| fwd           | N readers `r_i = ${o.k_i}` before a width-N object `o` over `o = ${base}` | O(N)   | ~2     |
| fwd_deep      | the same, two levels deep: `r_i = ${o.k_i.v}`                             | O(N)   | ~2     |
| fwd_subst     | N readers `r_i = ${o.k_i}` with `o = ${base}`, base a width-N unresolved  | O(N)   | ~2     |
| selfcat       | `a = {}` then `a = ${a} {k_i = i}` written N times                         | O(N^2) | ~4     |
| pluseq_merged | `d { x = [] }`, `c = ${d}`, then `c { x += i }` written N times            | O(N^2) | ~4     |
| subst_patch   | N readers `r_i = ${p.k_i.v}`, `p = ${o}`, o width-N with one unresolved key | O(N)   | ~2     |
| subst_overlay | the same readers, `p = ${o}`, `o = ${base}` / `o { u = ${?nope} }`         | O(N)   | ~2     |
| shared_overlay| N levels `o_i = ${o_(i-1)}` written twice (each level merges one object twice) | O(N^2) | ~4     |
| selfcat_large | selfcat at larger N: an overlay lists keys once, through §5.5 wrappers (item 6) | O(N^2) | ~4 |
| chain_override | `b_i = ${b_(i-1)} { x = i }`, N levels (item 6)                             | O(N)   | ~2     |
| chain_override_rev | the same chain written top-down (item 6)                                | O(N)   | ~2     |
| subst_patch_nested | N readers `r_i = ${p.a.k_i.v}`, `p = ${o}`, `o.a` width-N, one unresolved (item 7) | O(N) | ~2 |
| subst_overlay_nested | the same with `o.a` an overlay: `o { a = ${base} }` / `o { a { u = ${?nope} } }` (item 7) | O(N) | ~2 |
| many_writes   | `k = [${?u}]` written N times (item 8)                                      | O(N)   | ~2     |
| nested_writes | `a.k = [${?u}]` written N times: F5 at parse time (item 8)                  | O(N)   | ~2     |
| path_widen    | `a.k_i = i` for N keys: F5 at parse time (item 8)                           | O(N)   | ~2     |
| list_alias_chain | `${?o.x.y}` first, `t0 = [${r}]`, `t_i = ${t_(i-1)}` written twice, N levels (item 9) | O(N^2) at most | |
| obj_alias_chain | the same through objects: `s0 = {x = [${r}]}`, `s_i = ${s_(i-1)}` written twice (item 9) | O(N^2) at most | |
| deep_path     | one reader `${a.k.k...}` of an N-level object (item 10)                     | O(N)   | ~2     |

Duplicated per level (item 9; `dup_*`): an alias chain `s_i = ${s_(i-1)}` written twice per level over a base
`s0`, read through `${?s_N.x.y}` (an object base) or `${?o.x.y}` with `o = {x = ${s_N}}` (a list base), with the
reader written first or last, in strict mode and under allowUnresolved. These rows count steps (stack entries
walked and the entries folded by a walk, an overlay and a lookup through a partial stack: `STEPS` in the model), which is deterministic:
- `bounded`: an inert base (`{x = [${r}]}`, `[${r}]`). The steps must grow at most O(N^2) (factor <= 4.5 per
  doubling, N = 8 to 128); a run past 200 N^2 + 2000 steps is stopped, so an exponential model fails fast.
- `accepted`: a list kept unresolved under allowUnresolved (`[${missing}]`): a kept form is kept per copy,
  as Lightbend writes it, so it doubles per level; an acyclic expansion of the go.hocon#227 class.
- `pending`: a base that is not inert (a field holding a substitution, a look-back or a concatenation).
  Item 9 folds such a copy again, so the steps double per level. Whether that is an accepted cost is
  pending (PENDING_NON_INERT below); until then these rows are printed, not checked.

The four implementations run the same shapes in their own benchmarks and must stay within
the same bounds. A factor clearly above them means a merge, a restricted object or a
substitute is being copied instead of shared (§10.2).

Usage: python3 generate/reference-model/perf_probes.py [--quick] [--dup] [name ...]
"""
import importlib.util, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('resolution_model', os.path.join(HERE, 'resolution_model.py'))
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)

SHAPES = {
    'fwd': (lambda n: ''.join('r%d = ${o.k%d}\n' % (i, i) for i in range(n))
            + 'base = {z = 0}\no = { %s }\no = ${base}\n' % ', '.join('k%d = %d' % (i, i) for i in range(n)),
            lambda r, n: r['r%d' % (n - 1)] == n - 1, (1000, 2000, 4000), (500, 1000)),
    'fwd_deep': (lambda n: ''.join('r%d = ${o.k%d.v}\n' % (i, i) for i in range(n))
                 + 'base = {z = 0}\no = { %s }\no = ${base}\n' % ', '.join('k%d { v = %d }' % (i, i) for i in range(n)),
                 lambda r, n: r['r%d' % (n - 1)] == n - 1, (1000, 2000, 4000), (500, 1000)),
    'fwd_subst': (lambda n: ''.join('r%d = ${o.k%d}\n' % (i, i) for i in range(n))
                  + 'base = { %s }\no = ${base}\n' % ', '.join('k%d = ${?u%d}1' % (i, i) for i in range(n)),
                  lambda r, n: r['r%d' % (n - 1)] == 1, (1000, 2000, 4000), (500, 1000)),
    'selfcat': (lambda n: 'a = {}\n' + ''.join('a = ${a} {k%d = %d}\n' % (i, i) for i in range(n)),
                lambda r, n: len(r['a']) == n, (100, 200, 400), (50, 100)),
    'pluseq_merged': (lambda n: 'd { x = [] }\nc = ${d}\n' + ''.join('c { x += %d }\n' % i for i in range(n)),
                      lambda r, n: r['c']['x'] == [n - 1], (200, 400, 800), (100, 200)),  # as Lightbend: each += is a single-entry slot
    # §10.2 item 5: each reader's restricted result is a new patch / overlay; asking whether it is
    # resolved must not build its field map (that made both O(N^2))
    'subst_patch': (lambda n: ''.join('r%d = ${p.k%d.v}\n' % (i, i) for i in range(n))
                    + 'p = ${o}\no = { u = ${?nope}, %s }\n' % ', '.join('k%d { v = %d }' % (i, i) for i in range(n)),
                    lambda r, n: r['r%d' % (n - 1)] == n - 1, (1000, 2000, 4000), (500, 1000)),
    'subst_overlay': (lambda n: ''.join('r%d = ${p.k%d.v}\n' % (i, i) for i in range(n))
                      + 'p = ${o}\no = ${base}\no { u = ${?nope} }\nbase = { %s }\n' % ', '.join('k%d { v = %d }' % (i, i) for i in range(n)),
                      lambda r, n: r['r%d' % (n - 1)] == n - 1, (1000, 2000, 4000), (500, 1000)),
    # §10.2 item 5: a resolved or repeated overlay layer is not walked again (exponential before)
    'shared_overlay': (lambda n: '\n'.join(['r = ${alias.k.v}', 'alias = ${t}', 't = { w = ${?other}, k { v = 0 } }',
                                             't = ${o%d}' % n, 'o0 = { u = ${?nope} }', 'o1 = ${o0}', 'o1 { u = 1 }']
                                            + ['o%d = ${o%d}' % (i, i - 1) for i in range(2, n + 1) for _ in range(2)]) + '\n',
                       lambda r, n: r['r'] == 0, (100, 200, 400), (50, 100)),
    # §10.2 item 6: listing an overlay's keys walks through §5.5 wrappers (O(N^3) at large N otherwise)
    'selfcat_large': (lambda n: 'a = {}\n' + ''.join('a = ${a} {k%d = %d}\n' % (i, i) for i in range(n)),
                      lambda r, n: len(r['a']) == n, (400, 800, 1600), (200, 400)),
    # §10.2 item 7: a patch answers "carries ignored fallbacks" without a field map
    'subst_patch_nested': (lambda n: ''.join('r%d = ${p.a.k%d.v}\n' % (i, i) for i in range(n))
                           + 'p = ${o}\no = { a = { u = ${?nope}, %s } }\n' % ', '.join('k%d { v = %d }' % (i, i) for i in range(n)),
                           lambda r, n: r['r%d' % (n - 1)] == n - 1, (1000, 2000, 4000), (500, 1000)),
    # §10.2 item 8: parse-time writes to one key do not copy its stack
    'many_writes': (lambda n: 'k = [${?u}]\n' * n, lambda r, n: r['k'] == [], (7000, 14000, 28000), (3500, 7000)),
    'chain_override': (lambda n: 'b0 = {x = 0}\n' + ''.join('b%d = ${b%d} { x = %d }\n' % (i, i - 1, i) for i in range(1, n)),
                       lambda r, n: r['b%d' % (n - 1)] == {'x': n - 1}, (1000, 2000, 4000), (500, 1000)),
    'chain_override_rev': (lambda n: ''.join('b%d = ${b%d} { x = %d }\n' % (i, i - 1, i) for i in range(n - 1, 0, -1)) + 'b0 = {x = 0}\n',
                           lambda r, n: r['b%d' % (n - 1)] == {'x': n - 1}, (500, 1000, 2000), (250, 500)),   # depth N: the model's recursion limit
    'subst_overlay_nested': (lambda n: ''.join('r%d = ${p.a.k%d.v}\n' % (i, i) for i in range(n))
                             + 'p = ${o}\no { a = ${base} }\no { a { u = ${?nope} } }\nbase = { %s }\n' % ', '.join('k%d { v = %d }' % (i, i) for i in range(n)),
                             lambda r, n: r['r%d' % (n - 1)] == n - 1, (1000, 2000, 4000), (500, 1000)),
    'nested_writes': (lambda n: 'a.k = [${?u}]\n' * n, lambda r, n: r['a'] == {'k': []}, (7000, 14000, 28000), (3500, 7000)),
    'path_widen': (lambda n: ''.join('a.k%d = %d\n' % (i, i) for i in range(n)), lambda r, n: len(r['a']) == n, (4000, 8000, 16000), (2000, 4000)),
    # §10.2 item 9: no value is folded under itself (2^N entries otherwise, strict mode too)
    'list_alias_chain': (lambda n: 'z = ${?o.x.y}\nt0 = [${r}]\nr = 5\n' + ''.join('t%d = ${t%d}\nt%d = ${t%d}\n' % (i, i - 1, i, i - 1) for i in range(1, n + 1))
                         + 'o = {x = ${t%d}}\n' % n, lambda r, n: 'z' not in r and r['o'] == {'x': [5]}, (100, 200, 400), (50, 100)),
    'obj_alias_chain': (lambda n: 'z = ${?o.x.y}\ns0 = {x = [${r}]}\nr = 5\n' + ''.join('s%d = ${s%d}\ns%d = ${s%d}\n' % (i, i - 1, i, i - 1) for i in range(1, n + 1))
                        + 'o = ${s%d}\n' % n, lambda r, n: 'z' not in r and r['o'] == {'x': [5]}, (100, 200, 400), (50, 100)),
    # §10.2 item 10: one reader of an N-level path is looked up once per level
    'deep_path': (lambda n: 'z = ${%s}\na = %s1%s\n' % ('.'.join(['a'] + ['k'] * n), '{k = ' * n, '}' * n),
                  lambda r, n: r['z'] == 1, (400, 800, 1600), (200, 400)),
}

# §10.2 item 9, duplicated per level (see the docstring). Base kind -> (base line, inert).
DUP_BASES = {
    'obj_inert': ('s0 = {x = [${r}]}', True),
    'list_inert': ('s0 = [${r}]', True),
    'obj_subst': ('s0 = {x = [${r}], w = ${r}}', False),
    'obj_lookback': ('s0 = {x = [${r}], w = ${?s0.x}}', False),
    'obj_concat': ('s0 = {x = [${r}], w = "a"${r}}', False),
    # a list kept unresolved under allowUnresolved: a kept form, kept per copy as Lightbend writes it
    # (§10.2 item 9); an accepted acyclic expansion (go.hocon#227 class), printed, not checked
    'list_kept': ('s0 = [${missing}]', None),
}
PENDING_NON_INERT = True        # §10.2 item 9 non-inert duplicates: accepted exponential cost or not, pending (2)


def dup_document(base, n, reader_first):
    line, _ = DUP_BASES[base]
    reader = 'z = ${?s%d.x.y}\n' % n if base.startswith('obj') else 'z = ${?o.x.y}\n'
    body = line + '\nr = 5\n' + ''.join('s%d = ${s%d}\ns%d = ${s%d}\n' % (i, i - 1, i, i - 1) for i in range(1, n + 1))
    if base.startswith('list'): body += 'o = {x = ${s%d}}\n' % n
    return reader + body if reader_first else body + reader


def dup_rows():
    for base, (_, inert) in DUP_BASES.items():
        for reader_first in (True, False):
            for au in ((True,) if inert is None else (False, True)):
                yield ('dup_%s_%s_%s' % (base, 'reader_first' if reader_first else 'reader_last', 'au' if au else 'strict'),
                       base, reader_first, au, inert)


def steps(text, au, cap=None):
    """(steps, result): the steps counted, or None when they passed `cap`."""
    model.STEPS[0] = 0; model.STEP_CAP[0] = cap
    try: result, _ = model.run_file('probe.conf', {}, au, text=text)
    finally: model.STEP_CAP[0] = None
    if isinstance(result, str) and result.startswith('ERR step cap'): return None, result
    return model.STEPS[0], result


def dup_main(quick, only):
    bad = 0
    for name, base, reader_first, au, inert in dup_rows():
        if only and name not in only: continue
        if inert: sizes = (8, 16, 32) if quick else (8, 16, 32, 64, 128)
        else: sizes = (8, 10) if quick else (8, 10, 12, 14)
        prev, line = None, []
        for n in sizes:
            # an inert row must stay O(N^2): a run past 200 N^2 + 2000 steps stops and fails, so an
            # exponential model fails fast instead of hanging
            k, result = steps(dup_document(base, n, reader_first), au, 200 * n * n + 2000 if inert else None)
            if k is None:
                line.append('N=%d over the O(N^2) cap' % n); bad += 1; break
            # the value: the chain resolves (strict, or allowUnresolved with r defined); a kept list stays kept
            ok = isinstance(result, dict) if inert is not None else (isinstance(result, str) and result.startswith('ERR unresolved in output'))
            if not ok: line.append('N=%d WRONG RESULT %s' % (n, str(result)[:60])); bad += 1; break
            line.append('N=%d %d' % (n, k) + ('' if prev is None else ' (x%.1f)' % (k / prev)))
            if inert and prev is not None and k > 4.5 * prev: bad += 1
            prev = k
        group = ('bounded O(N^2)' if inert else 'accepted (go.hocon#227)' if inert is None
                 else 'pending (2)' if PENDING_NON_INERT else 'accepted exponential')
        print('%-38s %-24s steps: %s' % (name, group, ', '.join(line)), flush=True)
    return bad


def main():
    quick = '--quick' in sys.argv[1:]
    only = [a for a in sys.argv[1:] if not a.startswith('--')]
    sys.setrecursionlimit(100000)
    if '--dup' in sys.argv[1:] or not only or any(o.startswith('dup_') for o in only):
        bad = dup_main(quick, [o for o in only if o.startswith('dup_')])
        if bad: print('ERROR: %d bounded duplicated-per-level row(s) grew faster than O(N^2)' % bad); sys.exit(1)
        if '--dup' in sys.argv[1:]: return
    with tempfile.TemporaryDirectory() as d:
        for name, (gen, check, sizes, quick_sizes) in SHAPES.items():
            if only and name not in only: continue
            prev = None
            for n in (quick_sizes if quick else sizes):
                path = os.path.join(d, '%s-%d.conf' % (name, n))
                open(path, 'w').write(gen(n))
                best = None
                for _ in range(3):
                    t = time.process_time()
                    result, _ = model.run_file(path)
                    dt = time.process_time() - t
                    best = dt if best is None else min(best, dt)
                if not isinstance(result, dict) or not check(result, n):
                    print('ERROR: %s N=%d gave a wrong result: %s' % (name, n, str(result)[:100])); sys.exit(1)
                print('%-14s N=%-6d %7.2f s cpu%s' % (name, n, best, '' if prev is None else '  x%.1f' % (best / prev)), flush=True)
                prev = best


if __name__ == '__main__':
    main()
