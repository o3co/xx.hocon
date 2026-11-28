#!/usr/bin/env python3
"""Complexity probes for docs/resolution-model.md §10 (not fixtures).

Two shapes, each generated for a doubling series of N. They are written to a temporary
directory and resolved by the reference model, and the run times are printed with the
growth factor per doubling.

- fwd:     N fields `r_i = ${o.k_i}` written before a width-N object `o` layered over `o = ${base}`.
           Every lookup is restricted to one key, so the bound is O(N): factor ~2 per doubling.
- selfcat: `a = {}` then `a = ${a} {k_i = i}` written N times. Every entry below an object winner is live,
           so each look-back walk visits the whole history: O(N^2), factor ~4 per doubling.

The four implementations run the same shapes in their own benchmarks and must stay within
the same bound. A factor clearly above it (for example ~8 for selfcat) means a merge or a
substitute is being copied instead of shared (§10).

Usage: python3 generate/reference-model/perf_probes.py [--max-fwd 4000] [--max-selfcat 400]
"""
import importlib.util, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('resolution_model', os.path.join(HERE, 'resolution_model.py'))
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


def fwd(n):
    lines = ['r%d = ${o.k%d}' % (i, i) for i in range(n)]
    lines += ['base = {z = 0}', 'o = { %s }' % ', '.join('k%d = %d' % (i, i) for i in range(n)), 'o = ${base}']
    return '\n'.join(lines) + '\n'


def selfcat(n):
    return 'a = {}\n' + ''.join('a = ${a} {k%d = %d}\n' % (i, i) for i in range(n))


def run(name, gen, sizes, check):
    prev = None
    with tempfile.TemporaryDirectory() as d:
        for n in sizes:
            path = os.path.join(d, '%s-%d.conf' % (name, n))
            open(path, 'w').write(gen(n))
            t = time.perf_counter()
            result, _ = model.run_file(path)
            dt = time.perf_counter() - t
            if not check(result, n):
                print('ERROR: %s-%d gave a wrong result' % (name, n)); sys.exit(1)
            factor = '' if prev is None else '  x%.1f' % (dt / prev)
            print('%-8s N=%-6d %7.2f s%s' % (name, n, dt, factor))
            prev = dt


def main():
    args = sys.argv[1:]
    max_fwd = int(args[args.index('--max-fwd') + 1]) if '--max-fwd' in args else 4000
    max_sc = int(args[args.index('--max-selfcat') + 1]) if '--max-selfcat' in args else 400
    sys.setrecursionlimit(20000)
    run('fwd', fwd, [n for n in (500, 1000, 2000, 4000, 8000) if n <= max_fwd],
        lambda r, n: isinstance(r, dict) and r.get('r%d' % (n - 1)) == n - 1)
    run('selfcat', selfcat, [n for n in (50, 100, 200, 400, 800) if n <= max_sc],
        lambda r, n: isinstance(r, dict) and len(r['a']) == n)


if __name__ == '__main__':
    main()
