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

The four implementations run the same shapes in their own benchmarks and must stay within
the same bounds. A factor clearly above them means a merge, a restricted object or a
substitute is being copied instead of shared (§10.2).

Usage: python3 generate/reference-model/perf_probes.py [--quick]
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


def main():
    quick = '--quick' in sys.argv[1:]
    only = [a for a in sys.argv[1:] if not a.startswith('--')]
    sys.setrecursionlimit(100000)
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
