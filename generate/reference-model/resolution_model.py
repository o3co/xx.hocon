#!/usr/bin/env python3
"""Reference model of docs/resolution-model.md: an expectation generator, NOT a HOCON implementation.

It exists to compute the expected value of fixtures whose answer is an E23 / o3co decision
(see README.md). It parses only the HOCON subset those fixtures use, and it must never write the
expected file of a case whose answer comes from Lightbend. It is checked against such cases
(generate_model.py LIGHTBEND_CHECKED_GROUPS), which writes nothing.

Usage: python3 resolution_model.py file.conf [...]
Prints one JSON line per file: {"file":..., "result": <json or "ERR ...">, "notes": [...]}
The environment is empty (the fixtures are hermetic); run_file(path, env) takes one for tests.
Section numbers in comments (§n) refer to docs/resolution-model.md.
"""
import json, math, os, sys, re
from collections import deque

# ================================================================ §1 values
class Val: pass
class Scalar(Val):
    def __init__(s, kind, v, text, quoted=True):
        s.kind, s.v, s.text, s.quoted = kind, v, text, quoted
    def __repr__(s): return 'S(%r)' % (s.v,)
class Ws(Scalar):                                   # whitespace between concatenation pieces
    def __init__(s, text): Scalar.__init__(s, 'str', text, text, False)
class Lst(Val):
    def __init__(s, items): s.items, s.built = items, PHASE[0] == 'resolve'
    def __repr__(s): return 'L%r' % (s.items,)
class Field:
    """A slot: (object, key). `stack` is top first. synth=True: a merged leaf built while resolving (§3.5),
    mapped by its path and its origin's entries. `origin`: the slot this field stands for: itself, or
    the slot it derives from (an alias carrying the view-mapped stack through a restricted lookup,
    §3.4, or a §5.5 rewrite). An alias keeps `synth` and `origin`: an alias of a merged leaf is that
    merged leaf, never a document slot (§10.1)."""
    def __init__(s, key, stack, path, synth=False, origin=None):
        s.key, s.stack, s.path, s.synth = key, stack, tuple(path), synth
        s.origin = origin if origin is not None else s
        s._content = None
    def content(s):
        """A merged leaf's identity (§3.5): the entry instances it was built from. A field derived
        from another (an alias, a §5.5 rewrite) answers with its origin's, so it has the same identity."""
        if s.origin is not s: return s.origin.content()
        if s._content is None: s._content = tuple(id(x) for x in s.stack)
        return s._content
    def __repr__(s): return 'F(%s:%r)' % ('.'.join(s.path), s.stack)
class Obj(Val):
    def __init__(s, fields=None, flag=False):
        s._fields = fields if fields is not None else {}
        s.flag = flag                                   # ignoresFallbacks
        s.frozen = PHASE[0] == 'resolve'                # values built while resolving never change
        s._res = s._car = s._unres = None
    @property
    def fields(s): return s._fields
    def get_field(s, k): return s.fields.get(k)
    def has_key(s, k): return s.get_field(k) is not None
    def keys(s): return list(s.fields)
    def nkeys(s):
        """The number of keys, without listing them (§10.2 item 7: choosing the widest layer)."""
        return len(s.fields)
    # Parse-time answers are never kept: the parser still writes into its objects in place (§10.2
    # item 8), so only an answer computed while resolving, when nothing changes, is cached.
    def is_resolved(s):
        if PHASE[0] != 'resolve': return all(field_resolved(f) for f in s.fields.values())
        if s._res is None: s._res = all(field_resolved(f) for f in s.fields.values())
        return s._res
    def carries(s):
        if PHASE[0] != 'resolve': return s.flag or next(s.carrying(), None) is not None
        if s._car is None: s._car = s.flag or next(s.carrying(), None) is not None
        return s._car
    def carrying(s):
        """The keys whose stack carries ignored fallbacks (§5.5), lazily: a patch answers without a field
        map (§10.2 item 7)."""
        if PHASE[0] != 'resolve': return iter([k for k, f in s.fields.items() if carries_stack(f.stack)])
        if s.__dict__.get('_carl') is None:
            s._carl = [k for k, f in s.fields.items() if carries_stack(f.stack)]   # once per object
        return iter(s._carl)
    def unresolved(s):
        """The keys whose field is not resolved (§10.2). A plain object lists them once; the objects
        built while resolving (Overlay, Patch, Substituted) yield them lazily, without a field map."""
        if PHASE[0] != 'resolve': return iter([k for k, f in s.fields.items() if not field_resolved(f)])
        if s._unres is None:
            s._unres = [k for k, f in s.fields.items() if not field_resolved(f)]
        return iter(s._unres)

def under_wrappers(o):
    while isinstance(o, (Substituted, Patch)): o = o.base
    return o

CHAIN_INDEX_MIN = 8    # a concatenation's overlay with more layers indexes its keys; a short one is scanned
                       # (an index costs the layers' keys, which a two-layer chain like selfcat's pays per level)

class Overlay(Obj):
    """§10 lazy merge of objects built while resolving: `layers` top first, merged with F1-F7 only on demand.
    get_field(k) folds k's stacks top-down and stops at the first stack that ignores fallbacks (F2);
    `fields` (a full merge) is built only when the object is iterated, i.e. for the output, in one pass over
    the layers (§10.2 item 1). A `chain` overlay holds the objects one concatenation joined (join()): its
    layers are a deque, pushed on top in place, and its fields are folded join by join (chain_field)."""
    def __init__(s, layers, flag=None):
        Obj.__init__(s, None, False)
        s.layers, s._flag, s._fields, s._cache = layers, flag, None, {}
        s._keys = s._carl = s._kref = None
        s.chain, s._kidx = False, None          # chain: built by one concatenation's object joins (join())
    @property
    def flag(s): return s.layers[-1].flag if s._flag is None else s._flag    # F5: the bottom layer's flag
    @flag.setter
    def flag(s, v): pass
    def append(s, layer):                     # only while a walk still owns this overlay (§3.2 W5)
        s.layers.append(layer); s._cache = {}; s._fields = None; s._res = s._car = s._keys = s._carl = s._kref = None
    def push_top(s, layer):                   # only while a concatenation still owns this overlay (§1.3, §10.2 item 1)
        s.layers.appendleft(layer); s._cache = {}; s._fields = None; s._res = s._car = s._keys = s._carl = s._kref = None
        s._kidx = None
    def build_index(s):
        """The key -> layers index of a concatenation's overlay (§10.2 item 1), O(the layers' keys), built once.
        Only for more than CHAIN_INDEX_MIN layers, none of which is (through §5.5 wrappers and patches) an
        overlay: listing a nested overlay's keys on its own would walk the structure that this overlay's key
        walk shares (item 6), so such a chain is scanned layer by layer, as a walk's overlay is."""
        if len(s.layers) <= CHAIN_INDEX_MIN or any(isinstance(under_wrappers(l), Overlay) for l in s.layers):
            s._kidx = False; return
        idx = {}
        for layer in s.layers:
            for kk in layer.keys(): idx.setdefault(kk, []).append(layer)
        s._kidx = idx
    def chain_field(s, k):
        """get_field of a concatenation's overlay (§1.3, §10.2 item 1). Its layers are the joined objects, top
        first, and each join folds the new object over the result so far: the join of q_j onto R_(j-1) is the
        two-layer fold [q_j, R_(j-1)] of get_field, §10.2 item 9's skip included (judged against q_j's entries
        only). That is the fold a nested overlay per join would give, computed over the layers that hold k only
        (build_index; a short chain, or one with an overlay layer, is scanned), from the topmost layer whose stack
        ignores fallbacks down, so a layer below it is never asked, as with the nested overlays."""
        if s._kidx is None: s.build_index()
        fs = []
        for layer in (s.layers if s._kidx is False else s._kidx.get(k, ())):
            f = layer.get_field(k)
            if f is None: continue
            fs.append(f)
            if ignores_stack(f.stack): break
        r = None
        for f in reversed(fs):
            if r is None: r = f; continue
            step(len(f.stack)); step(len(r.stack))
            seen = {id(x): x for x in f.stack}
            if not any(isinstance(x, Unres) for x in f.stack) and all(seen.get(id(x)) is x and inert(x) for x in r.stack):
                r = f; continue                   # §10.2 item 9: an inert value folded under itself adds nothing
            r = Field(k, fold_into(list(f.stack), r.stack), f.path, True)
        return r
    def get_field(s, k):
        if s._fields is not None: return s._fields.get(k)
        if k in s._cache: return s._cache[k]
        if s.chain:
            r = s._cache[k] = s.chain_field(k)
            return r
        first, st, owned = None, None, False
        seen, kept = {}, False                    # the entries folded so far, by identity; a kept one met
        for layer in s.layers:
            f = layer.get_field(k)
            if f is None: continue
            step(len(f.stack))
            if first is None:
                first, st = f, f.stack
            elif not kept and all(seen.get(id(x)) is x and inert(x) for x in f.stack):
                continue          # §10.2 item 9: an inert value folded under itself adds nothing
            else:
                if not owned: st, owned = list(st), True
                st = fold_into(st, f.stack)
            for x in f.stack: seen[id(x)] = x
            kept = kept or any(isinstance(x, Unres) for x in f.stack)
            if ignores_stack(st): break
        # §2.1: a key whose fold leaves one layer's stack as it is keeps that layer's slot
        r = None if first is None else first if not owned else Field(k, st, first.path, True)
        s._cache[k] = r
        return r
    def keys(s):
        # §10.2 item 6: bottom layer first, so existing keys keep their position (F5). One walk through
        # the layers: a §5.5 wrapper is walked through to its base (no field map is built), a layer met
        # twice is walked once, and a nested overlay whose keys are known is not walked again. A nested
        # overlay walked first (nothing listed before it) leaves its keys as a prefix of this list, so
        # it records that prefix instead of a copy: no walk ever repeats, and no list is copied per level.
        if s._keys is None:
            if s._kref is not None:
                s._keys = s._kref[0][:s._kref[1]]
                return s._keys
            out, seen, done = [], set(), set()
            def add(ks):
                for k in ks:
                    if k not in seen: seen.add(k); out.append(k)
            def walk(o):
                while isinstance(o, Substituted): o = o.base
                if id(o) in done: return
                done.add(id(o))
                if not isinstance(o, Overlay): add(o.keys() if isinstance(o, Patch) else o.fields); return
                if o is not s and (o._keys is not None or o._kref is not None): add(o.keys()); return
                first = not out
                for layer in reversed(o.layers): walk(layer)
                if first and o is not s: o._kref = (out, len(out))
            walk(s)
            s._keys = out
        return s._keys
    def nkeys(s): return len(s.keys())
    @property
    def fields(s):
        """§10.2 item 1: the full merge in one pass over the layers, top first, each layer folding only its own
        keys: O(the keys written per layer). Each key's fold is exactly get_field's (the same steps in the same
        order, the same §10.2 item 9 skip, the same stop at the first stack that ignores fallbacks), and a field
        get_field already built is reused, so a slot keeps its identity."""
        if s._fields is None and s.chain:
            ks = s.keys()
            if s._kidx is None: s.build_index()
            s._fields = {k: s.get_field(k) for k in ks}
        if s._fields is None and any(isinstance(under_wrappers(l), Overlay) for l in s.layers):
            # A layer that is (through §5.5 wrappers and patches) an overlay is folded per key: listing its keys
            # on its own would walk the structure that this overlay's key walk shares (item 6).
            s._fields = {k: s.get_field(k) for k in s.keys()}
        if s._fields is None:
            acc = {}                                  # k -> [first, st, owned, seen, kept, done]
            for layer in s.layers:
                for k in layer.keys():
                    a = acc.get(k)
                    if a is not None and a[5]: continue
                    if k in s._cache:                 # already folded by get_field
                        if a is None: acc[k] = [None, None, False, None, False, True]
                        continue
                    f = layer.get_field(k)
                    if f is None: continue
                    step(len(f.stack))
                    if a is None:
                        a = acc[k] = [f, f.stack, False, {}, False, False]
                    elif not a[4] and all(a[3].get(id(x)) is x and inert(x) for x in f.stack):
                        continue      # §10.2 item 9: an inert value folded under itself adds nothing
                    else:
                        if not a[2]: a[1], a[2] = list(a[1]), True
                        a[1] = fold_into(a[1], f.stack)
                    for x in f.stack: a[3][id(x)] = x
                    a[4] = a[4] or any(isinstance(x, Unres) for x in f.stack)
                    if ignores_stack(a[1]): a[5] = True
            out = {}
            for k in s.keys():
                if k not in s._cache:
                    a = acc.get(k)
                    s._cache[k] = None if a is None else a[0] if not a[2] else Field(k, a[1], a[0].path, True)
                out[k] = s._cache[k]
            s._fields = out
        return s._fields
    def unresolved(s):
        # A key resolved in every layer that has it is resolved in the merge (F2/F5/F6 keep it so),
        # so only the keys some layer has unresolved are merged and looked at (§10.2).
        # A resolved layer (its answer is cached) has nothing to give, and a layer met twice (an object
        # merged with itself) is looked at once: a nested overlay is never walked twice.
        seen, met = set(), set()
        for layer in s.layers:
            if id(layer) in met or layer.is_resolved(): continue
            met.add(id(layer))
            for k in layer.unresolved():
                if k in seen: continue
                seen.add(k)
                if not field_resolved(s.get_field(k)): yield k
    def is_resolved(s):
        if s._res is None:
            s._res = all(l.is_resolved() for l in s.layers) or next(s.unresolved(), None) is None
        return s._res
    def carries(s):
        if s._car is None:
            # exact: the fold itself can flag a child (F6), so look at the merged fields
            s._car = s.flag or next(s.carrying(), None) is not None
        return s._car
    def carrying(s):
        # §10.2 item 7: a key that only the widest layer holds keeps that layer's slot, so it carries
        # exactly when it carries there; every other key is merged and looked at. Once per object.
        if s._carl is None:
            widest = max(s.layers, key=lambda l: l.nkeys())
            cand, seen = [], set()
            for l in s.layers:
                for k in (l.carrying() if l is widest else l.keys()):
                    if k not in seen: seen.add(k); cand.append(k)
            s._carl = [k for k in cand if carries_stack(s.get_field(k).stack)]
        return iter(s._carl)

