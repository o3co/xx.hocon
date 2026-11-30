#!/usr/bin/env python3
"""The guard of sibling_lbstatus.check_skips(): a SKIPPED_ATTRIBUTIONS entry whose document's committed label is
`explained:<that variant's rule>` must fail (a skip would change that label), and the committed list must pass.
No model runs: only the committed sibling-lbstatus.json and the gate's document names are read.

Usage: python3 generate/reference-model/lbstatus_skip_guard.py      (make lbstatus-skip-guard)
"""
import importlib.util, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('sibling_lbstatus', os.path.join(HERE, 'sibling_lbstatus.py'))
lbs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lbs)


def fails(entries):
    saved = lbs.SKIPPED_ATTRIBUTIONS
    lbs.SKIPPED_ATTRIBUTIONS = entries
    try: lbs.check_skips(docs); return False
    except SystemExit as e: return 'which needs that variant to run' in str(e)   # the label guard, not a bad name
    finally: lbs.SKIPPED_ATTRIBUTIONS = saved


docs = list(lbs.gate.documents())
cases = json.load(open(lbs.STATUS_FILE))['cases']
cite = {v: c for c, v in lbs.ATTRIBUTIONS}
bad = 0
if fails(lbs.SKIPPED_ATTRIBUTIONS):
    print('WRONG: the committed SKIPPED_ATTRIBUTIONS fails check_skips()'); bad += 1
for v, c in sorted(cite.items()):
    hit = next(((n, m) for n in sorted(cases) for m in lbs.MODES if cases[n][m] == c), None)
    if hit is None: continue                      # no committed label names this rule
    n, m = hit
    ok = fails(lbs.SKIPPED_ATTRIBUTIONS + [(n, v, m, 'guard test')])
    bad += not ok
    print('%-6s a fake skip of %s on %s (%s, committed %s) %s' % ('ok' if ok else 'WRONG', v, n, m, c, 'fails' if ok else 'PASSES'))
if not any(cases[n][m] == cite['noJ3'] for n in cases for m in lbs.MODES):
    print('WRONG: no committed explained:J3 label to test the guard with'); bad += 1
if bad: sys.exit('lbstatus skip guard: %d wrong' % bad)
print('lbstatus skip guard: the committed list passes; a fake skip of each explaining variant fails')
