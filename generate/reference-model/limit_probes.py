#!/usr/bin/env python3
"""Probes for the limits after a cycle break and for the size of a value, docs/resolution-model.md §10.3
and §10.4 [o3co] (not fixtures).

Each shape is generated here, so no large file is committed. For each one the script prints the
document's value count V, the weight budget B = 10,000 x V, the lookups and the weight counted while
armed, the CPU time, and the outcome, and it checks the outcome the shape must have:

- `loads`: the resolve succeeds (a large or tangled config that a limit must not reject);
- `limit`: the resolve fails with "resolution limit exceeded after a cycle break" (a runaway that
  Lightbend 1.4.10 runs for minutes or until it is out of memory);
- `size`: the resolve fails with "resolved value too large" (§10.4). Each doubling shape comes as the last
  length that loads and the first that fails, and as one of 60 doublings, which ends only
  if the check comes before the value is built.

A shape may also pin the weight counted while armed, where the weight is what is being checked; the
outcome and the weight must then both match (a
kept form's entries under allowUnresolved: §10.2 item 9, §11 J10).

The four implementations run the same shapes in their own tests and must give the same outcomes,
measured with their host's or their own nesting-depth guard lifted: such a guard (py's ParseError at
about 250 levels under Python's default recursion limit) is per implementation and outside §10.3.
This script raises Python's recursion limit for the same reason. Shapes marked allowUnresolved are
resolved with §8.2 on and are not written out (an unresolved value has no JSON form).

Usage: python3 generate/reference-model/limit_probes.py [--quick] [name ...]
"""
import importlib.util, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('resolution_model', os.path.join(HERE, 'resolution_model.py'))
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


def dense(k):                      # k keys, each reading all k, written twice
    refs = ''.join('${?k%d}' % j for j in range(1, k + 1))
    return ''.join('k%d = %s\n' % (i, refs) for i in range(1, k + 1)) * 2


def ring(n, body):                 # a_i = body(a_(i+1)), written twice
    return ''.join(('a%d = ' + body + '\n') % ((i,) + ((i + 1) % n,) * body.count('%d')) for i in range(n)) * 2


def wide(w):                       # a two-key cycle, each value reading the other key w times
    return ('a = ' + '${?b}' * w + '\nb = ' + '${?a}' * w + '\n') * 2


def overrides(n):                  # n services, each with two environment overrides
    return ''.join('svc%d { port = %d, port = ${?SVC%d_PORT}, host = "h%d", host = ${?SVC%d_HOST} }\n'
                   % (i, 8000 + i, i, i, i) for i in range(n))


def template(k, keys=2000, root=''):   # k copies of a keys-wide defaults object
    pre = root + '.' if root else ''
    defaults = 'defaults { %s }' % ', '.join('p%d = "v%d"' % (i, i) for i in range(keys))
    return ('%s { %s }\n' % (root, defaults) if root else defaults + '\n') \
        + ''.join('%ss%d = ${%sdefaults} { name = a%d }\n' % (pre, i, pre, i) for i in range(k))


def copy_first(k):                 # a reader of a large object written first; a real cycle inside it
    app = 'app { %s }\n' % '\n'.join('svc%d { port = %d, port = ${?SVC%d_PORT} }' % (i, 8000 + i, i) for i in range(3000))
    return 'copy = ${app}\n' + app + 'app { p = ${?app.q}, q = ${?app.p} }\n' * 2 + template(k, root='app')


def cyclic_chain(n):               # c0 = ${?c_n}, c_i = { v = ${?c_(i-1)} }: output weight n^2 / 2
    return 'c0 = ${?c%d}\n' % n + ''.join('c%d = { v = ${?c%d} }\n' % (i, i - 1) for i in range(1, n + 1))


def readers(n, head=''):           # n restricted readers into an unresolved template
    return head + ''.join('r%d = ${o.k%d}\n' % (i, i) for i in range(n)) \
        + 'base = { %s }\no = ${base}\n' % ', '.join('k%d = ${?u%d}1' % (i, i) for i in range(n))


def big_app(n):                    # one real cycle and n optional substitutions in one object
    return 'app { p = ${?app.q}, q = ${?app.p} }\napp {\n' + ''.join('x%d = ${?U%d}\n' % (i, i) for i in range(n)) + '}\n'


def doubling(first, body, n):      # a_i = body(a_(i-1)), n times: no cycle
    return 'a0 = %s\n' % first + ''.join('a%d = %s\n' % (i, body.replace('P', '${a%d}' % (i - 1))) for i in range(1, n + 1))