class Patch(Obj):
    """§3.4 restricted object: `base` with one key replaced (field) or removed (None), without copying."""
    def __init__(s, base, key, field):
        Obj.__init__(s, None, base.flag)
        s.base, s.key, s.field, s._fields = base, key, field, None
    @property
    def fields(s):
        if s._fields is None:
            out = dict(s.base.fields)
            if s.field is None: out.pop(s.key, None)
            else: out[s.key] = s.field
            s._fields = out
        return s._fields
    def get_field(s, k):
        return (s.field if k == s.key else s.base.get_field(k))
    def unresolved(s):
        # §10.2: only the replaced key can differ from the base, so no field map is built
        for k in s.base.unresolved():
            if k != s.key: yield k
        if s.field is not None and not field_resolved(s.field): yield s.key
    def is_resolved(s):
        if s._res is None: s._res = next(s.unresolved(), None) is None
        return s._res
    def nkeys(s):                             # a removed key is one fewer; a replaced key is the same count
        return s.base.nkeys() - (1 if s.field is None and s.base.get_field(s.key) is not None else 0)
    def keys(s):
        if s.__dict__.get('_keys') is None:       # the base's keys, the removed one left out (once)
            s._keys = [k for k in s.base.keys() if k != s.key or s.field is not None]
        return s._keys
    def carrying(s):
        # §10.2 item 7: only the replaced key can differ from the base
        for k in s.base.carrying():
            if k != s.key: yield k
        if s.field is not None and carries_stack(s.field.stack): yield s.key
    def carries(s):
        if s._car is None: s._car = s.flag or next(s.carrying(), None) is not None
        return s._car

class Substituted(Obj):
    """§5.5 lazily: `base` as a substitution returns it. Flags are cleared, and in an unresolved base a
    child that carries ignored fallbacks is replaced by a reference to the same path. Fields are
    rewritten only when asked for, so a lookup through the result touches only its path (§10.2)."""
    def __init__(s, base, S, path):
        Obj.__init__(s, None, False)
        s.base, s.S, s.path, s._fields, s._cache = base, S, path, None, {}
    def created_mark(s, k):
        """§6.1 / §10.1: the marker identity of the Subst created for child k: the document Subst at the
        root of the chain of substitutions that produced this object, and the created path."""
        root = s.S.mark[1] if isinstance(s.S.mark, tuple) else s.S.mark
        return ('created', root, s.path + (k,))
    def get_field(s, k):
        # One rule for a resolved and an unresolved base: for a resolved base it gives the same
        # children (every child object is resolved, and nothing else carries), without asking
        # whether the whole base is resolved, which would build its field map (§10.2).
        if s._fields is not None: return s._fields.get(k)
        if k in s._cache: return s._cache[k]
        f = s.base.get_field(k)
        if f is not None:
            single = len(f.stack) == 1 and isinstance(f.stack[0], Obj)
            if single and isinstance(f.stack[0], Substituted):
                pass                                # already rewritten: not wrapped again (see lookup)
            elif single and (f.stack[0].is_resolved() or carries_stack(f.stack)):
                f = Field(k, [Substituted(f.stack[0], s.S, s.path + (k,))], f.path, f.synth, f.origin)
            elif carries_stack(f.stack):
                f = Field(k, [Subst(s.path + (k,), s.S.optional, s.S.prefix, s.created_mark(k))], f.path, True)
                KEEP.append(f)                      # transient substitutions: ids must stay unique
        s._cache[k] = f
        return f
    def keys(s): return s.base.keys()
    def nkeys(s): return s.base.nkeys()
    @property
    def fields(s):
        if s._fields is None:
            s._fields = {k: s.get_field(k) for k in s.base.keys()}
        return s._fields
    def is_resolved(s): return s.base.is_resolved()
    def unresolved(s): return s.base.unresolved()     # the rewrite keeps each child resolved or not
    def carries(s): return False
    def carrying(s): return iter(())

class Subst(Val):
    def __init__(s, path, optional, prefix=0, origin=None):
        s.path, s.optional, s.prefix = tuple(path), optional, prefix
        # §6.1 marker identity: a document Subst is itself; one that §5.5 creates is (the document Subst
        # its object came from, its path), the same however many times it is created (§10.1)
        s.mark = id(s) if origin is None else origin
    def __repr__(s): return '${%s%s}' % ('?' if s.optional else '', '.'.join(s.path))
class Concat(Val):
    def __init__(s, pieces, fpath=()):
        s.pieces, s.fpath = pieces, tuple(fpath)
    def __repr__(s): return 'C%r' % (s.pieces,)
class Partial(Val):
    """A multi-entry merged value produced under a restriction (§3.4)."""
    def __init__(s, stack): s.stack = stack
class Unres(Val):
    """§8.2 allowUnresolved: a required substitution left as itself (no pieces), or a concatenation that
    keeps its pieces because one of them is unresolved. Only with Resolver(allow_unresolved=True)."""
    def __init__(s, src, pieces): s.src, s.pieces = src, pieces
    def __repr__(s): return 'U(%r)' % (s.src,)

MISSING = object()
KEEP = []                                           # values whose ids key a memo
NOTES = set()                                       # parse-time notes (e.g. a missing include target)
PHASE = ['parse']
STEPS = [0]        # entries walked, entries folded (walk, overlay, child): a deterministic cost (perf_probes.py)
STEP_CAP = [None]  # perf_probes.py: stop a run whose steps pass this (an exponential row fails fast)

def step(n):
    STEPS[0] += n
    if STEP_CAP[0] is not None and STEPS[0] > STEP_CAP[0]: raise HardError('step cap exceeded (perf_probes)')

def resolved(v):
    if isinstance(v, Scalar): return True
    if isinstance(v, Lst): return all(resolved(i) for i in v.items)
    if isinstance(v, Obj): return v.is_resolved()
    return False

def field_resolved(f): return len(f.stack) == 1 and resolved(f.stack[0])

def ignores(v):                                     # §1.2
    if isinstance(v, Scalar): return True
    if isinstance(v, Lst): return resolved(v)
    if isinstance(v, Obj): return v.flag
    return False

def ignores_stack(st): return ignores(st[-1])     # a stack ignores fallbacks iff its last entry does

