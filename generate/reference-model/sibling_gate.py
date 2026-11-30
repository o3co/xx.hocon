#!/usr/bin/env python3
"""The sibling gate (docs/resolution-model.md §12): generated families of documents around the shapes that
the §10.2 complexity rules short-circuit, each resolved in strict mode and with allowUnresolved (§8.2).

The 40k fuzz corpus never met these shapes: §10.2 items 9 and 10 changed no document there, while a
mutation search around ts#249's repros found hundreds (rv159-rv162). The gate is therefore part of the
parity gate. Every outcome must equal the one pinned in sibling-gate.json:

- strict: a value (a digest of its canonical JSON), or the error category (§0, §12);
- allowUnresolved: a value (a digest of the kept form, every entry of every kept stack, in order), or
  the error category.

Families:
- `ts249`: 5,000 mutations of ts#249's repros (A, B, C, F, E2). Pinned from the round-2 model (main
  7e50a01), which the current model reproduces on every outcome.
- `i1-...` to `i10-...`: one family per §10.2 item, about 500 mutations each (seed documents included),
  building the structure that item short-circuits; `j10-document-list`: 1,000 around §11 J10's shape.
  Pinned from the current model. FAMILY_NOTES records, per family, how the pinned outcomes compare with
  the round-2 model and with Lightbend 1.4.10 (the justification of the pin).

A change that moves an outcome updates sibling-gate.json in the same PR and says why (`--write`).
`--compare MODEL.py` counts, per family, the outcomes another model file gives differently from the pin
(this is how the counts in §12 are measured). The documents are generated, not committed (fixed seeds);
the file records a digest of every document, so a change to a generator is caught before any outcome.

Usage (from the repository root):
  python3 generate/reference-model/sibling_gate.py                    # check (make generate-model-check)
  python3 generate/reference-model/sibling_gate.py --write            # pin the current outcomes
  python3 generate/reference-model/sibling_gate.py --compare FILE.py  # per-family differences of another model
  python3 generate/reference-model/sibling_gate.py --dump DIR         # write the documents to DIR
"""
import hashlib, importlib.util, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PINNED = os.path.join(HERE, 'sibling-gate.json')
def load_model(path):
    spec = importlib.util.spec_from_file_location('resolution_model', path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
model = load_model(os.path.join(HERE, 'resolution_model.py'))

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

# One family per §10.2 item (and §11 J10's shape): (seed documents, key pool, sub-key pool, extra values).
FAMILIES = {
  # item: (seed documents, key pool, sub-key pool, extra values)
  'i1-lazy-merge': ([['a = ${b} {x = 1}', 'b = {y = ${?a.x}}', 'c = ${a}'],
                     ['a = {x = {m = 1}}', 'a = ${r}', 'a = {x = ${a.x} {n = 2}}', 'r = {x = {k = 1}}']],
                    ['a', 'b', 'c', 'r'], ['x', 'y', 'm', 'n'], ['{n = 2}']),
  'i2-restricted-overlay': ([['r = ${p.k.v}', 'p = ${o}', 'o = ${base}', 'o { u = ${?nope} }', 'base = {k = {v = 1}}'],
                             ['r = ${p.k}', 'p = ${o}', 'o = ${base}', 'o { k { w = ${?r} } }', 'base = {k = {v = 1}}']],
                            ['r', 'p', 'o', 'base'], ['k', 'v', 'u', 'w'], ['{v = 2}']),
  'i3-look-back': ([['a = {}', 'a = ${a} {k = 1}', 'a = ${a} {j = ${a.k}}', 'b = ${a}'],
                    ['d { x = [] }', 'c = ${d}', 'c { x += 1 }', 'c { x += 2 }', 'e = ${c.x}']],
                   ['a', 'b', 'c', 'd', 'e'], ['k', 'j', 'x'], ['[0]']),
  'i4-memo-journal': ([['a = ${?b} {x = 1}', 'b = ${?a} {y = 2}', 'c = ${a.y}', 'd = ${b.x}'],
                       ['a = [${?b}]', 'b = [${?a}]', 'c = [${a}, ${b}]']],
                      ['a', 'b', 'c', 'd'], ['x', 'y'], ['[1]']),
  'i5-patch': ([['r = ${p.k.v}', 'p = ${o}', 'o = {k = {v = ${?q}}, u = ${?nope}}', 'q = 2', 's = ${p.u}'],
                ['r = ${?p.k.v}', 'p = ${o}', 'o = {k = {v = 1}}', 'o.k.v = ${?q}', 'q = ${r}']],
               ['r', 'p', 'o', 'q', 's'], ['k', 'v', 'u'], ['{v = 3}']),
  'i6-overlay-keys': ([['b0 = {x = 0}', 'b1 = ${b0} {x = 1}', 'b2 = ${b1} {y = ${b2.x}}', 'c = ${b2}'],
                       ['b2 = ${b1} {x = 2}', 'b1 = ${b0} {y = ${?b2.x}}', 'b0 = {x = 0}', 'c = ${b2.y}']],
                      ['b0', 'b1', 'b2', 'c'], ['x', 'y'], ['{x = 5}']),
  'i7-carries': ([['o { a = ${base} }', 'o { a { u = ${?nope} } }', 'base = {k = {v = 1}}', 'p = ${o}', 'r = ${p.a.k.v}'],
                  ['o = {a = ${base}}', 'o.a.k.w = ${?p.a.k.v}', 'base = {k = {v = 1}}', 'p = ${o}', 'r = ${p.a.k}']],
                 ['o', 'p', 'r', 'base'], ['a', 'k', 'v', 'u', 'w'], ['{v = 2}']),
  'i8-parse-writes': ([['a.k = [${?u}]', 'a.k = [${?u}]', 'a = {}', 'a.b += 1', 'u = ${?a.b}'],
                       ['a = 5', 'a { n { p = 1 } }', 'a.n.z = ${c}', 'c = 7', 'q = ${a}', 'r = ${q.n.p}']],
                      ['a', 'c', 'q', 'r', 'u'], ['k', 'b', 'n', 'p', 'z'], ['5', '{p = 2}']),
  'i9-self-fold': ([['c = ${b.x}', 'b.x.z = ${?b}', 'b.x.z = {}', 'b = ${b.x.z}'],
                    ['b = ${missing}', 'b = {x=1}', 'a = ${b}', 'a = ${b}'],
                    ['t0 = [${r}]', 'r = 5', 't1 = ${t0}', 't1 = ${t0}', 'o = {x = ${t1}}', 'z = ${?o.x.y}']],
                   ['a', 'b', 'c', 'o', 't0', 't1', 'z'], ['x', 'y', 'z'], ['[${r}]']),
  'i10-deep-path': ([['z = ${a.k.k.k}', 'a = {k = {k = {k = 1}}}', 'a.k.k = ${?b}', 'b = {k = 2}'],
                     ['b.x = ${?a.x}', 'b.x.y = ${b.x}', 'c.x = ${b.x.y}', 'c = ${?b.x.y}', 'b.x.y += ${?c.x.y}', 'a.x = [[]]']],
                    ['a', 'b', 'c', 'z'], ['k', 'x', 'y'], ['[[]]']),
  'j10-document-list': ([['d = ${a.x}', 'c.y.x = [${?a.x}]', 'a = ${c.y}', 'c = ${?c}', 'a.x = {y = 1}'],
                         ['d = ${a}', 'c.y.x = [${?a.x}]', 'a = ${c.y}', 'c = ${?c}', 'a.x = {y = 1}'],
                         ['a = ${c.y}', 'c.y {x : [${m}]}', 'c : ${?c}', 'c : ${?c}', 'c.y = ${c.y}'],
                         ['a = ${c.y}', 'c.y {x : [${m}]}', 'c : ${?c}', 'a.x = {y = 1}']],
                        ['a', 'c', 'd', 'm'], ['x', 'y'], ['[${m}]', '[${?a.x}]']),
}
FAMILY_VALS = ['{}', '[]', '[[]]', '1', '{x = 1}', '{y = {}}']
FAMILY_COUNT, J10_COUNT = 500, 1000

# Every re-pin of sibling-gate.json, with its justification (a change that moves a pinned outcome says why).
REPINS = [
    '2026-11-29 (#150): §8.2 under allowUnresolved: a required substitution that resolves to nothing stays itself, '
    'as Lightbend keeps it (ConfigReference.java:107-111, v == null), instead of an UnresolvedSubstitution error. '
    '319 allowUnresolved outcomes move (ts249 106, i5-patch 185, i9 17, j10 3, i7 3, i2 2, i6 1, i8 1, i10 1): '
    '304 from a ResolveError to a value (299 unresolved, 5 resolved) and 15 from a ResolveError to another error '
    '(NotResolved 8, CycleError 4, TypeError 3); no strict outcome moves.',
    '2026-11-29 (C2 root-cause round, #67): four fixes, 17 strict and 114 allowUnresolved outcomes (ts249 11 / 81, '
    'i5-patch 1 / 13, i9-self-fold 0 / 9, i10-deep-path 4 / 5, i8-parse-writes 0 / 2, i7-carries 1 / 1, '
    'i2-restricted-overlay 0 / 1, i3-look-back 0 / 1, i4-memo-journal 0 / 1). '
    '(1) §3.4, a raw restricted leaf carries the look-back view\'s mappings below it (#158): 9 / 9 (i10-deep-path 4, '
    'ts249 4, i5-patch 1); i10-deep-path_00052/00074/00304/00404 reach Lightbend\'s stable value in both modes, the '
    'other 5 are documents where Lightbend is name-dependent (2 stay among its answers, 3 stay without an oracle); '
    'strict error -> value 2 (B_04126, A_03430; Lightbend answers value or CycleError on both). '
    '(2) §4.3, an EMPTY-mapped key other than the restriction\'s is absent from a restricted result: 8 / 8 '
    '(ts249 7, i7-carries 1); A_02275, A_03890, A_04185 go from a CycleError to Lightbend\'s value (#160 strict, '
    '#161 allowUnresolved), and 5 Lightbend-name-dependent documents move within its answers. '
    '(3) §8.2, a substitution whose target is a pending merge (one rule, Lightbend ConfigReference.java:113-118): '
    'allowUnresolved only, 56 (ts249 32, i5-patch 12, i9-self-fold 7, i8-parse-writes 2, i2/i3/i4 1 each): 16 values '
    'become Lightbend\'s NotResolved and 3 NotResolved errors become Lightbend\'s unresolved value (the 19 #162 '
    'documents); the other 37 are kept forms only (29 agrees, 8 in-set; Lightbend\'s kept forms are not compared). '
    '(4) §3.2 W2 over a kept stack: allowUnresolved only, 46 (ts249 43, i9-self-fold 2, i10-deep-path 1): E2_04924 '
    'goes from a CycleError to Lightbend\'s unresolved value (#161); 45 kept forms only (42 agrees, 3 #162). '
    'Fixes (3) and (4) both change the kept form of 5 documents, so the per-fix counts sum to 119. '
    'No outcome moves away from a stable Lightbend answer.',
    '2026-11-29 (§11 J1 replaced by Lightbend\'s peek, "v5", user decision): a lookup through a partial stack whose '
    'key\'s collected stack holds a non-object entry is not found, and the not-found is kept per (path, view) '
    '(§3.4). 659 strict and 653 allowUnresolved outcomes (ts249 481 / 485, i10-deep-path 135 / 124, j10-document-list '
    '17 / 17, i1-lazy-merge 15 / 14, i8-parse-writes 6 / 6, i3-look-back 5 / 5, i2-restricted-overlay 0 / 1, '
    'i6-overlay-keys 0 / 1). Strict: 491 error categories (mostly a CycleError that becomes Lightbend\'s '
    'ResolveError), 114 values that become Lightbend\'s ResolveError, 15 errors that become values, 39 other values. '
    'Judged against Lightbend with its 52 renamings: strict stable +153 -1 (C_04542, E23 rule 0, stated), '
    'name-dependent +6 -1; allowUnresolved stable +239 -1 (C_04542), name-dependent +276 -2 (422 cycle errors '
    'become kept unresolved documents, as Lightbend loads them). #157: 101 of 106 reach Lightbend.',
    '2026-11-29 (§11 J5 under allowUnresolved, "j5au", user decision): a lookup that reaches EMPTY and finds nothing '
    'in the original path or the environment is kept by §8.2 instead of re-entering (§4.4). allowUnresolved only, '
    '263 outcomes (ts249 128, j10-document-list 39, i2-restricted-overlay 28, i7-carries 16, i6-overlay-keys 15, '
    'i5-patch 12, i9-self-fold 10, i3-look-back 9, i10-deep-path 3, i1-lazy-merge 2, i4-memo-journal 1); no strict '
    'outcome moves. Judged against Lightbend with its 52 renamings: stable +79 -2 (i7-carries_00367, '
    'i10-deep-path_00273, stated), name-dependent +31 -6.',
    '2026-11-30 (window step (b): E23 rule 1 replaces the interim innermost-reference rule, resolution-model §6.3): a '
    're-entry goes out through the cycle\'s frames from the closing one, and the first optional one that is not a '
    'self-reference answered by rule 0 is missing (a self re-entry is caught by its own optional frame); a cycle with '
    'no such optional is a CycleError. 491 strict and 440 allowUnresolved outcomes (ts249 309 / 290, i4-memo-journal '
    '36 / 35, i1-lazy-merge 27 / 27, i6-overlay-keys 25 / 16, i5-patch 23 / 16, i2-restricted-overlay 23 / 22, '
    'i10-deep-path 22 / 21, j10-document-list 18 / 6, i7-carries 7 / 6, i9-self-fold 1 / 1). Strict: 381 CycleErrors '
    'become values, 108 errors change category (CycleError -> ResolveError 87, -> TypeError 18, ResolveError -> '
    'CycleError 3), 1 value becomes a CycleError, 1 value changes; allowUnresolved: 418 CycleErrors become values, '
    '17 become TypeErrors, 4 values become CycleErrors, 1 value changes. Judged against Lightbend with its 52 '
    'renamings: of the 381 strict values, 136 are where every Lightbend answer is an error (the scope E23 records, '
    'approved 2026-11-29), 233 are one of Lightbend\'s answers and 12 neither (allowUnresolved: 418 = 132 + 274 + 12).',
]

# Why each family's pin is what it is: the pinned (current) model against the round-2 model (7e50a01) and
# Lightbend 1.4.10, measured when the families were added (#150). "differ" counts documents whose outcome
# differs from round-2's (strict / allowUnresolved); "Lightbend" counts strict outcomes equal to Lightbend's
# (round-2 / pinned), comparing error categories exactly. The allowUnresolved differences include the §8.2 re-pin of
# 2026-11-29 (REPINS: a required substitution that resolves to nothing stays itself), which round-2 predates: a CycleError and a ResolveError differ, though
# Lightbend reports some re-entries as an unresolved substitution (#153), which accounts for many of the
# disagreements. allowUnresolved outcomes were not compared with Lightbend (its kept forms differ by design).
FAMILY_NOTES = {
    'ts249': 'differ 0 / 106; Lightbend 4198 / 4198 of 5000. Items 8-10 change no outcome here; the 106 allowUnresolved are the §8.2 re-pin (REPINS).',
    'i1-lazy-merge': 'differ 0 / 0; Lightbend 450 / 450 of 502.',
    'i2-restricted-overlay': 'differ 0 / 2; Lightbend 386 / 386 of 502.',
    'i3-look-back': 'differ 0 / 0; Lightbend 473 / 473 of 502.',
    'i4-memo-journal': 'differ 0 / 0; Lightbend 459 / 459 of 502.',
    'i5-patch': 'differ 0 / 185; Lightbend 392 / 392 of 502.',
    'i6-overlay-keys': 'differ 0 / 13; Lightbend 466 / 466 of 502. 12 are kept forms only (an unresolved value in round-2, here and in Lightbend); 1 is the §8.2 re-pin.',
    'i7-carries': 'differ 0 / 3; Lightbend 389 / 389 of 502.',
    'i8-parse-writes': 'differ 0 / 1; Lightbend 494 / 494 of 502.',
    'i9-self-fold': 'differ 0 / 17; Lightbend 485 / 485 of 503.',
    'i10-deep-path': 'differ 0 / 1; Lightbend 347 / 347 of 502.',
    'dup-per-level': 'differ 0 / 0; Lightbend 50 / 50 of 50. Small N (2-6) of perf_probes dup_* rows: outcomes only; growth is checked by perf_probes.py.',
    'j10-document-list': 'differ 162 / 279; Lightbend 728 / 804 of 1004 (Lightbend value -> error: round-2 22, pinned 9; '
                         'Lightbend error -> value: round-2 11, pinned 14). A document list is folded once (§10.2 item 9); '
                         'the copy count decides some outcomes through §3.5 (#154).',
}


def family_mutate(r, lines, keys, sub, vals):
    def rpath(): return '.'.join([r.choice(keys)] + [r.choice(sub) for _ in range(r.choice([0, 1, 1, 2]))])
    V = FAMILY_VALS + vals
    lines = list(lines)
    for _ in range(r.randint(1, 3)):
        op = r.randrange(9); i = r.randrange(len(lines)); l = lines[i]
        if op == 0 and len(lines) > 2: del lines[i]
        elif op == 1: lines.insert(r.randrange(len(lines) + 1), l)
        elif op == 2:
            j = r.randrange(len(lines)); lines[i], lines[j] = lines[j], lines[i]
        elif op == 3: lines[i] = re.sub(r'\$\{(\??)', lambda m: '${' + ('' if m.group(1) else '?'), l, count=1)
        elif op == 4: lines[i] = re.sub(r'\$\{\??[a-z0-9.]+\}', lambda m: '${' + ('?' if '?' in m.group(0) else '') + rpath() + '}', l, count=1)
        elif op == 5:
            m = re.match(r'^([a-z0-9.]+)(\s*(\+?=|:|\{).*)$', l)
            if m: lines[i] = rpath() + m.group(2)
        elif op == 6:
            m = re.match(r'^([a-z0-9.]+)\s*(\+?=|:)\s*(.*)$', l)
            if m: lines[i] = '%s %s %s' % (m.group(1), m.group(2), r.choice(V + ['${%s%s}' % (r.choice(['', '?']), rpath())]))
        elif op == 7:
            m = re.match(r'^([a-z0-9.]+)\s*(\+?=|:)\s*(.*)$', l)
            if m: lines[i] = '%s %s %s' % (m.group(1), r.choice(['=', '+=', ':']), m.group(3))
        else: lines.insert(r.randrange(len(lines) + 1), '%s = %s' % (rpath(), r.choice(V + ['${?%s}' % rpath(), '${%s}' % rpath()])))
    return lines


# §10.2 item 9 duplicated per level (perf_probes.py `dup_*`): the alias chain `s_i = ${s_(i-1)}` written twice
# per level over each base, reader first and last, N = 2..6. Fixed documents, not mutated.
DUP_BASES = ['s0 = {x = [${r}]}', 's0 = [${r}]', 's0 = {x = [${r}], w = ${r}}', 's0 = {x = [${r}], w = ${?s0.x}}',
             's0 = {x = [${r}], w = "a"${r}}']


def dup_documents():
    for bi, base in enumerate(DUP_BASES):
        for reader_first in (True, False):
            for n in range(2, 7):
                reader = 'z = ${?o.x.y}\n' if base.startswith('s0 = [') else 'z = ${?s%d.x.y}\n' % n
                body = base + '\nr = 5\n' + ''.join('s%d = ${s%d}\ns%d = ${s%d}\n' % (i, i - 1, i, i - 1) for i in range(1, n + 1))
                if base.startswith('s0 = ['): body += 'o = {x = ${s%d}}\n' % n
                yield 'dup-per-level_b%d%s_n%d' % (bi, 'f' if reader_first else 'l', n), (reader + body if reader_first else body + reader)


def family_documents():
    for fi, (fam, (seeds, keys, sub, vals)) in enumerate(sorted(FAMILIES.items())):
        r = random.Random(1000 + fi); seen = set(); k = 0
        n = J10_COUNT if fam.startswith('j10') else FAMILY_COUNT
        for si, sd in enumerate(seeds):                   # the seed documents themselves first
            d = '\n'.join(sd) + '\n'; seen.add(d); yield '%s_seed%d' % (fam, si), d
        while k < n:
            d = '\n'.join(family_mutate(r, seeds[k % len(seeds)], keys, sub, vals)) + '\n'
            if d in seen: continue
            seen.add(d); yield '%s_%05d' % (fam, k), d; k += 1
    yield from dup_documents()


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
    yield from family_documents()


def family_of(name):
    if name.startswith('dup-per-level_'): return 'dup-per-level'
    return 'ts249' if name.split('_')[0] in SEEDS else name.rsplit('_', 1)[0]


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


def resolve(text, allow_unresolved, with_resolver=False):
    """('value', resolve result) or ('ERR', category) or ('CRASH', kind); with_resolver: (kind, value, resolver)."""
    r = _resolve(text, allow_unresolved)
    return r if with_resolver else r[:2]


def _resolve(text, allow_unresolved):
    sys.setrecursionlimit(20000)
    model.PHASE[0] = 'parse'; model.NOTES.clear(); del model.KEEP[:]
    try: root = model.parse_file('sibling.conf', text)
    except SyntaxError: return 'ERR', 'parse', None
    except model.HardError as e: return 'ERR', category(str(e)), None
    model.PHASE[0] = 'resolve'
    R = model.Resolver(root, {}, allow_unresolved)
    try: return 'value', R.resolve_obj(root, model.View(), None), R
    except model.HardError as e: return 'ERR', category(str(e)), R
    except (model.ReEntry, RecursionError) as e: return 'CRASH', type(e).__name__, R


def outcome(text, allow_unresolved):
    kind, v = resolve(text, allow_unresolved)
    if kind != 'value': return '%s %s' % (kind, v)
    try: v = kept_form(v) if allow_unresolved else model.to_json(v)
    except model.HardError as e: return 'ERR ' + category(str(e))
    return 'value ' + digest(json.dumps(v, sort_keys=True))


_gm = None


def getter(out, segs):
    """What a getter probe sees at the dotted path: generate_model.probe, the one definition (docs/fixture-
    conventions.md "Getter assertions"), run on this module's model and written as a dump field."""
    global _gm
    if _gm is None:
        spec = importlib.util.spec_from_file_location('generate_model', os.path.join(HERE, 'generate_model.py'))
        _gm = importlib.util.module_from_spec(spec); spec.loader.exec_module(_gm)
    r = _gm.probe(out, segs, model)
    if r[0] == 'missing': return {'missing': True}
    if r[0] == 'error': return {'error': r[1]}
    return {'value': r[1].v}


def canonical(v):
    """The kept form in a documented encoding (--dump `keptForm`): a scalar is itself; a list is its items;
    an object maps each key to its value, or to {"$stack": [entries, top first]} when the field keeps several
    entries; a merge stack kept as a value of its own (a list item, a piece, a field's one entry) is
    {"$merge": [entries, top first]}; a substitution kept unresolved is {"$subst": "${a.b}"}; a kept
    concatenation is {"$concat": [pieces]}. A key that itself starts with "$" is written with one more "$" ("$stack" as
    "$$stack"), so it never reads as a marker. It is what §8.2 keeps and §10.3 weighs."""
    if isinstance(v, model.Scalar): return v.v
    if isinstance(v, model.Lst): return [canonical(i) for i in v.items]
    if isinstance(v, model.Obj):
        return {('$' + k if k.startswith('$') else k): canonical(f.stack[0]) if len(f.stack) == 1
                else {'$stack': [canonical(x) for x in f.stack]} for k, f in v.fields.items()}
    if isinstance(v, model.Partial): return {'$merge': [canonical(x) for x in v.stack]}
    if isinstance(v, model.Subst): return {'$subst': repr(v)}
    if isinstance(v, model.Unres):
        return canonical(v.src) if not v.pieces else {'$concat': [canonical(p) for p in v.pieces]}
    if isinstance(v, model.Concat): return {'$concat': [canonical(p) for p in v.pieces]}
    return {'$other': type(v).__name__}


def paths(v, prefix=()):
    """The paths the dump asks a getter of: each key of an object, below it through an object or the top
    object of a kept stack, and the keys only a lower object entry of a kept stack holds."""
    out = []
    for k, f in v.fields.items():
        p = prefix + (k,)
        out.append(p)
        if isinstance(f.stack[0], model.Obj): out += paths(f.stack[0], p)
        if len(f.stack) > 1:                  # keys only lower object entries hold: the peek answers NotResolved
            top = f.stack[0].keys() if isinstance(f.stack[0], model.Obj) else []
            lower = sorted({kk for x in f.stack[1:] if isinstance(x, model.Obj) for kk in x.keys()} - set(top))
            out += [p + (kk,) for kk in lower]
    return out


def plain(text):
    """The outcome an implementation compares (--dump), per mode: `outcome` ("value" or "error") and, for an
    error, its `category`; for a strict value, the `value` as JSON; for an allowUnresolved value,
    `isResolved`, the getter result at every path (`getters`, as the runner probes them), the kept form
    (`keptForm`, canonical() below) and its written-out weight (`keptWeight`, §10.3). Every field present
    must match ("and", never "or"). `--dump` adds a top-level `lbStatus` ({"strict": label,
    "allowUnresolved": label}, sibling_lbstatus.py): metadata, never compared. It says what Lightbend
    1.4.10 does; the implementations match every outcome field whatever the label."""
    out = {}
    for mode, au in (('strict', False), ('allowUnresolved', True)):
        kind, v, R = resolve(text, au, with_resolver=True)
        if kind != 'value':
            out[mode] = {'outcome': 'error', 'category': v if kind == 'ERR' else 'CRASH ' + v}
        elif au:
            out[mode] = {'outcome': 'value', 'isResolved': v.is_resolved(),
                         'getters': {'.'.join(p): getter(v, list(p)) for p in paths(v)},
                         'keptForm': canonical(v), 'keptWeight': R.weigh(v)}
        else:
            try: out[mode] = {'outcome': 'value', 'value': model.to_json(v)}
            except model.HardError as e: out[mode] = {'outcome': 'error', 'category': category(str(e))}
    return out


LBSTATUS = os.path.join(HERE, 'sibling-lbstatus.json')


def main():
    global model
    args = sys.argv[1:]
    docs = list(documents())
    if args[:1] == ['--dump']:
        os.makedirs(args[1], exist_ok=True)
        status = json.load(open(LBSTATUS))['cases']
        for name, d in docs:
            with open(os.path.join(args[1], name + '.conf'), 'w') as f: f.write(d)
            e = plain(d)
            # metadata, never compared: what Lightbend does at each mode (sibling_lbstatus.py)
            e['lbStatus'] = {mode: status[name][mode] for mode in ('strict', 'allowUnresolved')}
            with open(os.path.join(args[1], name + '.expected.json'), 'w') as f:
                json.dump(e, f, sort_keys=True); f.write('\n')
        print('sibling gate: %d documents and their expected outcomes written to %s' % (len(docs), args[1])); return
    compare = args[:1] == ['--compare']
    if compare and '--write' in args: sys.exit('sibling gate: --compare never writes the pins')
    if compare: model = load_model(os.path.abspath(args[1]))
    if '--write' not in args:
        pinned = json.load(open(PINNED))['cases']
        if set(pinned) != {n for n, _ in docs}: sys.exit('sibling gate: the document set differs from sibling-gate.json')
        gen = [n for n, d in docs if digest(d) != pinned[n][0]]
        if gen: sys.exit('sibling gate: %d generated documents differ from the pinned ones (e.g. %s): the generator changed' % (len(gen), gen[0]))
    got = {name: [digest(d), outcome(d, False), outcome(d, True)] for name, d in docs}
    if '--write' in args:
        with open(PINNED, 'w') as f:
            json.dump({'about': 'Pinned outcomes of generate/reference-model/sibling_gate.py (docs/resolution-model.md §12): '
                                '[document digest, strict outcome, allowUnresolved outcome] per document; per family, why the '
                                'pin is what it is (FAMILY_NOTES in sibling_gate.py).',
                       'families': {f: FAMILY_NOTES[f] for f in sorted(FAMILY_NOTES)}, 'repins': REPINS,
                       'cases': got}, f, indent=0, sort_keys=True)
            f.write('\n')
        print('sibling gate: %d documents pinned' % len(got)); return
    bad = [(n, mode, pinned[n][i], got[n][i]) for n in sorted(got) for i, mode in ((1, 'strict'), (2, 'allowUnresolved')) if got[n][i] != pinned[n][i]]
    if compare:
        per = {}
        for n, mode, _, _ in bad:
            c = per.setdefault(family_of(n), [set(), set()]); c[mode != 'strict'].add(n)
        count = {}
        for n in got: count[family_of(n)] = count.get(family_of(n), 0) + 1
        for f in sorted(count):
            st, au = per.get(f, [set(), set()])
            print('%-24s %5d documents: %5d strict, %5d allowUnresolved outcomes differ (%d documents)' % (f, count[f], len(st), len(au), len(st | au)))
        return
    for n, mode, want, have in bad[:20]: print('sibling gate: %s (%s): pinned %s, the model gives %s' % (n, mode, want, have), file=sys.stderr)
    if bad: sys.exit('sibling gate: %d outcome(s) changed of %d (run with --dump DIR to get the documents)' % (len(bad), 2 * len(got)))
    print('sibling gate: %d documents x 2 modes, all as pinned' % len(got))


if __name__ == '__main__':
    main()