def at_limit(extra):               # adds exactly W + extra to the document's own size
    w = model.SIZE_ALLOWANCE
    text = lambda weight: '"%s"' % ('x' * (16 * (weight - 1)))
    # b joins 100 copies of a text of weight 1 + w/100 and counts 100 in the document, so it adds w - 99
    return 't = %s\nb = %s\ne = %s\nc = ${e}\n' % (text(1 + w // 100), '${t}' * 100, text(100 + extra))


K100K, WIDE = 'k' * 100000, '[%s]' % ', '.join(['1'] * 2000)
TWICE = 's0 = [${missing}]\n'
CYCLE = 'p = ${?q}\nq = ${?p}\n'
X64, Y64 = 'x' * 64, 'y' * 64
SHAPES = [
    # name, document, expected outcome, in --quick[, resolved with allowUnresolved[, expected weight]]
    ('dense4', lambda: dense(4), 'loads', True),
    ('dense5', lambda: dense(5), 'limit', True),
    ('dense6', lambda: dense(6), 'limit', True),
    ('wide8', lambda: wide(8), 'loads', True),
    ('ring_str16', lambda: ring(16, '${?a%d}${?a%d}x'), 'limit', True),
    ('ring_str64', lambda: ring(64, '${?a%d}${?a%d}x'), 'limit', True),
    ('ring_arr16', lambda: ring(16, '[${?a%d}, ${?a%d}]'), 'loads', True),
    ('ring_arr64', lambda: ring(64, '[${?a%d}, ${?a%d}]'), 'limit', True),
    ('ring_obj16', lambda: ring(16, '{ x = ${?a%d}, y = ${?a%d} }'), 'limit', True),
    # the same ring with 64-byte keys: keys carry no weight, so renaming keys keeps the outcome (§11)
    ('ring_obj16_keys64', lambda: ring(16, '{ ' + X64 + ' = ${?a%d}, ' + Y64 + ' = ${?a%d} }'), 'limit', True),
    ('ring_obj16_pad1000', lambda: 'pad = [' + ', '.join(['1'] * 1000) + ']\n' + ring(16, '{ x = ${?a%d}, y = ${?a%d} }'), 'loads', False),
    ('overrides3000_template1000', lambda: overrides(3000) + template(1000), 'loads', False),
    ('overrides3000_template1000_x_cycle', lambda: 'x = ${?x}\n' + CYCLE * 2 + overrides(3000) + template(1000), 'loads', False),
    ('copy_first_k500', lambda: copy_first(500), 'loads', False),
    ('copy_first_k1000', lambda: copy_first(1000), 'loads', False),
    ('cyclic_chain_n500', lambda: cyclic_chain(500), 'loads', False),
    ('cyclic_chain_n2000', lambda: cyclic_chain(2000), 'loads', False),
    # L does not grow with the document: 101,000 substitutions read inside one region fail; read after it, they load
    ('lookups101k_in_region', lambda: 'copy = ${app}\n' + big_app(101000), 'limit', False),
    ('lookups101k_after_region', lambda: big_app(101000) + 'copy = ${app}\n', 'loads', False),
    # allowUnresolved (§8.2): an unresolved value weighs 1 + the pieces it keeps, so a ring that also
    # carries an unresolved required reference is charged as it doubles (charged 1 per value, it was not)
    ('ring_str_unresolved8', lambda: ring(8, '${?a%d}${?a%d}x${missing}'), 'loads', True, True),
    ('ring_str_unresolved10', lambda: ring(10, '${?a%d}${?a%d}x${missing}'), 'limit', True, True),
    ('ring_str_unresolved12', lambda: ring(12, '${?a%d}${?a%d}x${missing}'), 'limit', True, True),
    ('ring_str_unresolved16', lambda: ring(16, '${?a%d}${?a%d}x${missing}'), 'limit', True, True),
    # ... and a kept merge stack: a list holding an unresolved item does not cut the stack below it
    ('ring_arr_unresolved8', lambda: ring(8, '[${?a%d}, ${?a%d}, ${missing}]'), 'loads', True, True),
    ('ring_arr_unresolved12', lambda: ring(12, '[${?a%d}, ${?a%d}, ${missing}]'), 'limit', True, True),
    ('readers60k_home_cycle', lambda: readers(60000, 'HOME = ${?HOME}\n' + CYCLE * 2), 'loads', False),
    # §10.2 item 9: a kept form keeps every entry. `a` folds the object of the kept stack `b` under itself
    # next to its kept entries; all four are kept and weighed, as Lightbend writes them (24; 20 if the
    # duplicate object were skipped).
    ('kept_duplicate_object', lambda: 'p = ${?q}\nq = ${?p}${a}\nb = ${missing}\nb = {x=1}\na = ${b}\na = ${b}\n',
     'loads', True, True, 24),
    # §11 J10: a document list folded under itself in an overlay is kept once, though its substitution
    # stays unresolved (Lightbend 1.4.10 and the round-2 model keep both copies: weight 17). dr53 holds the
    # same shape without the cycle.
    ('j10_document_list_folded_once', lambda: 'p = ${?q}\nq = ${?p}${a}\na = ${c.y}\nc.y {x : [${m}]}\nc : ${?c}\n',
     'loads', True, True, 11),
    # §10.2 item 9, the guard "a kept value met earlier", in a merge walk: `d` keeps its unresolved
    # `1${b.y.k}` and then meets entries it has already folded; with a value kept, they are kept again
    # (Lightbend 1.4.10 writes d's four entries: weight 26; 24 if they were skipped).
    ('kept_guard_after_kept_value', lambda: 'p = ${?q}\nq = ${?p}${d}\nd = 1${b.y.k}\nd : ${?b} {}\nd = ${d}\n',
     'loads', True, True, 26),
    # ... and in the fold of an overlay's field: `b.x` keeps `${c.k.x}` and then meets the layer it has
    # already folded; it is kept again (Lightbend 1.4.10 writes b.x's four entries: weight 37; 31 if skipped).
    ('kept_guard_overlay_field', lambda: 'p = ${?q}\nq = ${?p}${b}\nc {x {x = {} {}, y : 1}}\nb = ${?c}\n'
                                         'b : {y {}, k {}, x = ${c.k.x}}\nb : {}${?b}\n',
     'loads', True, True, 37),
    # §8.2, a substitution whose target is a pending merge: `b` is a kept stack that carries ignored
    # fallbacks (the resolved `[[]]` below it), so `a = ${b}` stays the reference itself, as Lightbend 1.4.10
    # writes it (`"a":${b}`, and p and q too): weight 5; 20 if the kept stack were substituted. dr54 pins the
    # outcome this changes.
    ('kept_reference_carries', lambda: 'p = ${?q}\nq = ${?p}${a}\nb = [[]]\nb = ${missing}\nb = {x=1}\na = ${b}\n',
     'loads', True, True, 5),
    # §3.2 W2 over a kept stack: `a.x = 2` is shadowed by the top object `{x=1}` of the kept stack above it and
    # is skipped, as Lightbend 1.4.10 writes `a` (four entries, no `{x = 2}`): weight 24; 28 if it were kept.
    # dr56 pins the outcome this changes.
    ('kept_shadow_skip', lambda: 'p = ${?q}\nq = ${?p}${a}\nb = ${z}\nb = {x=1}\na.x = 2\na = ${b}\na = ${b}\n',
     'loads', True, True, 24),
    # §10.4: what substitutions add to the document may weigh W. The pair pins the limit to the unit,
    # and that the document's own size (about 50,300 here) is added to W
    ('size_at_limit', lambda: at_limit(0), 'loads', True),
    ('size_past_limit', lambda: at_limit(1), 'size', True),
    # a text of 2^20 weight units joined by 40 fields, and 40 times by one field: what is built is summed, so it
    # stops after a few of them, though each text is under the limit and the second result is only a few texts
    ('size_many40', lambda: doubling('x' * 16, 'PP', 20) + ''.join('b%d = ${a20}x\n' % i for i in range(40)), 'size', True),
    ('size_rebuilt40', lambda: doubling('x' * 16, 'PP', 20) + 'b = x\n' + 'b = ${a20}x${b}\n' + 'b = ${b}x\n' * 40, 'size', True),
    # a kept concatenation is counted before the joins that are only checked, and a kept stack that a restricted
    # reader reaches first is counted too
    ('size_kept_many40', lambda: doubling('x' * 16, 'PP', 20) + 'b = ' + '${a20}' * 40 + '${missing}\n', 'size', True, True),
    ('size_kept_reader60', lambda: 'z = ${?a60.x.y}\n' + doubling('${missing}', 'P', 60) * 2, 'size', True, True),
    # one value appended to line by line builds N^2 / 2; V^2 / 8 makes room for it
    ('size_append4000', lambda: ''.join('a += %d\n' % i for i in range(4000)), 'loads', True),
    ('size_append_text4000', lambda: 'a = x\n' + ''.join('a = ${a}" line %d of a text"\n' % i for i in range(4000)), 'loads', False),
    ('size_list19', lambda: doubling('[1]', '[P, P]', 19), 'loads', False),
    ('size_list20', lambda: doubling('[1]', '[P, P]', 20), 'size', True),
    ('size_list60', lambda: doubling('[1]', '[P, P]', 60), 'size', True),
    ('size_obj19', lambda: doubling('{ v = 1 }', '{ x = P, y = P }', 19), 'loads', False),
    ('size_obj20', lambda: doubling('{ v = 1 }', '{ x = P, y = P }', 20), 'size', True),
    ('size_obj60', lambda: doubling('{ v = 1 }', '{ x = P, y = P }', 60), 'size', True),
    ('size_text21', lambda: doubling('x' * 16, 'PP', 21), 'loads', False),
    ('size_text22', lambda: doubling('x' * 16, 'PP', 22), 'size', True),
    ('size_text60', lambda: doubling('x' * 16, 'PP', 60), 'size', True),
    ('size_cat21', lambda: doubling('[1]', 'P P', 21), 'loads', False),
    ('size_cat22', lambda: doubling('[1]', 'P P', 22), 'size', True),
    ('size_cat60', lambda: doubling('[1]', 'P P', 60), 'size', True),
    ('size_wide10', lambda: doubling(WIDE, '[P, P]', 10), 'loads', False),
    ('size_wide11', lambda: doubling(WIDE, '[P, P]', 11), 'size', True),
    ('size_wide60', lambda: doubling(WIDE, '[P, P]', 60), 'size', True),
    ('size_key8', lambda: doubling('{ ' + K100K + ' = 1 }', '[P, P]', 8), 'loads', False),
    ('size_key9', lambda: doubling('{ ' + K100K + ' = 1 }', '[P, P]', 9), 'size', True),
    ('size_key60', lambda: doubling('{ ' + K100K + ' = 1 }', '[P, P]', 60), 'size', True),
    ('size_kept_concat20', lambda: doubling('x${missing}', 'PP', 20), 'loads', False, True),
    ('size_kept_concat21', lambda: doubling('x${missing}', 'PP', 21), 'size', True, True),
    ('size_kept_concat60', lambda: doubling('x${missing}', 'PP', 60), 'size', True, True),
    ('size_kept_stack20', lambda: TWICE + ''.join('s%d = ${s%d}\n' % (i, i - 1) * 2 for i in range(1, 20 + 1)), 'loads', False, True),
    ('size_kept_stack21', lambda: TWICE + ''.join('s%d = ${s%d}\n' % (i, i - 1) * 2 for i in range(1, 21 + 1)), 'size', True, True),
    ('size_kept_stack60', lambda: TWICE + ''.join('s%d = ${s%d}\n' % (i, i - 1) * 2 for i in range(1, 60 + 1)), 'size', True, True),
]


def run(text, allow_unresolved=False):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'probe.conf')
        with open(path, 'w') as f: f.write(text)
        model.PHASE[0] = 'parse'; model.NOTES.clear(); del model.KEEP[:]
        root = model.parse_file(path)
        values = model.document_values(root)
        model.PHASE[0] = 'resolve'
        r = model.Resolver(root, {}, allow_unresolved)
        t = time.process_time()
        try:
            out = r.resolve_document()
            if not allow_unresolved: model.to_json(out)     # an unresolved partial stack has no JSON form
            outcome = 'loads'
        except model.HardError as e:
            outcome = ('limit' if str(e).startswith(model.LIMIT_ERROR) else 'size' if str(e).startswith(model.SIZE_ERROR)
                       else 'ERR ' + str(e)[:80])
        except (model.ReEntry, RecursionError) as e:          # a crash is a wrong outcome, not the end of the run
            outcome = 'CRASH ' + type(e).__name__
        return values, r.weight_limit, r.lookups, r.weight, time.process_time() - t, outcome


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    quick = '--quick' in sys.argv[1:]
    sys.setrecursionlimit(100000)
    bad = 0
    print('%-44s %8s %12s %9s %12s %8s  %s' % ('shape', 'V', 'B', 'lookups', 'weight', 'cpu', 'outcome'))
    for name, gen, want, in_quick, *opt in SHAPES:
        if (args and name.strip() not in args) or (quick and not in_quick): continue
        v, b, lookups, weight, dt, got = run(gen(), *opt[:1])
        ok = got == want and (len(opt) < 2 or weight == opt[1])
        if got == want and not ok: got = '%s, weight %d' % (got, weight); want = '%s, weight %d' % (want, opt[1])
        bad += not ok
        print('%-44s %8d %12d %9d %12d %7.2fs  %s%s' % (name, v, b, lookups, weight, dt, got, '' if ok else '  WRONG (want %s)' % want),
              flush=True)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