def peek_ignores(st, k):
    """§3.2 W2: key k of the merged value `st` (top first) ignores fallbacks: walking the entries from the top,
    an object entry has k with a stack that ignores fallbacks before the walk reaches an entry that is not an
    object. On a single object that is its own field; on a kept stack it is Lightbend's peek
    [LB 1.4.10 ConfigDelayedMergeObject.java:246-325], the walk of child() (§3.4, J7)."""
    for layer in st:
        if not isinstance(layer, Obj): return False
        f = layer.get_field(k)
        if f is not None and ignores_stack(f.stack): return True
    return False



# §10.2 item 9: a value that folding under itself cannot change. It holds no substitution or
# concatenation that a look-back could reach through the stack that holds it: a scalar; a document
# list (a list's items look back through their own fields, never through the stack that holds the
# list); a list built while resolving only when resolved (under allowUnresolved it may be a kept form,
# which keeps every entry, as Lightbend writes it); an object when every entry of every field is.
INERT = {}
def inert(v):
    if isinstance(v, Scalar): return True
    if isinstance(v, Lst): return not v.built or resolved(v)
    if not isinstance(v, Obj): return False
    r = INERT.get(id(v))
    if r is not None and r[0] is v: return r[1]
    ok = True
    for k in v.keys():
        f = v.get_field(k)
        if f is not None and not all(inert(e) for e in f.stack): ok = False; break
    INERT[id(v)] = (v, ok)
    return ok

# ================================================================ §2 fallback
def fallback(top, existing):
    if existing is None: return top                                     # F1
    if not isinstance(existing, list): existing = list(existing)        # a parse-time deque reaching
    if not isinstance(top, list): top = list(top)                       # a join (§1.4 consolidation)
    if ignores_stack(top): return top                                   # F2
    if len(top) > 1: return top + existing                              # F3
    t = top[0]
    if len(existing) > 1 or isinstance(existing[0], (Subst, Concat, Unres)):   # F4
        return [t] + existing
    e = existing[0]
    if isinstance(t, Obj) and isinstance(e, Obj): return [merge_obj(t, e)]   # F5
    if isinstance(t, Obj):                                              # F6 (t is unflagged here)
        if resolved(t): return [flagged(t)]
        return [t] + existing
    return [t] + existing                                               # F7

def flagged(t):
    if not isinstance(t, Overlay): return Obj(t.fields, True)
    o = Overlay(list(t.layers), True)
    o.chain = t.chain           # a concatenation's overlay keeps its join-by-join fold (§10.2 item 1)
    return o

def fold_into(st, nxt):
    """fallback(st, nxt) for a private list st: F3/F4 extend it in place (§10.2)."""
    if ignores_stack(st): return st
    if len(st) > 1 or len(nxt) > 1 or isinstance(nxt[0], (Subst, Concat, Unres)) or isinstance(st[0], (Subst, Concat, Unres)):
        st.extend(nxt); return st
    return list(fallback(st, nxt))

def merge_obj(t, e):
    if PHASE[0] == 'resolve': return Overlay([t, e])
    out = {}
    synth = PHASE[0] == 'resolve'
    for k, f in e.fields.items():
        if k in t.fields:
            tf = t.fields[k]
            st = fallback(tf.stack, f.stack)
            out[k] = tf if st is tf.stack else Field(k, st, f.path, synth)   # F2 keeps the top slot
        else: out[k] = f
    for k, f in t.fields.items():
        if k not in out: out[k] = f
    return Obj(out, e.flag)

# ================================================================ parser (subset; §2.3 desugaring)
class P:
    def __init__(s, text, fname, chain=()):
        s.t, s.i, s.fname, s.depth = text, 0, fname, 0
        s.chain = chain                       # the files being parsed, outermost first (include cycles)
        s.deques = []                         # fields whose stack is a parse-time deque (freeze)
    def write(s, obj, k, top, path):
        """§2.2: stack(k) := fallback(top, stack(k)), in place: the parser owns every object and stack it
        builds, so F3/F4 put the new entries on top of the existing stack and F5 merges the new object
        into the existing one, without copying either (§10.2 item 8). Same result as fallback()."""
        ex = obj.fields.get(k)
        if ex is None:
            obj.fields[k] = f = Field(k, top, tuple(path) + (k,))
            if not isinstance(top, list): s.deques.append(f)              # a deque moved by F5
            return
        st = ex.stack
        if ignores_stack(top):                                           # F2
            ex.stack = list(top); return
        if len(top) > 1 or len(st) > 1 or isinstance(st[0], (Subst, Concat)):   # F3 / F4
            if not isinstance(st, deque): ex.stack = st = deque(st); s.deques.append(ex)
            st.extendleft(reversed(top)); return
        t, e = top[0], st[0]
        if isinstance(t, Obj) and isinstance(e, Obj):                    # F5, into e
            for kk, tf in t.fields.items(): s.write(e, kk, tf.stack, ex.path)
            return
        ex.stack = fallback(list(top), list(st))                         # F6 / F7 (two entries at most)
    def peek(s, n=0): return s.t[s.i + n] if s.i + n < len(s.t) else ''
    def err(s, m): raise SyntaxError('%s at %d in %s' % (m, s.i, os.path.basename(s.fname)))
    def skip_ws(s, nl=False):
        while True:
            c = s.peek()
            if c and ((c != '\n' and is_ws(c)) or (nl and c in '\n,')): s.i += 1
            elif c == '#' or (c == '/' and s.peek(1) == '/'):
                while s.peek() not in ('\n', ''): s.i += 1
            else: return
    def body(s, path, closing):
        obj = Obj()
        while True:
            s.skip_ws(nl=True)
            c = s.peek()
            if c == closing or (c == '' and closing == ''):
                if c: s.i += 1
                return obj
            if c == '': s.err('eof')
            if s.t.startswith('include', s.i) and (s.t[s.i+7:s.i+8] == '"' or (s.t[s.i+7:s.i+8] not in ('', '\n') and is_ws(s.t[s.i+7]))):
                s.i += 7; s.skip_ws()
                s.include(obj, s.qstring(), path); continue
            keys = s.keypath(); s.skip_ws(); c = s.peek()
            if c == '{': sep = '='
            elif c in ':=': sep = '='; s.i += 1
            elif c == '+' and s.peek(1) == '=': sep = '+='; s.i += 2
            else: s.err('expected separator')
            if sep == '+=' and s.depth > 0: s.err('+= inside a list')                # §2.3 [LB ConfigParser:262-276]
            s.skip_ws()
            full = tuple(path) + tuple(keys)
            if sep == '+=': s.depth += 1          # a += value counts as inside a list [LB ConfigParser.java:275]
            v = s.value(full)
            if sep == '+=': s.depth -= 1
            if sep == '+=': v = Concat([Subst(full, True), Lst([v])], full)
            s.put(obj, keys, v, path)
    def put(s, obj, keys, v, path):
        k = keys[0]
        if len(keys) > 1:
            inner = v
            for j in range(len(keys) - 1, 0, -1):
                inner = Obj({keys[j]: Field(keys[j], [inner], tuple(path) + tuple(keys[:j+1]))})
            v = inner
        s.write(obj, k, [v], path)
    def include(s, obj, fn, path):
        full = os.path.join(os.path.dirname(s.fname), fn)
        if not os.path.exists(full):              # Lightbend ignores a missing non-required include
            NOTES.add('missing include target ' + fn); return
        # `include ""` names the including file's directory (Lightbend ignores it: not a file it can parse)
        if not os.path.isfile(full): s.err('include target %r is not a file (not modelled)' % fn)
        if os.path.realpath(full) in s.chain:     # Lightbend: a Parse error once includes nest 50 deep
            s.err('include cycle: %s' % ' -> '.join([os.path.basename(f) for f in s.chain] + [fn]))
        sub = parse_file(full, chain=s.chain)
        if s.depth > 0 and not resolved(sub): s.err('include with substitutions inside a list')
        if path: sub = relativize(sub, tuple(path))
        for k, f in sub.fields.items():
            s.write(obj, k, f.stack, path)
    def keypath(s):
        keys = []; cur = ''; quoted = False                # quoted: the segment has a quoted part
        while True:
            c = s.peek()
            if c == '"': cur += s.qstring(); quoted = True
            elif c == '.':
                if not cur and not quoted: s.err(EMPTY_SEGMENT)
                keys.append(cur); cur = ''; quoted = False; s.i += 1
            elif c == '`': s.err(BACKTICK)
            elif c and not is_ws(c) and c not in ':={}+[],#$"' and not (c == '/' and s.peek(1) == '/'): cur += c; s.i += 1
            else: break
        if keys and not cur and not quoted:          # a trailing '.': refused where the key ends at its separator;
            k = s.i                                   # otherwise (`a. b`, `a.${b}`) the key goes on, as before
            while k < len(s.t) and s.t[k] != '\n' and is_ws(s.t[k]): k += 1
            if s.t[k:k+1] in (':', '=', '{') or s.t.startswith('+=', k): s.err(EMPTY_SEGMENT)
        keys.append(cur)
        if not keys[0] and len(keys) == 1: s.err('empty key')
        return keys
    def qstring(s):
        if s.peek() != '"': s.err('expected string')
        if s.t.startswith('"""', s.i):
            j = s.t.find('"""', s.i + 3)
            if j < 0: s.err('unterminated triple-quoted string')   # Lightbend: a parse error at end of input
            r = s.t[s.i+3:j]; s.i = j + 3; return r
        s.i += 1; out = ''
        while s.peek() != '"':
            c = s.peek()
            if c == '' or c == '\n': s.err('unterminated string')
            if c < ' ': s.err('raw control character in a quoted string')   # S1.2.4 [LB Tokenizer.java:505-507]
            if c == '\\' and s.peek(1) == 'u':
                out += s.unicode_escape()
            elif c == '\\':
                if s.peek(1) not in ('"', '\\', '/', 'b', 'f', 'n', 'r', 't'): s.err('invalid escape')   # S1.2.2 [LB Tokenizer]
                out += {'n': '\n', 't': '\t', 'r': '\r', 'b': '\b', 'f': '\f'}.get(s.peek(1), s.peek(1)); s.i += 2
            else: out += c; s.i += 1
        s.i += 1
        return out
    def unicode_escape(s):
        """\\uXXXX at s.i, decoded (§10.3 weighs text after escape decoding). A surrogate pair is one
        character; a lone surrogate stays a lone code unit (weighed as the 3 bytes of U+FFFD)."""
        def unit(i):
            h = s.t[i + 2:i + 6]
            if len(h) != 4 or any(ch not in '0123456789abcdefABCDEF' for ch in h): s.err('bad \\u escape')
            return int(h, 16)
        u = unit(s.i); s.i += 6
        if 0xD800 <= u <= 0xDBFF and s.t.startswith('\\u', s.i):
            lo = unit(s.i)
            if 0xDC00 <= lo <= 0xDFFF:
                s.i += 6
                return chr(0x10000 + ((u - 0xD800) << 10) + (lo - 0xDC00))
        return chr(u)
    def value(s, path):
        pieces = []; toks = []                       # toks: the pieces read as unquoted tokens
        while True:
            c = s.peek()
            if c in ('', '\n', ',', '}', ']') or c == '#' or (c == '/' and s.peek(1) == '/'): break
            if c != '\n' and is_ws(c):
                j = s.i
                while s.peek() and s.peek() != '\n' and is_ws(s.peek()): s.i += 1
                pieces.append(Ws(s.t[j:s.i])); continue
            if c == '{': s.i += 1; pieces.append(s.body(path, '}'))
            elif c == '[': s.i += 1; s.depth += 1; pieces.append(s.array(path)); s.depth -= 1
            elif c == '"': pieces.append(Scalar('str', s.qstring(), None, True))
            elif c == '$' and s.peek(1) == '{':
                s.i += 2; opt = False
                if s.peek() == '?': opt = True; s.i += 1
                j = s.t.find('}', s.i)
                if j < 0: s.err('unterminated substitution')   # [LB Tokenizer: "${ was not closed with a }"]
                expr = s.t[s.i:j].strip(WS_NOT_NL); s.i = j + 1   # only the ends: whitespace next to a dot stays
                if ''.join(ch for ch in expr if not is_ws(ch)).endswith('[]'): s.err('${X[]} list expansion is not modelled')
                pieces.append(Subst(tuple(split_path(expr)), opt, 0))
            else:
                j = s.i
                while s.peek() and not is_ws(s.peek()) and s.peek() not in ',}]$"{[#' and not (s.peek() == '/' and s.peek(1) == '/'): s.i += 1
                if j == s.i: s.err('bad char %r' % c)
                t = s.t[j:s.i]
                if '`' in t: s.err(BACKTICK)
                if '+' in t and not plus_as_text(t): s.err(PLUS)
                pieces.append(unquoted(t)); toks.append(pieces[-1])
        while pieces and isinstance(pieces[-1], Ws): pieces.pop()
        while pieces and isinstance(pieces[0], Ws): pieces.pop(0)
        if not pieces: s.err('empty value')
        # An unquoted token that Lightbend reads otherwise when it can end up the whole value (alone, or next
        # to only optional substitutions, which may be missing; `${?b}1.` is refused even with b defined): a
        # whole number within Java's long with an exponent '+' (us35: Lightbend writes `1e+5` as 100000), or
        # text that Java's parseDouble reads as a number (`1.`, `1.e+5`). Next to anything else, whitespace
        # included, only the token's text counts, and that is the same.
        rest = [p for p in pieces if not (isinstance(p, Subst) and p.optional)]
        if len(rest) == 1 and any(rest[0] is x for x in toks):
            t = rest[0].text
            if (rest[0].kind == 'num' and '+' in t and whole_long(float(t))) or TRAILING_DOT.fullmatch(t):
                s.err(NUMBER_LEX)
        v = make_concat(pieces)
        if isinstance(v, Scalar) and v.kind == 'num' and not finite(v.v):
            s.err('invalid float %r (E19)' % v.text)      # refused: E19's overflow rule is not modelled; as text
                                                          # in a concatenation the number is fine (`${a}1e999`)
        if isinstance(v, Concat): v.fpath = tuple(path)
        return v
    def array(s, path):
        items = []
        while True:
            s.skip_ws(nl=True)
            if s.peek() == ']': s.i += 1; return Lst(items)
            items.append(s.value(path))

