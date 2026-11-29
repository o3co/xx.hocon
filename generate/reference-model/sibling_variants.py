"""Rule variants of the reference model, for the lbStatus labels of the sibling gate (sibling_lbstatus.py).

Each variant is the model's source with exact, counted text replacements: a rule switched off (an
`explained:<rule>` attribution) or E23 rule 1 switched on (`pending:step-b`). They live here, not as
switches in resolution_model.py, so the model states each rule once. A replacement whose text is not
found exactly `count` times fails loudly: a change to the model that moves a variant's anchor must
update the variant in the same PR. Some anchors include the model line's comment, so editing that comment
breaks label generation too (loudly).

They are not models of record. Only the labels use them, and the labels are metadata (§12).
"""
import importlib.util, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(HERE, 'resolution_model.py')

# (old, new[, count]) replacements, applied in order.
NO_J10 = [   # §11 J10: a document list is not inert (§10.2 item 9)
    ('    if isinstance(v, Lst): return not v.built or resolved(v)\n',
     '    if isinstance(v, Lst): return v.built and resolved(v)\n'),
]
NO_J1 = [    # §11 J1: Lightbend's peek gives up on every stack that does not ignore fallbacks, and a full
             # result never answers a restricted request: the C2 round's "noJ1_nofull", here on top of v5's
             # not-found memo (which it was measured without). With `full = None` the next line evaluates
             # has_path(None, need_path); every restricted caller passes need_path, so it falls through as measured
    ('            if restrict is None: return full\n',
     '            if restrict is None: return full\n            full = None\n'),
    ('                    if st is not None and not ignores_stack(st) and not all(isinstance(x, Obj) for x in st):\n',
     '                    if st is not None and not ignores_stack(st):\n'),
]
NO_J5 = [    # §11 J5: EMPTY reached by an alias is undefined in both modes ("j5"), never a re-entry
    ('                if s.allow_unresolved: return None, False\n'
     '                return None, True                    # §4.4: absent for §7.2 (original path, env), then a re-entry\n',
     '                return None, False\n'),
]
NO_R2 = [    # E23 rule 2: a cycle break is not remembered (Lightbend never memoizes null)
    ("                r = MISSING; caught = e.kind == 'marker'      # §5.1: only a cycle break is remembered\n",
     "                r = MISSING; caught = False\n"),
]
NO_R0 = [    # E23 rule 0: cycle markers ignore the view (Lightbend's ResolveContext cycleMarkers)
    ('        mk = (S.mark, view.slot_key)                 # §6.1: path mappings never make a marker fresh\n',
     '        mk = (S.mark, frozenset())\n'),
]
NO_J3 = [    # §11 J3: a path mapping (a merged leaf, §3.5) also makes a marker fresh
    ('        mk = (S.mark, view.slot_key)                 # §6.1: path mappings never make a marker fresh\n',
     '        mk = (S.mark, view.key)\n'),
]
# E23 rule 1 (step (b)), built from E23's text: the first optional substitution on the cycle, from the
# closing one outward, is missing; a required one (or a self-reference answered by rule 0) passes the
# re-entry outward, unless it ends the cycle, where no optional was found: an error.
# This is the C2 round's measured variant (p45 `r1`, behind the rule-1 scope recorded in E23), kept as it
# was measured. Two known approximations, to be replaced when step (b) implements rule 1 in the model
# itself (and the labels are rerun): "answered by rule 0" is judged by a non-EMPTY mapping of the
# substitution's path or an ancestor, not by which assignment the look-back answers; and §10.3's arming
# test is unchanged, so a break that rule 1 carries across further frames is treated as a self-reference.
R1 = [
    ("            if sep == '+=': v = Concat([Subst(full, True), Lst([v])], full)\n",
     "            if sep == '+=': v = Concat([Subst(full, True), Lst([v])], full); v.pieces[0].wpath = full\n"),
    ('                pieces.append(Subst(tuple(split_path(expr)), opt, 0))\n',
     '                pieces.append(Subst(tuple(split_path(expr)), opt, 0)); pieces[-1].wpath = tuple(path)\n'),
    ('    def __init__(s, kind, marker=None):\n',
     '    def __init__(s, kind, marker=None, owned=None):\n        s.owned = owned\n'),
    ('    if isinstance(v, Subst): return Subst(prefix + v.path, v.optional, v.prefix + len(prefix))\n',
     '    if isinstance(v, Subst):\n'
     '        r = Subst(prefix + v.path, v.optional, v.prefix + len(prefix)); r.wpath = prefix + getattr(v, \'wpath\', ()); return r\n'),
    ('                return None, True                    # §4.4: absent for §7.2 (original path, env), then a re-entry\n',
     '                s.last_empty = m.owned; return None, True\n'),
    ("                if not S.optional: raise HardError('UnresolvedSubstitution: %r was part of a cycle' % (S,))\n",
     "                end = (e.kind == 'marker' and e.marker == mk) or (e.kind == 'empty' and e.owned is not None and id(S) in e.owned)\n"
     "                cand = S.optional and (not s.r1_selfref(S, view) or (e.kind == 'marker' and e.marker == mk))\n"
     "                if not cand:\n"
     "                    if end or s.depth <= 1: raise HardError('UnresolvedSubstitution: %r was part of a cycle' % (S,))\n"
     "                    raise\n"),
    ('    def remember(s, memo, key, value):',
     '    def r1_selfref(s, S, view):\n'
     '        w = getattr(S, \'wpath\', None)\n'
     '        if w is None or tuple(w[:len(S.path)]) != tuple(S.path): return False\n'
     '        for k, sub in view.m.items():\n'
     '            p = _kpath(k)\n'
     '            if tuple(S.path[:len(p)]) == tuple(p) and not isinstance(sub.value(), Empty): return True\n'
     '        return False\n\n'
     '    def remember(s, memo, key, value):'),
    ("            if hit: raise ReEntry('empty')                    # §4.4: nothing found anywhere -> re-entry\n",
     "            if hit: raise ReEntry('empty', owned=getattr(s, 'last_empty', set()))\n"),
]

VARIANTS = {
    'noJ10': NO_J10, 'noJ1': NO_J1, 'noJ5': NO_J5, 'noR2': NO_R2, 'noR0': NO_R0, 'noJ3': NO_J3,
    'noR2R0': NO_R2 + NO_R0, 'r1': R1,
}


def source(name, text=None):
    """The model's source with variant `name` applied (each replacement found exactly `count` times)."""
    t = open(MODEL).read() if text is None else text
    for rep in VARIANTS[name]:
        old, new, n = rep if len(rep) == 3 else rep + (1,)
        c = t.count(old)
        if c != n: sys.exit('sibling_variants: %s: %d occurrence(s), not %d, of %r' % (name, c, n, old[:70]))
        t = t.replace(old, new)
    return t


def load(name):
    """A fresh module of the model with variant `name` applied."""
    mod = 'rm_variant_' + re.sub(r'\W', '_', name)
    spec = importlib.util.spec_from_loader(mod, loader=None, origin=MODEL)
    m = importlib.util.module_from_spec(spec)
    m.__file__ = MODEL
    exec(compile(source(name), MODEL + ' [variant %s]' % name, 'exec'), m.__dict__)
    return m