def split_path(expr):
    """The segments of a substitution path whose ends are already trimmed. Whitespace inside it is part of
    a segment, next to a dot too (`${a. b}` is a." b"), as Lightbend keeps the whitespace between tokens."""
    out = []; cur = ''; i = 0; quoted = False
    while i < len(expr):
        c = expr[i]
        if c == '"':                                  # decoded like a quoted key (escapes, \\uXXXX)
            q = P(expr, '<path>'); q.i = i; cur += q.qstring(); i = q.i; quoted = True
        elif c == '.':
            if not cur and not quoted: raise SyntaxError(EMPTY_SEGMENT + ' in a substitution path')
            out.append(cur); cur = ''; i += 1; quoted = False
        else:
            k = i
            while i < len(expr) and expr[i] not in '".': i += 1
            if '\n' in expr[k:i]: raise SyntaxError('newline in a substitution path')   # [LB: BadPath]
            cur += expr[k:i]
    if out and not cur and not quoted: raise SyntaxError(EMPTY_SEGMENT + ' in a substitution path')
    out.append(cur)
    return out

def finite(n):
    try: return math.isfinite(float(n))
    except OverflowError: return False

NUM = re.compile(r'^-?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?$')     # ASCII digits only
INT_DIGITS = 4300                     # sys.int_info.default_max_str_digits on Python 3.11+

# Lexing the model does not do (docs/resolution-model.md §0: the lexer is out of scope). Where its plain
# reading of an unquoted token could differ from Lightbend's number lexing or reserved characters, it
# refuses the input with a parse error instead of giving a value. [LB Tokenizer.java pullNumber,
# notInUnquotedText; Path / PathParser for empty elements]
PLUS = "'+' outside quotes is not modelled (number lexing)"
NUMBER_LEX = 'a number in this form is not modelled (number lexing)'
BACKTICK = 'a backtick outside quotes is not modelled'
EMPTY_SEGMENT = "an empty path element (a leading, trailing or doubled '.') is not modelled"
EXP_PLUS = re.compile(r'-?[0-9]+(\.[0-9]*)?[eE]\+[0-9]+')     # parseDouble takes `1.e+5` too
TRAILING_DOT = re.compile(r'-?[0-9]+\.([eE][+-]?[0-9]+)?')    # `1.`, `1.e5`: Java's parseDouble reads a number

def whole_long(v):
    """Lightbend's ConfigNumber.newNumber turns a whole double within long into a long: -2^63 is a long,
    +2^63 and beyond stay a double (measured on 1.4.10), which the model writes the same way."""
    return v.is_integer() and -2 ** 63 <= v < 2 ** 63

def plus_as_text(t):
    """True when the token's only '+' is the exponent sign of the number it starts with, and that number
    ends where Lightbend's greedy run of number characters ends: then Lightbend's number token and the text
    after it concatenate into the token's own text, as the model reads it (`1e+5ms`). Any other '+' is a
    reserved character or a number run Java does not parse (`1+2`, `1e+x`, `1e+5.5`, `x1e+5`). A leading
    `true`, `false` or `null` (or several) is a token of its own in Lightbend, so the number may start
    after it. A number run before it (`1true1e+5`) is not looked through: refused, though Lightbend reads text."""
    while t.startswith(('true', 'false', 'null')):
        t = t[5:] if t.startswith('false') else t[4:]
    m = EXP_PLUS.match(t)
    return bool(m) and t.count('+') == 1 and (m.end() == len(t) or t[m.end()] not in '0123456789eE+-.')

def unquoted(t):
    if t == 'true': return Scalar('bool', True, t)
    if t == 'false': return Scalar('bool', False, t)
    if t == 'null': return Scalar('null', None, t)
    if NUM.match(t):
        # 01 is 1 (leading-zero-value/). An integer of more than INT_DIGITS significant digits is read as a
        # float, which is infinite there and refused by E19 when it stands alone: int() would take Python
        # 3.11+'s 4,300-digit limit for a crash (leading zeros count there), while 3.8-3.10 have none, so
        # every version reads the same. int() only ever sees the significant digits.
        if re.fullmatch(r'-?[0-9]+', t):
            u = t.lstrip('-').lstrip('0') or '0'
            v = (-int(u) if t[0] == '-' else int(u)) if len(u) <= INT_DIGITS else float(t)
        else: v = float(t)
        return Scalar('num', v, t)
    return Scalar('str', t, t, False)

def to_string(v):
    if isinstance(v, Scalar):
        return v.v if v.kind == 'str' else v.text
    return None

class HardError(Exception): pass      # aborts the whole resolve (§6.3)
class ReEntry(Exception):              # a re-entry on its way out through the cycle's frames (§6.3, E23 rule 1)
    def __init__(s, kind, marker=None, empty=None):
        s.kind = kind                      # 'marker' (an active substitution again) or 'empty' (EMPTY in a view)
        s.marker = marker                  # case (a): the (Subst, V_slots) that was needed again
        s.empty = empty                    # case (b): the EMPTY reached (its `owned`: the frames that end the cycle)
        s.closing = None                   # the closing substitution: the innermost frame, the first to see it
        s.hops = 0                         # frames it has passed outward (§10.3: 0 and its own marker is a self re-entry)

# ================================================================ §10.3 [o3co] limits after a cycle break
LOOKUP_LIMIT = 100000                  # L: lookups started while armed, per resolve
WEIGHT_PER_VALUE = 10000               # B = WEIGHT_PER_VALUE x document values, per resolve
LIMIT_ERROR = 'ResolutionLimit: resolution limit exceeded after a cycle break'

def document_values(v):
    """§10.3: the number of values in the parsed document (after §1.4 and §2), counted once before
    resolving. A scalar, a substitution, a list and an object count 1 each (an empty list or object
    too); a list adds its items, an object every entry of every slot's stack (keys count nothing); a
    concatenation counts only its pieces."""
    n, todo = 0, [v]
    while todo:
        x = todo.pop()
        if isinstance(x, Concat): todo.extend(x.pieces); continue
        n += 1
        if isinstance(x, Lst): todo.extend(x.items)
        elif isinstance(x, Obj):
            for f in x.fields.values(): todo.extend(f.stack)
    return n

def text_weight(t):
    """§10.3: UTF-8 bytes / 16 of the decoded text. A high surrogate followed by a low one is one
    character (4 bytes), however they came together; any other surrogate counts 3 bytes, as U+FFFD."""
    t = t.encode('utf-16-le', 'surrogatepass').decode('utf-16-le', 'replace')
    return len(t.encode('utf-8')) // 16

def own_weight(v):
    """§10.3: 1, plus 1 per 16 UTF-8 bytes of a scalar's text. Keys count nothing (renaming a key
    never changes an outcome, §11)."""
    if isinstance(v, Scalar): return 1 + text_weight(v.v if v.kind == 'str' else v.text)
    return 1

# ================================================================ §10.4 [o3co] the size of a value
SIZE_ALLOWANCE = 5000000               # W: what substitutions may add to the document's own size D
SIZE_ERROR = 'ResolutionLimit: resolved value too large'

def document_size(v):
    """§10.4 D: the document as document_values counts it, each value with its own weight and each key with
    its text."""
    n, todo = 0, [v]
    while todo:
        x = todo.pop()
        if isinstance(x, Concat): todo.extend(x.pieces); continue
        n += own_weight(x)
        if isinstance(x, Lst): todo.extend(x.items)
        elif isinstance(x, Obj):
            for k, f in x.fields.items():
                n += text_weight(k)
                todo.extend(f.stack)
    return n

def join_weight(pieces):
    """§10.3: what a join builds: a scalar's own weight, a list's items, 1 for an object; a
    whitespace piece that §1.3 rule 3 drops (after a list or an object) counts nothing."""
    w, prev = 0, None
    for v in pieces:
        if (isinstance(prev, (Lst, Obj)) and isinstance(v, Scalar) and v.kind == 'str' and not v.quoted
                and all(is_ws(c) for c in v.v)):
            continue
        w += own_weight(v) if isinstance(v, Scalar) else 1 + len(v.items) if isinstance(v, Lst) else 1
        prev = v
    return w

# §1.3 whitespace: exactly the 29 code points of Lightbend's ConfigImplUtil.isWhitespace [LB 1.4.10
# ConfigImplUtil.java:104-121: ' ', '\n', U+00A0, U+2007, U+202F, U+FEFF, then Character.isWhitespace],
# enumerated over U+0000-U+10FFFF on JDK 17, 21 and 26 (#168). Every whitespace decision of the model uses
# it: the lexer (newline is '\n' alone), §1.3 rule 3, and the trim of a substitution path's two ends. Not
# str.isspace() or str.strip(): Python adds U+0085 (NEL), which Lightbend reads as text, and strip() also
# leaves U+FEFF.
WS = frozenset('\t\n\x0b\x0c\r\x1c\x1d\x1e\x1f \u00a0\u1680' + ''.join(map(chr, range(0x2000, 0x200b)))
               + '\u2028\u2029\u202f\u205f\u3000\ufeff')
WS_CHARS = ''.join(sorted(WS))
WS_NOT_NL = WS_CHARS.replace('\n', '')
def is_ws(c): return c in WS

# §1.3 rule 0: the S15 numeric-key conversion of an object next to a list. A key is an index when it is a
# canonical non-negative decimal integer within Java's int range (S15.5, and E2-E4: `00`, `+1` and `-0` are
# not indexes; Lightbend's Integer.parseInt also takes those, and non-ASCII digits, which o3co does not).
INDEX_KEY = re.compile(r'(?:0|[1-9][0-9]{0,9})\Z')   # at most 10 digits: int() never sees a huge key
INDEX_MAX = 2 ** 31 - 1
def is_index_key(k): return INDEX_KEY.match(k) is not None and int(k) <= INDEX_MAX

def numeric_object_to_list(o):
    """The list an object converts to (S15.3-S15.7), or None when no key is an index (S15.4, S15.5: the join
    then fails as rule 4 says). Items in index order, gaps closed (S15.6, S15.7). An item is the key's value.
    While resolving, a stack of several entries (a value kept unresolved, §8.2) stays one item, as Lightbend
    keeps its delayed merge; under allowUnresolved an item may also be a substitution left as itself, as
    Lightbend keeps its ConfigReference (such results are never written out). While parsing, a stack of
    several entries (`{"0":1,"0":${?x}}`) would have to become one item resolved as a stack, which the model
    does not represent: it refuses the case (README, "does not model").
    [LB 1.4.10 DefaultTransformer.java:83-110]"""
    idx = []
    for k in o.keys():
        if is_index_key(k): idx.append((int(k), k))
    if not idx: return None
    items = []
    for _, k in sorted(idx):
        st = o.get_field(k).stack
        if len(st) == 1: items.append(st[0])
        elif PHASE[0] == 'resolve': items.append(Partial(list(st)))
        else: raise HardError('internal: not modelled: §1.3 rule 0 while parsing, with an index key of several '
                              'entries (%r); Lightbend keeps them as one delayed-merge item' % k)
    return Lst(items)

def join(builder, right, owned=None):  # §1.3 [LB ConfigConcatenation.join]
    """`owned`: the overlays this concatenation built (id -> overlay, so an id is never reused). While resolving, an object joined onto
    one of them is pushed on top of it in place, so the object joins of one concatenation build one overlay,
    as a walk's do (§10.2 item 1); fallback()'s F5 would nest one overlay per join."""
    left = builder[-1]
    if isinstance(left, Obj) and isinstance(right, Lst) or isinstance(left, Lst) and isinstance(right, Obj):
        obj = left if isinstance(left, Obj) else right   # rule 0
        conv = numeric_object_to_list(obj)
        if conv is not None:
            if obj is left: left = builder[-1] = conv
            else: right = conv
    if isinstance(left, Obj) and isinstance(right, Obj):
        if owned is not None and PHASE[0] == 'resolve' and not ignores(right):     # F5, as fallback() gives it
            if isinstance(left, Overlay) and owned.get(id(left)) is left: left.push_top(right)
            else:
                ov = builder[-1] = Overlay(deque([right, left])); ov.chain = True; owned[id(ov)] = ov
            return
        st = fallback([right], [left])
        if len(st) != 1: raise HardError('internal: unresolved object concatenation')
        builder[-1] = st[0]; return
    if isinstance(left, Lst) and isinstance(right, Lst): builder[-1] = Lst(left.items + right.items); return
    if (isinstance(left, (Lst, Obj)) and isinstance(right, Scalar) and right.kind == 'str' and not right.quoted
            and all(is_ws(c) for c in right.v)): return    # whitespace only [LB 1.4.10 ConfigConcatenation.java:84-89]
    if isinstance(left, (Subst, Concat)) or isinstance(right, (Subst, Concat)): builder.append(right); return
    s1, s2 = to_string(left), to_string(right)
    if s1 is None or s2 is None: raise HardError('WrongType: cannot concatenate object or list with a non-object-or-list')
    builder[-1] = Scalar('str', s1 + s2, None, True)

def consolidate(pieces):
    out, owned = [], {}
    for p in pieces:
        for q in (p.pieces if isinstance(p, Concat) else [p]):
            if not out: out.append(q)
            else: join(out, q, owned)
    return out

def make_concat(pieces):
    cleaned = []
    for i, p in enumerate(pieces):
        if isinstance(p, Ws):
            prev = cleaned[-1] if cleaned else None
            nxt = pieces[i + 1] if i + 1 < len(pieces) else None
            if isinstance(prev, (Obj, Lst)) or isinstance(nxt, (Obj, Lst)): continue
        cleaned.append(p)
    if len(cleaned) == 1: return cleaned[0]
    c = consolidate(cleaned)
    return c[0] if len(c) == 1 else Concat(c)

def relativize(v, prefix):             # §7.1 [LB relativized]
    if isinstance(v, Subst): return Subst(prefix + v.path, v.optional, v.prefix + len(prefix))
    if isinstance(v, Concat): return Concat([relativize(p, prefix) for p in v.pieces], prefix + v.fpath)
    if isinstance(v, Lst): return Lst([relativize(p, prefix) for p in v.items])
    if isinstance(v, Obj):
        return Obj({k: Field(k, [relativize(x, prefix) for x in f.stack], prefix + f.path) for k, f in v.fields.items()}, v.flag)
    return v

def parse_file(fname, text=None, chain=()):
    """Parse a file, or `text` as if it were the file `fname` (includes resolve next to `fname`). `chain`: the
    files whose includes lead here, so that an include cycle is a parse error, not a recursion."""
    # a text document is not the file it is named after: only a file read from disk joins the chain
    p = P(open(fname, encoding='utf-8', newline='').read() if text is None else text, fname,
          chain + ((os.path.realpath(fname),) if text is None else ()))
    p.skip_ws(nl=True)
    if p.peek() == '{': p.i += 1; root = p.body((), '}')
    else: root = p.body((), '')
    for f in p.deques:                    # the parse-time deques of write() become lists again, once
        if not isinstance(f.stack, list): f.stack = list(f.stack)
    return root

def has_path(v, path):
    """True if a resolved value has the whole path (§5.3 presence)."""
    for k in path:
        f = v.get_field(k) if isinstance(v, Obj) else None
        if f is None or len(f.stack) != 1: return False
        v = f.stack[0]
    return True

def keeps_unresolved(st):
    """§8.2: a multi-entry stack with an entry kept unresolved is a kept stack."""
    return len(st) > 1 and any(isinstance(x, Unres) for x in st)

def kept_object_stack(v):
    """§8.2 / J7: a kept stack whose top entry is an object, with the value kept unresolved below it."""
    return (isinstance(v, Partial) and isinstance(v.stack[0], Obj)
            and any(isinstance(x, Unres) for x in v.stack[1:]))

NOT_RESOLVED_JOIN = 'NotResolved: an unresolved merge with an object on top next to a list in a concatenation'

def pending_object(v):
    """§8.2: a multi-entry value with an object on top that does not carry ignored fallbacks (Lightbend's
    ConfigDelayedMergeObject that its ConfigReference substitutes, ConfigReference.java:113-118)."""
    return isinstance(v, Partial) and isinstance(v.stack[0], Obj) and not carries_stack(v.stack)

def carries(v):                                       # [LB 1.4.10 SimpleConfigObject.carriesIgnoredFallback]
    if isinstance(v, Obj): return v.carries()
    return False

def carries_stack(st):
    if len(st) == 1: return carries(st[0])
    return ignores_stack(st) or any(carries(x) for x in st)

def substs_in(v, out):
    if isinstance(v, Subst): out.add(id(v))
    elif isinstance(v, Concat):
        for p in v.pieces: substs_in(p, out)
    elif isinstance(v, Lst):
        for p in v.items: substs_in(p, out)
    elif isinstance(v, Obj):
        for f in v.fields.values():
            for x in f.stack: substs_in(x, out)
    return out

# ================================================================ §4 views
class Empty:
    """EMPTY substitute: nothing below the entry. `owned` = substitutions written inside that bottom entry."""
    def __init__(s, entry): s.owned = substs_in(entry, set())

class SubRef:
    """A substitute (§4.2): the entries of `stack` from `start`, folded with fallback on first use."""
    def __init__(s, stack, start):
        s.stack, s.start, s._v, s._owned = stack, start, None, None
    @property
    def owned(s):
        """The substitutions written inside the entry this substitute stands under (E23 rule 1: the ones its
        look-back answers, §6.3)."""
        if s._owned is None: s._owned = substs_in(s.stack[s.start - 1], set())
        return s._owned
    def value(s):
        if s._v is None:
            rest = s.stack[s.start:]
            if not rest: s._v = Empty(s.stack[s.start - 1])
            else:
                m = [rest[0]]
                for v in rest[1:]:
                    if ignores_stack(m): break                            # F2: nothing below is kept
                    if len(m) > 1 or isinstance(m[0], (Subst, Concat)): m.append(v)   # F3 / F4, in place
                    else: m = list(fallback(m, [v]))
                s._v = m
        return s._v

def _kpath(k): return k[2] if k[0] == 'slot' else k[1]

class View:
    """Maps document slots by identity (key ('slot', id, path)) and merged leaves by path and entries
    (key ('path', path, entries), §3.5)."""
    def __init__(s, m=None):
        s.m = m or {}
        s.key = frozenset((k, id(v)) for k, v in s.m.items())
        s.slot_key = frozenset((k, id(v)) for k, v in s.m.items() if k[0] == 'slot')   # §6.1 markers
    def get(s, F):
        if F.synth: return s.m.get(('path', F.path, F.content()))
        return s.m.get(('slot', id(F.origin), F.origin.path))
    def with_(s, F, sub):
        m = dict(s.m)
        m[('path', F.path, F.content()) if F.synth else ('slot', id(F.origin), F.origin.path)] = sub
        return View(m)
    def below(s, path, strict=False):
        n = len(path)
        return frozenset((k, id(v)) for k, v in s.m.items()
                         if _kpath(k)[:n] == tuple(path) and (len(_kpath(k)) > n or not strict))

# ================================================================ §3-§6 resolver
class Resolver:
    def __init__(s, root, env, allow_unresolved=False):
        s.root, s.env, s.allow_unresolved = root, env, allow_unresolved
        INERT.clear()
        s.smemo, s.cmemo, s.stmemo = {}, {}, {}
        s.smemo_view = {}
        s.active = set()
        s.subcache = {}
        s.notes = set()
        s.keep = []
        s.intern = {}
        s.subst_cache = {}
        s.journal = []
        s.weight_limit = WEIGHT_PER_VALUE * document_values(root)   # §10.3 B
        s.size_limit = SIZE_ALLOWANCE + document_size(root)         # §10.4 D + W
        s.build_limit = s.size_limit + document_values(root) ** 2 // 8         # §10.4 D + W + V^2 / 8
        s.built = 0                 # §10.4: weight built by concatenations and kept stacks
        s.size_cache = {}           # §10.4: size per value instance (saturating)
        s.depth = 0                 # active substitution frames (§6.1 step 3)
        s.armed = False             # §10.3: a cycle broke inside the current outermost frame
        s.lookups = 0               # §10.3: lookups started while armed
        s.weight = 0                # §10.3: weight built while armed
        s.wcache = {}               # §10.3: written-out weight per value instance (saturating)
        s.raw = 0                   # J7: > 0 during find's second descent through a kept stack (§5.3)
        # J7: restricted results computed during such descents, where no full result answered; reused only
        # by them (a separate memo, journalled like the others, §5.4)
        s.rawst, s.rawsub = {}, {}
        # §3.4 / J1: the paths that Lightbend's peek gave up on, per view: not found (Lightbend's
        # MemoKey(root, path) keeps the not-found); `peek_nf` marks a give-up in the current descent
        s.notfound, s.peek_nf = {}, False

    def charge(s, w, at):
        s.weight += w
        if s.weight > s.weight_limit:
            raise HardError(LIMIT_ERROR + ': more than %d weight units built (%r)' % (s.weight_limit, at))

    def weigh(s, v):
        """§10.3: the written-out weight of a resolved value, saturated just above B."""
        return s.written_out(v, s.wcache, s.weight_limit, lambda k: 0)

    def build(s, w, at):
        """§10.4: what concatenations and kept stacks build, summed over the resolve, armed or not."""
        s.built += w
        if s.built > s.build_limit:
            raise HardError(SIZE_ERROR + ': more than %d weight units built (%r)' % (s.build_limit, at))

    def check_size(s, v):
        """§10.4: the result is at most D + W. Its size is the written-out weight of §10.3 with the text of the
        keys."""
        if s.written_out(v, s.size_cache, s.size_limit, text_weight) > s.size_limit:
            raise HardError(SIZE_ERROR + ': more than %d weight units' % s.size_limit)

    def written_out(s, v, cache, limit, key_weight):
        """The written-out weight of a value, a shared part counted each time it appears; cached per instance
        and saturated just above `limit`, so each instance is weighed once."""
        while isinstance(v, Substituted): v = v.base   # §10.3: a §5.5 result met directly weighs as its base
        k = id(v)
        if k in cache: return cache[k][0]
        w = own_weight(v)
        if isinstance(v, Obj): w += sum(key_weight(key) for key in v.fields)
        parts = (v.items if isinstance(v, Lst) else [x for f in v.fields.values() for x in f.stack] if isinstance(v, Obj)
                 else v.pieces if isinstance(v, Unres)      # an unresolved value: 1 + the pieces it keeps
                 else v.stack if isinstance(v, Partial) else ())    # a kept merge stack: 1 + its entries
        for x in parts:
            if w > limit: break
            w += s.written_out(x, cache, limit, key_weight)
        w = min(w, limit + 1)
        cache[k] = (w, v)
        return w

    def resolve_document(s):
        """The whole document, resolved (§3.1), held to §10.4."""
        r = s.resolve_obj(s.root, View(), None)
        s.check_size(r)
        return r

    def substitute(s, stack, start, synth=False):         # §4.2
        """The substitute below index start-1, as a lazy reference: folded only when a lookup needs it (§10)."""
        key = (id(stack), start)          # a synthesized stack is interned by content first (walk)
        if key not in s.subcache: s.subcache[key] = SubRef(stack, start)
        return s.subcache[key]

    def stack_of(s, F, view):
        m = view.get(F)
        return F.stack if m is None else m.value()

    def value_of(s, F, view, restrict, need_path=None):
        st = s.stack_of(F, view)
        vk = view.below(F.path)
        full = s.stmemo.get((id(F), id(st), vk, None))
        if full is not None:
            if restrict is None: return full
            # §5.3: a full result satisfies a restricted request, except that presence is judged on the raw value;
            # and never while a kept stack is walked again (J7), so a leaf stays as the restriction leaves it
            if not s.raw and (need_path is None or has_path(full, need_path)): return full
        # restricted results: the memo, or during the second descent (J7) that descent's own memo only
        memo = s.rawst if s.raw and restrict is not None else s.stmemo
        if restrict is not None:
            r = memo.get((id(F), id(st), vk, restrict))
            if r is not None: return r
        r = s.walk(F, st, view, restrict)
        if r is not MISSING:
            s.remember(memo, (id(F), id(st), vk, restrict), r)
            s.keep.append((F, st))                 # keep the keyed objects alive, so their ids are never reused
        return r

    def walk(s, F, st, view, restrict):                   # §3.2
        merged, own = None, None
        seen, kept = {}, False                    # §10.2 item 9: the entries folded so far, by identity
        if F.synth and len(st) > 1:
            # a merged leaf is rebuilt by every lookup: intern it by content, once per walk (§3.5, §10.2)
            st = s.intern.setdefault(tuple(id(x) for x in st), st)
        for idx, e in enumerate(st):
            step(1)
            if merged is not None and ignores_stack(merged): break                       # W1 cut
            if isinstance(e, (Subst, Concat)):
                if len(st) > 1: v2 = view.with_(F, s.substitute(st, idx + 1, F.synth))   # W3 look-back
                else: v2 = view
                r = s.resolve(e, v2, restrict)
            else:
                # W2 shadow skip: merged is one object, or a kept stack (§8.2) with an object on top
                # [LB ConfigDelayedMerge.java:140-148, `merged instanceof AbstractConfigObject`, which a
                # ConfigDelayedMergeObject passes; allKeysShadowed :183-197 peeks each key]
                if (merged is not None and isinstance(merged[0], Obj) and isinstance(e, Obj) and e.fields
                        and (len(merged) == 1 or keeps_unresolved(merged))
                        and all(peek_ignores(merged, k) for k in e.fields)):
                    continue
                r = s.resolve(e, view, restrict)                                          # W4 forward
            if r is MISSING: continue                                                     # W5
            rs = r.stack if isinstance(r, Partial) else [r]
            step(len(rs))
            if merged is not None:
                # §10.2 item 9: an inert entry already folded in this walk (the same instance) adds
                # nothing. Without this, a restricted walk over twice-written aliases of a list kept
                # both copies at every level (2^n). A value that is not inert is folded again: its
                # copy can be reached by a look-back (rv159, rv160). Once a value kept unresolved
                # (§8.2) is met, nothing after it is skipped: the kept form keeps every entry, as
                # Lightbend writes it. Membership is by identity in a map, so each step stays O(1).
                if not kept:
                    rs = [x for x in rs if not (seen.get(id(x)) is x and inert(x))]
                    if not rs: continue
            for x in rs: seen[id(x)] = x
            kept = kept or any(isinstance(x, Unres) for x in rs)
            if (merged is not None and len(merged) == 1 and len(rs) == 1 and isinstance(merged[0], Obj)
                    and isinstance(rs[0], Obj) and not merged[0].flag):
                # F5 object over object: one overlay per walk, extended in place (§10)
                if merged[0] is not own: own = Overlay([merged[0]]); merged = [own]
                own.append(rs[0])
            else:
                merged = rs if merged is None else fallback(merged, rs)
        if merged is None: return MISSING
        if len(merged) == 1: return merged[0]
        # §10.4: a kept stack (§8.2). A restricted walk also returns stacks that are only not resolved yet (§3.4)
        if restrict is None or keeps_unresolved(merged): s.build(1 + len(merged), '.'.join(F.path))
        return Partial(merged)

    def resolve(s, v, view, restrict):
        if isinstance(v, Scalar): return v
        if isinstance(v, Lst):
            if restrict is not None: return v                                             # §3.4 list under restriction
            out = []
            for it in v.items:
                r = s.resolve(it, view, None)
                if r is not MISSING: out.append(r)
            return Lst(out)
        if isinstance(v, Obj): return s.resolve_obj(v, view, restrict)
        if isinstance(v, Subst): return s.resolve_subst(v, view, restrict)
        if isinstance(v, Concat): return s.resolve_concat(v, view)
        if isinstance(v, (Unres, Partial)): return v       # §8.2: an unresolved value or kept stack read again stays itself
        raise HardError('internal resolve %r' % (v,))

    def resolve_concat(s, c, view):                       # §1.3, §5.2
        ck = (id(c), view.below(c.fpath, strict=True))
        if ck in s.cmemo: return s.cmemo[ck]
        out = []
        for p in c.pieces:
            r = s.resolve(p, view, None)
            if r is not MISSING: out.append(r)
        # a kept concatenation as a piece is flattened into this one, as Lightbend flattens nested
        # concatenations: its known pieces then meet their new neighbours (§8.2)
        out = [p for x in out for p in (x.pieces if isinstance(x, Unres) and isinstance(x.src, Concat) else [x])]
        if not out: r = MISSING
        elif any(isinstance(x, (Unres, Partial)) for x in out):
            # §8.2: kept, not joined, when a piece is an unresolved substitution or a kept stack. (An
            # unresolved object or list is still joined as §1.3 joins it: objects merge, lists
            # concatenate, and an object next to a list is converted by rule 0 or is a type error, as in Lightbend.) It weighs
            # 1 + each piece it keeps, each resolved piece on its own, and nothing is charged at a join
            # (§10.3). The joins Lightbend still makes are checked, left to right (check_kept_joins).
            s.build(1 + join_weight(out), c)               # §10.4: before the joins that are only checked
            s.check_kept_joins(out)
            r = Unres(c, out)
        else:
            w = join_weight(out)                           # before the join
            if s.armed: s.charge(w, c)                     # §10.3
            if len(out) > 1: s.build(w, c)                 # §10.4
            j = consolidate(out)
            if len(j) != 1: raise HardError('internal: concatenation did not join')
            r = j[0]
        if ck in s.cmemo: return s.cmemo[ck]               # first completed result wins
        if r is not MISSING: s.remember(s.cmemo, ck, r)
        return r

    def check_kept_joins(s, out):
        """§8.2: the joins of a kept concatenation's pieces that Lightbend still makes, left to right as §1.3 joins
        them; the joined values are dropped (not kept, not charged, §10.3).
        - Adjacent joinable pieces are joined: a type error among them is raised (E12).
        - A pending merge with an object on top that does not carry ignored fallbacks joins like an object: an
          object after it merges into it and leaves it pending (Lightbend's right.withFallback(left) is still a
          ConfigDelayedMergeObject), the whitespace after it is dropped, and next to a list it is NotResolved. Lightbend's join tries to convert
          the object to a list, and an unresolved merge has no keys to convert [LB ConfigConcatenation.join ->
          DefaultTransformer.java:83-93 keySet() -> ConfigDelayedMergeObject.java:195-202]."""
        run, prev, pending = [], None, False          # pending: prev is a pending merge (classified once)
        owned = {}                                    # one overlay per run of object joins (§10.2 item 1)
        for x in out:
            if isinstance(x, (Unres, Partial)):
                xp = pending_object(x)
                if xp and isinstance(prev, Lst): raise HardError(NOT_RESOLVED_JOIN)
                run, prev, pending = [], x, xp
                continue
            if pending:
                if isinstance(x, Lst): raise HardError(NOT_RESOLVED_JOIN)
                if isinstance(x, Obj): continue
                if isinstance(x, Scalar) and x.kind == 'str' and not x.quoted and all(is_ws(ch) for ch in x.v): continue
            if run: join(run, x, owned)
            else: run = [x]
            prev, pending = run[-1], False

    def resolve_obj(s, o, view, restrict):
        if restrict is None:
            out = {}
            for k, F in o.fields.items():
                if isinstance(s.stack_of(F, view), Empty): continue                       # §4.3 absent
                r = s.value_of(F, view, None)
                if r is MISSING: continue
                out[k] = Field(k, r.stack if isinstance(r, Partial) else [r], F.path)
            return Obj(out, o.flag)
        k, rest = restrict[0], restrict[1:]
        return s.drop_empty(s.resolve_obj_restricted(o, view, k, rest), o, view, k)

    def drop_empty(s, res, o, view, k):
        """§4.3: in a restricted result, a key other than the restriction's own that the view maps to EMPTY is
        absent, as in an unrestricted one [LB ResolveSource.replaceWithinCurrentParent(old, null) removes it].
        Only the view's EMPTY mappings are looked at, not the object's keys (§10.2): a key is dropped when the
        result's field for the mapping's last segment is the very slot the view maps (view.get)."""
        for key, sub in view.m.items():
            if len(sub.stack) != sub.start: continue                  # not EMPTY (§4.2)
            p = _kpath(key)
            if p[-1] == k: continue
            f = res.get_field(p[-1])
            if f is not None and view.get(f) is sub: res = Patch(res, p[-1], None)
        return res

    def resolve_obj_restricted(s, o, view, k, rest):
        F = o.get_field(k)
        if F is None: return o
        m = s.stack_of(F, view)
        if isinstance(m, Empty): return o                                                 # §4.3: left for find
        if not rest:
            # §3.4: the raw leaf, with the view's stack, the same slot. Slots below it that the view maps
            # carry their mapped stacks too, as in Lightbend's replaced tree [LB ResolveSource.java:206-287;
            # the leaf itself stays unresolved, SimpleConfigObject.java:452-459]: a look-back's raw leaf then
            # resolves later as the look-back view saw it (#158)
            below = [_kpath(kk) for kk in view.m if len(_kpath(kk)) > len(F.path) and _kpath(kk)[:len(F.path)] == F.path]
            if below:
                nb = s.bind(m, view, below, len(F.path))
                if nb is not m: return Patch(o, k, Field(k, nb, F.path, F.synth, F.origin))
            if m is F.stack: return o
            return Patch(o, k, Field(k, m, F.path, F.synth, F.origin))   # §3.4: the view's stack, the same slot
        r = s.value_of(F, view, rest, need_path=rest)
        if r is MISSING: return Patch(o, k, None)
        nf = Field(k, r.stack if isinstance(r, Partial) else [r], F.path, True)
        # §10.2 item 10: this slot already holds the value restricted to `rest`. find (§3.3) descends
        # into it and asks exactly that next, so record it: otherwise each step of a deep path
        # re-walks every level below it (O(n^2) for one reader of an n-level path).
        # Only a single-entry result is recorded. A multi-entry result is walked again: its entries
        # are the slot's stack, and a merged leaf is mapped by its entries (§3.5), so handing the
        # same instances to a second descent changes which views apply (rv161).
        if not isinstance(r, Partial):
            s.remember(s.rawst if s.raw else s.stmemo, (id(nf), id(nf.stack), view.below(nf.path), rest), r)   # the memo value_of reads (J7)
        s.keep.append((nf, nf.stack))
        return Patch(o, k, nf)

    def bind(s, st, view, paths, depth):
        """§3.4: the stack st of a raw restricted leaf, with each slot below it that the view maps (`paths`)
        replaced, inside a Patch chain, by an alias of that slot carrying the mapped stack. An EMPTY mapping is
        left as it is, for find (§4.3). The same stack when nothing is mapped. `depth` is the length of the
        path of st's slot: only the mapped paths' next segments are looked at, never the objects' other keys
        (§10.2)."""
        out = [s.bind_obj(e, view, paths, depth) if isinstance(e, Obj) else e for e in st]
        return st if all(a is b for a, b in zip(out, st)) else out

    def bind_obj(s, o, view, paths, depth):
        r = o
        for k in dict.fromkeys(p[depth] for p in paths if len(p) > depth):
            G = o.get_field(k)
            if G is None: continue
            n = len(G.path)
            if not any(p[:n] == G.path for p in paths): continue
            m = view.get(G)
            if m is None: nst = G.stack
            else:
                nst = m.value()
                if isinstance(nst, Empty): continue
            if any(len(p) > n and p[:n] == G.path for p in paths): nst = s.bind(nst, view, paths, n)
            if nst is not G.stack: r = Patch(r, k, Field(k, nst, G.path, G.synth, G.origin))
        return r

    def child(s, v, key, path):                           # §3.4 descend one key
        if isinstance(v, Obj): return v.get_field(key)
        if isinstance(v, Partial):
            st = None
            for i, layer in enumerate(v.stack):
                if not isinstance(layer, Obj):
                    # §8.2 / J7: a kept unresolved entry below an object may still hold or hide the key,
                    # unless the key's raw stack collected so far already ignores fallbacks [LB 1.4.10
                    # ConfigDelayedMergeObject.attemptPeekWithPartialResolve]. A stack whose top entry is
                    # not an object is not an object: the key is not found (§3.3).
                    if isinstance(layer, Unres) and i > 0:
                        raise HardError('NotResolved: %s is not available, because a kept unresolved value '
                                        'below it may hold or hide it' % '.'.join(path))
                    # J1: a resolved non-object ends the objects. When the key's stack collected so far holds a
                    # non-object entry and does not ignore fallbacks, Lightbend's peek gives up: not found
                    # [LB 1.4.10 ConfigDelayedMergeObject.java:263-275, 296-316]
                    if st is not None and not ignores_stack(st) and not all(isinstance(x, Obj) for x in st):
                        s.peek_nf = True
                        return None
                    break
                f = layer.get_field(key)
                if f is None: continue
                step(len(f.stack))
                st = f.stack if st is None else fallback(st, f.stack)
                if ignores_stack(st): break                   # cut (W1): nothing below can contribute
            if st is None: return None
            return Field(key, st, path, True)
        return None

    def find(s, path, view, S):                           # §3.3; returns (slot or None, the EMPTY reached or False)
        # J1: a path that the peek gave up on in this view stays not found [LB ResolveContext.java:149-227,
        # MemoKey(root, path)]: keyed by (path, view), never a value, and journalled like the memos (§5.3, §5.4).
        # J7's second descent keeps its own entries, so no not-found from outside it answers there (§5.3)
        pk = (tuple(path), view.key, s.raw > 0)
        if pk in s.notfound: return None, False
        s.peek_nf = False
        try: F, e = s.descend(path, view, S)
        finally: gave_up, s.peek_nf = s.peek_nf, False
        if F is None and gave_up: s.remember(s.notfound, pk, True)
        return F, e

    def descend(s, path, view, S):
        F = s.root.fields.get(path[0])
        if F is None: return None, False
        for i in range(len(path)):
            m = s.stack_of(F, view)
            if isinstance(m, Empty):
                if S.path == F.path and id(S) in m.owned: return None, False   # §4.4 own-path: undefined
                # §4.4 / §8.2: under allowUnresolved a lookup that finds nothing here is the undefined case §8.2 keeps
                # (a required Subst stays itself, an optional one is MISSING), not a re-entry [LB ResolveSource.java:90-136]
                if s.allow_unresolved: return None, False
                return None, m                       # §4.4: absent for §7.2 (original path, env), then a re-entry
            if i == len(path) - 1: return F, False
            v = s.value_of(F, view, path[i+1:], need_path=path[i+1:])
            if not s.raw and kept_object_stack(v):
                # J7 (§5.3): a kept stack is judged on the stacks as the restriction leaves them. Descend
                # again from the root with no full result answering a restricted request at any level, so
                # what was resolved first does not matter.
                s.raw += 1
                try: return s.descend(path, view, S)
                finally: s.raw -= 1
            if v is MISSING: return None, False
            F = s.child(v, path[i+1], F.path + (path[i+1],))
            if F is None: return None, False
        return F, False

    def resolve_subst(s, S, view, restrict):             # §5.1, §6
        if id(S) in s.smemo:
            hit = s.smemo[id(S)]
            # §5.3: a full result answers a restricted request, except that presence is judged on the raw
            # value -- in the view that produced the memoized result, not in the caller's view.
            # While find descends again through a kept stack (§8.2, J7), an object, a list or a kept stack
            # never answers (a resolved list ignores fallbacks, a raw one may not); a scalar or a value kept
            # unresolved still does.
            if not (restrict and ((s.raw and isinstance(hit, (Obj, Partial, Lst)))
                                  or (isinstance(hit, Obj) and not has_path(hit, restrict)))):
                return hit
            view = s.smemo_view[id(S)]
        rk = (id(S), view.key, restrict) if s.raw and restrict else None
        if rk is not None and rk in s.rawsub: return s.rawsub[rk]     # J7: computed within this descent
        mk = (S.mark, view.slot_key)                 # §6.1: path mappings never make a marker fresh
        if mk in s.active: raise ReEntry('marker', mk)
        if s.armed:                                   # §10.3: a lookup started while armed
            s.lookups += 1
            if s.lookups > LOOKUP_LIMIT:
                raise HardError(LIMIT_ERROR + ': more than %d lookups (%r)' % (LOOKUP_LIMIT, S))
        s.active.add(mk)
        s.depth += 1
        caught = False
        frame = {'snap': s.snapshot()}
        try:
            try:
                r = s.lookup(S, view, restrict, frame)
                if s.armed and restrict is None and isinstance(r, Val): s.charge(s.weigh(r), S)   # §10.3
            except ReEntry as e:
                snap = frame['snap']                  # §5.4
                while len(s.journal) > snap:
                    memo, k = s.journal.pop()
                    memo.pop(k, None)
                if e.closing is None: e.closing = S
                # §6.3, E23 rule 1: the re-entry goes out through the cycle's frames, from the closing one, and the
                # first optional one that is not a self-reference answered by rule 0 is missing. The cycle ends at
                # the frame that first left the re-entered field: case (a) the re-entered substitution's own frame,
                # case (b) a substitution written in the entry the EMPTY stands under (or the outermost frame).
                # A self re-entry (its own marker, no other frame between: a one-member cycle) is caught by its own
                # optional frame, whether or not rule 0 answered it
                self_reentry = e.kind == 'marker' and e.marker == mk and e.hops == 0
                if not S.optional or (not self_reentry and s.rule0_answered(S, view)):
                    if ((e.kind == 'marker' and e.marker == mk) or (e.kind == 'empty' and id(S) in e.empty.owned)
                            or s.depth == 1):
                        raise HardError('UnresolvedSubstitution: %r was part of a cycle' % (e.closing,))
                    e.hops += 1
                    raise
                r = MISSING; caught = e.kind == 'marker'      # §5.1: only a cycle break is remembered
                # §10.3: an optional break arms the limits, unless the substitution met only itself (x = ${?x})
                if not self_reentry: s.armed = True
        finally:
            s.active.discard(mk)
            s.depth -= 1
            if s.depth == 0: s.armed = False          # §10.3: the outermost frame closes the region
        if rk is not None and (r is not MISSING or caught): s.remember(s.rawsub, rk, r)
        if restrict is None or (isinstance(r, Val) and resolved(r)) or r is MISSING:
            if id(S) in s.smemo and restrict is None: return s.smemo[id(S)]   # first completed result wins
            if id(S) in s.smemo: return r
            if r is not MISSING or caught:
                s.remember(s.smemo, id(S), r); s.smemo_view[id(S)] = view
        return r

    def rule0_answered(s, S, view):
        """E23 rule 1 never drops a self-reference answered by rule 0 (§6.3): S refers to a field (its own path, an
        ancestor's or a path inside it) whose look-back view S is resolved in, the view mapping that field to the
        non-EMPTY substitute below the very entry S is written in. Dropping it would drop the field's history."""
        n = len(S.path)
        for k, sub in view.m.items():
            p = _kpath(k)
            m = min(n, len(p))
            if S.path[:m] == p[:m] and len(sub.stack) > sub.start and id(S) in sub.owned: return True
        return False

    def remember(s, memo, key, value):                # every memo write is journalled (§5.4 discard)
        if key not in memo: s.journal.append((memo, key))
        memo[key] = value

    def snapshot(s):
        return len(s.journal)

    def lookup(s, S, view, restrict, frame):              # §7.2
        F, hit = s.find(S.path, view, S)
        if F is None and S.prefix > 0:
            F, hit2 = s.find(S.path[S.prefix:], view, S)
            hit = hit or hit2
        frame['snap'] = s.snapshot()                       # §5.4: what the lookup itself memoized is kept
        if F is None:
            names = (['.'.join(S.path)] if S.prefix > 0 else []) + ['.'.join(S.path[S.prefix:])]
            for n in names:
                if n in s.env: return Scalar('str', s.env[n], None, True)
            if hit: raise ReEntry('empty', empty=hit)         # §4.4: nothing found anywhere -> re-entry
            if S.optional: return MISSING
            if s.allow_unresolved: return Unres(S, [])       # §8.2: resolves to itself
            raise HardError('UnresolvedSubstitution: %r' % (S,))
        r = s.value_of(F, view, restrict, need_path=restrict or None)
        # §8.2 [LB 1.4.10 ConfigReference.java:113-118]: a kept stack that carries ignored fallbacks (§5.5) is
        # not substituted, the substitution stays itself; one that does not carry them is substituted, and
        # resolve_concat rejects it next to a list
        if s.allow_unresolved and isinstance(r, Partial) and keeps_unresolved(r.stack) and carries_stack(r.stack):
            return Unres(S, [])
        if isinstance(r, Obj):                              # §5.5 [LB 1.4.10 ConfigReference.java:113-122]
            # one rewrite per (value, substitution): a rebuilt merged leaf then has the same entries (§3.5);
            # the rewrite of its own result changes nothing, so that result is returned as it is
            # A Substituted is not wrapped again: it carries no flag and no child that carries one, so a
            # second rewrite would change nothing but identity, and a chain of wrappers made every access
            # O(depth) (cyclic_chain: O(N^3), against the O(N^2) floor of its output; py.hocon#67 departs
            # the same way)
            if not isinstance(r, Substituted):
                key = (id(r), id(S))
                if key not in s.subst_cache: s.subst_cache[key] = (Substituted(r, S, S.path), r)
                r = s.subst_cache[key][0]
        if r is MISSING and not S.optional:
            # §8.2 [LB ConfigReference.java:107-111, `v == null`]: under allowUnresolved a required
            # substitution that resolves to nothing stays itself, as an undefined one does
            if s.allow_unresolved: return Unres(S, [])
            raise HardError('UnresolvedSubstitution: %r (resolved to nothing)' % (S,))
        return r

def to_json(v):
    if isinstance(v, Scalar): return v.v
    if isinstance(v, Lst): return [to_json(i) for i in v.items]
    if isinstance(v, Obj):
        if any(len(f.stack) != 1 for f in v.fields.values()): raise HardError('unresolved in output %r' % (v,))
        return {k: to_json(f.stack[0]) for k, f in v.fields.items()}
    raise HardError('unresolved in output %r' % (v,))

def run_file(fn, env=None, allow_unresolved=False, text=None):
    """The result of resolving the file `fn` (or `text`, parsed as if it were `fn`): JSON, or 'ERR ...'."""
    sys.setrecursionlimit(20000)
    PHASE[0] = 'parse'
    NOTES.clear(); del KEEP[:]
    try: root = parse_file(fn, text)
    except SyntaxError as e: return 'ERR parse ' + str(e), set()
    except HardError as e: return 'ERR ' + str(e), set()          # e.g. WrongType in a parse-time join
    PHASE[0] = 'resolve'
    R = Resolver(root, env or {}, allow_unresolved)
    R.notes |= NOTES
    try: return to_json(R.resolve_document()), R.notes
    except HardError as e: return 'ERR ' + str(e), R.notes
    except ReEntry: return 'ERR internal: re-entry escaped to top level', R.notes
    except RecursionError: return 'ERR internal: recursion', R.notes

if __name__ == '__main__':
    args = sys.argv[1:]
    for fn in args:
        r, notes = run_file(fn)
        print(json.dumps({'file': os.path.basename(fn), 'result': r, 'notes': sorted(notes)}))
