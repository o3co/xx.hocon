#!/usr/bin/env python3
"""Write the expected files of E23 / o3co fixtures from the reference model.

A fixture is handled here only if it has a `<name>.expectation.md` sidecar next to its `.conf`
in a group directory under testdata/hocon/. Every other fixture's expected file comes from
Lightbend (generate/src/main/java/GenerateExpected.java, `make generate`), and this script refuses
to write for any `.conf` that GenerateExpected.java lists, or for the root-level upstream mirror.

A sidecar may also sit next to a deferred-resolution scenario (`<name>.yaml`, E12) marked
`lightbendSkip: true`. Its expectation is in the YAML itself (`expect:`), so nothing is written:
the script only checks that the model gives that outcome (see read_scenario for the subset).

A group listed in LIGHTBEND_CHECKED_GROUPS is checked the other way round: its cases are Lightbend's
(GenerateExpected lists them), and the model must give each case's Lightbend-generated expected file.
Nothing is written for them. This is how a rule the model lacks is caught (§1.3 rule 0 was missing
while no case checked it).

With --check, each deferred-resolution scenario's YAML `expect.json` must also equal its Lightbend-generated
`-expected.json` (check_scenario_json; the model is not involved).

Usage (from the repository root):
  python3 generate/reference-model/generate_model.py           # write
  python3 generate/reference-model/generate_model.py --check   # fail if a file would change
"""
import importlib.util, json, os, posixpath, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
TESTDATA = os.path.join(ROOT, 'testdata', 'hocon')
EXPECTED = os.path.join(ROOT, 'expected', 'hocon')
GENERATE_EXPECTED = os.path.join(ROOT, 'generate', 'src', 'main', 'java', 'GenerateExpected.java')
KINDS = {'e23-order', 'e23-view-reentry', 'e23-memo', 'o3co-J1', 'o3co-J2', 'o3co-J3', 'o3co-J4', 'o3co-J5', 'o3co-J7', 'o3co-J8', 'o3co-J10', 'o3co-limit', 'pending-step-b'}
MARKER = 'Exception class: o3co reference model (generate/reference-model, not Lightbend)'
# Lightbend-aligned groups checked against their Lightbend-generated expected files (nothing written).
# Every .conf in the group must be listed in GenerateExpected.java and have an `-expected.json` or `.error`.
LIGHTBEND_CHECKED_GROUPS = ('numeric-obj-array',)
# The model's error text for each Lightbend exception class a checked group's `.error` may name.
LB_ERROR_PREFIX = {
    'com.typesafe.config.ConfigException$WrongType': 'WrongType:',
    'com.typesafe.config.ConfigException$NotResolved': 'NotResolved:',
    'com.typesafe.config.ConfigException$UnresolvedSubstitution': 'UnresolvedSubstitution:',
}

spec = importlib.util.spec_from_file_location('resolution_model', os.path.join(HERE, 'resolution_model.py'))
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


def fail(msg):
    print('ERROR: ' + msg, file=sys.stderr)
    sys.exit(1)


def strict_json(value, rel, source='the model gives', **kw):
    """JSON text of a model result; a non-finite number (E19 is not modelled, e.g. `${?nope}1e999`) fails
    the run naming the case, before anything is written."""
    try: return json.dumps(value, sort_keys=True, allow_nan=False, **kw)
    except ValueError: fail('%s: %s a non-finite number (%r); E19 is outside the modelled subset' % (rel, source, value))


def read_expectation(path):
    """The fields are the `key: value` lines of the first block (up to the first blank line after them)."""
    fields, started = {}, False
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        m = re.match(r'^([a-z0-9.-]+):\s*(.*)$', line)
        if m:
            started = True
            if m.group(1) in fields: fail('%s: field %r given twice' % (path, m.group(1)))
            fields[m.group(1)] = m.group(2)
        elif started and not line:
            break
    kind = fields.get('kind')
    if kind not in KINDS:
        fail('%s: kind %r is not one of %s' % (path, kind, sorted(KINDS)))
    if kind == 'pending-step-b':
        for k in ('e23-final', 'interim'):
            if k not in fields: fail('%s: kind pending-step-b needs %r' % (path, k))
        try:
            json.loads(fields['e23-final'])
            if fields['interim'] != 'ERR': json.loads(fields['interim'])
        except ValueError as e:
            fail('%s: e23-final / interim must be JSON (or interim: ERR): %s' % (path, e))
    return fields


# What the model's error text must look like for each scenario errorCategory
# (testdata/hocon/deferred-resolution/README.md "Error category mapping"). A cycle is an
# UnresolvedSubstitution "part of a cycle"; ResolveError is any other UnresolvedSubstitution.
def category_matches(category, message):
    if category == 'NotResolved': return message.startswith('NotResolved:')
    if category == 'TypeError': return message.startswith('WrongType:')
    if category == 'CycleError': return message.startswith('UnresolvedSubstitution:') and 'part of a cycle' in message
    if category == 'ResolveError':
        return message.startswith('UnresolvedSubstitution:') and 'part of a cycle' not in message
    return False


def scenario_sections(path):
    """A deferred-resolution scenario YAML split into its top-level sections: {name: [the text after
    `name:`, then each following line]}. Blank lines stay (a block scalar keeps them); top-level comments go."""
    sections, cur = {}, None
    for l in open(path, encoding='utf-8').read().split('\n'):
        if not l.strip():
            if cur is not None: sections[cur].append('')     # blank lines stay (a block scalar keeps them)
            continue
        if l.startswith('#'): continue                       # a top-level comment
        if not l.startswith(' '):
            m = re.match(r'^([A-Za-z]+):\s*(.*)$', l)
            if not m: fail('%s: unexpected line %r' % (path, l))
            cur = m.group(1)
            if cur in sections: fail('%s: section %r given twice' % (path, cur))
            sections[cur] = [m.group(2)]
        elif cur is None: fail('%s: indented line before any section' % path)
        else: sections[cur].append(l)
    return sections


def block_scalar(body, i, ind):
    """The lines after body[i] indented deeper than `ind`, dedented."""
    out, sub = [], None
    for l in body[i + 1:]:
        n = len(l) - len(l.lstrip(' '))
        if l.strip() and n <= ind: break
        if sub is None and l.strip(): sub = n
        out.append(l[sub:] if sub is not None and l.strip() else '')
    while out and not out[-1]: out.pop()                 # trailing blank lines belong to no block
    return out


def expect_fields(path, exp):
    """The `expect:` section's fields: {name: (line index in exp, the text after `name:`)}."""
    fields = {}
    for i, l in enumerate(exp):
        m = re.match(r'^  ([A-Za-z]+):\s*(.*)$', l)
        if m:
            if m.group(1) in fields: fail('%s: expect.%s given twice' % (path, m.group(1)))
            fields[m.group(1)] = (i, m.group(2).strip())
        elif l.strip() and not l.strip().startswith('#') and len(l) - len(l.lstrip(' ')) <= 2:
            # e.g. an indentless list (`  - {...}` under `  getter:`): refused, never skipped
            fail('%s: expect line %r is outside the modelled subset (list items must be indented under their field)' % (path, l.strip()))
    return fields


def read_scenario(path):
    """The one shape of deferred-resolution scenario YAML the model runs; anything else is refused:

        lightbendSkip: true
        sources:
          <id>:
            parseString: |
              <HOCON>
            parseOptions:            (optional; only resolveSubstitutions: false)
              resolveSubstitutions: false
        build:
          - { op: take, source: <id>, as: <name other than result> }
          - { op: resolve, this: <name>, allowUnresolved: <bool>, useSystemEnvironment: false[, as: result] }
        expect:
          outcome: error             with errorCategory and errorAt: 1 (the resolve step; the source must parse)
          outcome: success           with json: |- (a resolved result), and isResolved: true if given
          outcome: success           with isResolved: false (allowUnresolved: true only), and at most a
                                     getter list of { path: "<dotted path>", expectError: NotResolved },
                                     { path: ..., expectError: TypeError } or { path: ..., expectInt: <integer> },
                                     read as the runner's string-getter probe reads them (getter() below)

    Each section is read only from its own top-level block, and the HOCON text is opaque.
    Returns (document text, allowUnresolved, outcome, category, expected JSON or the getter paths).
    The outcome is 'error', 'success' or 'kept' (success with isResolved: false)."""
    sections = scenario_sections(path)
    if [x for x in sections.get('lightbendSkip', []) if x.strip()] != ['true']:
        fail('%s: a scenario with an .expectation.md must be lightbendSkip: true (otherwise its expected file comes from Lightbend)' % path)
    allowed = {'description', 'xref', 'lightbendSkip', 'sources', 'build', 'expect'}
    if set(sections) - allowed: fail('%s: sections %s are outside the modelled subset' % (path, sorted(set(sections) - allowed)))
    src = sections.get('sources', [''])[1:]
    ids = [l.strip()[:-1] for l in src if re.match(r'^  [A-Za-z0-9_]+:$', l)]
    if len(ids) != 1: fail('%s: the model runs exactly one source, not %s' % (path, ids))
    keys = [(i, l.strip()) for i, l in enumerate(src) if re.match(r'^    [A-Za-z]+:', l)]
    if [k.split(':')[0] for _, k in keys] not in (['parseString'], ['parseString', 'parseOptions']):
        fail('%s: the source must be parseString (with parseOptions at most)' % path)
    if keys[0][1] not in ('parseString: |', 'parseString: |-'): fail('%s: parseString must be a | block' % path)
    doc = '\n'.join(block_scalar(src, keys[0][0], 4)).strip('\n') + '\n'
    if len(keys) == 2 and [l.strip() for l in block_scalar(src, keys[1][0], 4) if l.strip()] != ['resolveSubstitutions: false']:
        fail('%s: parseOptions other than resolveSubstitutions: false are outside the modelled subset' % path)
    steps = []
    for l in sections.get('build', [''])[1:]:
        if not l.strip(): continue
        m = re.match(r'^  - \{(.*)\}\s*$', l)
        if not m: fail('%s: build step %r is not a one-line flow mapping' % (path, l.strip()))
        step = {}
        for item in m.group(1).split(','):
            kv = re.fullmatch(r'\s*([A-Za-z]+):\s*([A-Za-z0-9_]+)\s*', item)
            if not kv or kv.group(1) in step: fail('%s: build step field %r is outside the modelled subset' % (path, item.strip()))
            step[kv.group(1)] = kv.group(2)
        steps.append(step)
    if len(steps) != 2 or steps[0].get('op') != 'take' or steps[1].get('op') != 'resolve':
        fail('%s: the model runs only the build `take` then `resolve`' % path)
    take, res = steps
    if set(take) != {'op', 'source', 'as'} or take['source'] != ids[0] or take['as'] == 'result':
        fail('%s: `take` must take the source %r into an artifact other than `result`' % (path, ids[0]))
    if res.get('as', 'result') != 'result':
        fail('%s: `resolve` must produce the artifact `result` (the one expect is asserted against)' % path)
    if res.get('this') != take['as'] or set(res) - {'op', 'this', 'allowUnresolved', 'useSystemEnvironment', 'as'}:
        fail('%s: `resolve` must resolve %r, with allowUnresolved / useSystemEnvironment only' % (path, take['as']))
    if res.get('useSystemEnvironment') != 'false':
        fail('%s: the model runs scenarios only with useSystemEnvironment: false' % path)
    if res.get('allowUnresolved', 'false') not in ('true', 'false'): fail('%s: allowUnresolved must be true or false' % path)
    au = res.get('allowUnresolved') == 'true'
    exp = sections.get('expect', [''])[1:]
    fields = expect_fields(path, exp)
    outcome = fields.get('outcome', (0, None))[1]
    if outcome == 'error':
        if set(fields) - {'outcome', 'errorCategory', 'errorAt'}:
            fail('%s: expect fields %s cannot be checked by the model' % (path, sorted(set(fields) - {'outcome', 'errorCategory', 'errorAt'})))
        if fields.get('errorAt', (0, None))[1] != '1':
            fail('%s: errorAt must be 1 (the resolve step)' % path)
        cat = fields.get('errorCategory', (0, None))[1]
        if cat not in ('NotResolved', 'ResolveError', 'TypeError', 'CycleError'):
            fail('%s: errorCategory %r is outside the modelled subset' % (path, cat))
        return doc, au, 'error', cat
    if outcome == 'success' and fields.get('isResolved', (0, None))[1] == 'false':
        if not au: fail('%s: isResolved: false needs allowUnresolved: true' % path)
        if set(fields) - {'outcome', 'isResolved', 'getter'}:
            fail('%s: expect fields %s cannot be checked by the model' % (path, sorted(set(fields) - {'outcome', 'isResolved', 'getter'})))
        paths = []
        if 'getter' in fields:
            i, head = fields['getter']
            if head: fail('%s: expect.getter must be a block list' % path)
            item_ind = None
            for l in exp[i + 1:]:
                if not l.strip() or l.strip().startswith('#'): continue        # YAML comments do not end the list
                n = len(l) - len(l.lstrip(' '))
                if n <= 2: break
                if item_ind is None: item_ind = n
                if n != item_ind: fail('%s: getter items are not aligned (%d and %d spaces)' % (path, item_ind, n))
                g = re.fullmatch(r'- \{ path: "([A-Za-z0-9_.]+)", (expectError: (?:NotResolved|TypeError)|expectInt: -?[0-9]+) \}', l.strip())
                if not g: fail('%s: getter %r is outside the modelled subset (expectError NotResolved or TypeError, or expectInt)' % (path, l.strip()))
                paths.append((g.group(1), g.group(2)))
            if not paths: fail('%s: expect.getter is empty' % path)
        return doc, au, 'kept', paths
    if outcome == 'success':
        if set(fields) - {'outcome', 'json', 'isResolved'} or fields.get('isResolved', (0, 'true'))[1] != 'true':
            fail('%s: a success scenario must be a resolved json (no getters, isResolved: true if given)' % path)
        i, head = fields.get('json', (0, None))
        if head not in ('|', '|-'): fail('%s: expect.json must be a | block' % path)
        return doc, au, 'success', json.loads('\n'.join(block_scalar(exp, i, 2)))
    fail('%s: outcome %r' % (path, outcome))


def probe(out, segs, model=model):
    """What the runner's getter probe sees at the dotted path (docs/fixture-conventions.md "Getter
    assertions", as DeferredResolutionRunner probes Lightbend: the string getter first): ('value', scalar),
    ('error', 'TypeError' | 'NotResolved') or ('missing',). The final value: an object, a list, or a kept
    stack whose top entry is an object is TypeError, resolved or not; any other value kept unresolved is
    NotResolved; a scalar is its value. On the way there, a path passes through an object; through a kept
    stack whose top entry is an object only where the key's stack in that object ignores fallbacks
    (Lightbend's peek, J7), and is NotResolved otherwise; below a scalar or a list it is TypeError.
    sibling_gate.py uses this same definition for its dump."""
    cont = [out]                                   # the entries the next key is looked up in
    for i, seg in enumerate(segs):
        if len(cont) > 1:                          # a kept stack with an object on top
            f = cont[0].get_field(seg)
            if f is None or not model.ignores_stack(f.stack): return ('error', 'NotResolved')
        else:
            f = cont[0].get_field(seg) if isinstance(cont[0], model.Obj) else None
            if f is None: return ('missing',)
        st = f.stack
        if i == len(segs) - 1:
            if len(st) > 1: return ('error', 'TypeError' if isinstance(st[0], model.Obj) else 'NotResolved')
            x = st[0]
            if isinstance(x, (model.Obj, model.Lst)): return ('error', 'TypeError')
            if isinstance(x, model.Scalar): return ('value', x)
            return ('error', 'NotResolved')
        if isinstance(st[0], model.Obj): cont = list(st) if len(st) > 1 else [st[0]]; continue
        if len(st) > 1 or not isinstance(st[0], (model.Scalar, model.Lst)): return ('error', 'NotResolved')
        return ('error', 'TypeError')              # a path below a scalar or a list: Lightbend's WrongType


def getter(out, segs):
    """probe() written as a scenario getter expectation."""
    r = probe(out, segs)
    if r[0] == 'missing': return 'missing'
    if r[0] == 'error': return 'expectError: %s' % r[1]
    x = r[1]
    return 'expectInt: %s' % x.v if x.kind == 'num' else 'expectString: %s' % x.v


def check_scenario(path, rel):
    doc, au, outcome, want = read_scenario(path)
    # The source must parse: an error then comes from the resolve step (errorAt 1), not from parseString.
    model.PHASE[0] = 'parse'; model.NOTES.clear(); del model.KEEP[:]
    try: root = model.parse_file(path, doc)
    except (SyntaxError, model.HardError) as e:
        fail('%s: the source does not parse in the model (%s); the resolve step would never run' % (rel, e))
    if outcome == 'kept':
        # The resolve must succeed and leave something unresolved (isResolved false), and each
        # getter's root field must contain an unresolved value: a getter on it raises NotResolved
        # (E12 decision 12: a path whose value, or any parent, contains one).
        sys.setrecursionlimit(20000)                  # as run_file does
        model.PHASE[0] = 'resolve'
        R = model.Resolver(root, {}, True)
        R.notes |= model.NOTES
        try: out = R.resolve_obj(root, model.View(), None)
        except model.HardError as e: fail('%s: the scenario expects success (isResolved: false), the model gives ERR %s' % (rel, e))
        except (model.ReEntry, RecursionError) as e: fail('%s: the model cannot evaluate this case (%r)' % (rel, e))
        if R.notes: fail('%s: %s' % (rel, '; '.join(sorted(R.notes))))
        if all(model.field_resolved(f) for f in out.fields.values()):     # stops at the first unresolved field
            fail('%s: the scenario expects isResolved: false, the model resolves everything' % rel)
        for p, expect in want:                                             # only the paths the getters name
            got = getter(out, p.split('.'))
            if got != expect:
                fail('%s: the getter on %r expects %s, the model gives %s' % (rel, p, expect, got))
        print('OK (reference model, checked): %s -> the expectation in the scenario YAML' % rel)
        return
    result, notes = model.run_file(path, {}, au, text=doc)        # in memory: nothing is written
    if notes: fail('%s: %s' % (rel, '; '.join(sorted(notes))))
    if isinstance(result, str) and result.startswith(('ERR parse', 'ERR internal')):
        fail('%s: the model cannot evaluate this case (%s); it is outside the modelled subset' % (rel, result))
    if outcome == 'error':
        ok = isinstance(result, str) and category_matches(want, result[len('ERR '):])
    else:
        ok = not isinstance(result, str) and strict_json(result, rel) == json.dumps(want, sort_keys=True)
    if not ok:
        fail('%s: the scenario expects %s %s, the model gives %s' % (rel, outcome, want, result))
    print('OK (reference model, checked): %s -> the expectation in the scenario YAML' % rel)


def check_lightbend_group(group, lightbend_listed):
    """The model must give every case of a Lightbend-aligned group its Lightbend-generated expected file:
    the same JSON, or an error of the class its `.error` names. Any other layout of the group's files fails:
    a .conf without exactly one expected file, an expected file without its .conf. A case with an
    .expectation.md is the model's own (an o3co decision Lightbend does not share, such as E2-E4): main()
    writes and checks it, and it is skipped here. Returns the number of cases checked."""
    d = os.path.join(TESTDATA, group)
    if not os.path.isdir(d): fail('LIGHTBEND_CHECKED_GROUPS: %s is not a group under testdata/hocon/' % group)
    confs = sorted(f[:-len('.conf')] for f in os.listdir(d) if f.endswith('.conf')
                   and not os.path.exists(os.path.join(d, f[:-len('.conf')] + '.expectation.md')))
    exp_dir = os.path.join(EXPECTED, group)
    for f in sorted(os.listdir(exp_dir)) if os.path.isdir(exp_dir) else []:
        m = re.match(r'^(.*?)(-expected\.json|\.error)$', f)
        if m and not os.path.exists(os.path.join(d, m.group(1) + '.conf')): fail('%s/%s: an expected file without its .conf' % (group, f))
    n = 0
    for name in confs:
        rel = '%s/%s.conf' % (group, name)
        if rel not in lightbend_listed: fail('%s is in a Lightbend-checked group but not listed in GenerateExpected.java' % rel)
        json_path = os.path.join(exp_dir, name + '-expected.json')
        err_path = os.path.join(exp_dir, name + '.error')
        if os.path.exists(json_path) == os.path.exists(err_path):
            fail('%s: needs exactly one Lightbend-generated expected file (-expected.json or .error; run make generate)' % rel)
        result, notes = model.run_file(os.path.join(d, name + '.conf'))
        if notes: fail('%s: %s' % (rel, '; '.join(sorted(notes))))
        if isinstance(result, str) and result.startswith(('ERR parse', 'ERR internal')):
            fail('%s: the model cannot evaluate this case (%s)' % (rel, result))
        if os.path.exists(json_path):
            want = json.dumps(json.load(open(json_path, encoding='utf-8')), sort_keys=True)
            got = result if isinstance(result, str) else strict_json(result, rel)
            if got != want: fail('%s: Lightbend gives %s, the model gives %s' % (rel, want, got))
        else:
            first = open(err_path, encoding='utf-8').readline().strip()
            if not first.startswith('Exception class: '): fail('%s: %s does not start with "Exception class: "' % (rel, err_path))
            cls = first[len('Exception class: '):]
            if cls not in LB_ERROR_PREFIX: fail('%s: Lightbend error class %r has no model category' % (rel, cls))
            if not (isinstance(result, str) and result.startswith('ERR ' + LB_ERROR_PREFIX[cls])):
                fail('%s: Lightbend gives %s, the model gives %s' % (rel, cls, result))
        print('OK (reference model, checked against Lightbend): %s' % rel)
        n += 1
    return n


def check_scenario_json():
    """A deferred-resolution scenario's YAML `expect.json` must equal its Lightbend-generated
    `-expected.json` as a JSON value (key order and layout aside; a number stays apart from a boolean,
    1 from 1.0). The `-expected.json` is the source; the YAML copy is the only one where Lightbend skips
    the scenario (`lightbendSkip: true`, as DeferredResolutionRunner reads it). A YAML `json` with no
    `-expected.json` on a scenario Lightbend runs fails too (run make generate), and so does an `-expected.json`
    left next to a lightbendSkip scenario. A duplicate key or NaN/Infinity in either is refused. A success
    scenario Lightbend runs and resolves (its `-expected.txt` says `isResolved: true`) must have a tree
    expectation, an `-expected.json` or a YAML json (docs/fixture-conventions.md "Every resolved success scenario
    has a tree expectation"). An `expect:` this reader cannot read is refused. No model is involved.
    Returns (scenarios compared, scenarios with a YAML json only because Lightbend skips them)."""
    group = 'deferred-resolution'
    d, exp_dir = os.path.join(TESTDATA, group), os.path.join(EXPECTED, group)
    def no_dup(pairs):
        keys = [k for k, _ in pairs]
        if len(set(keys)) != len(keys): raise ValueError('a key given twice in %s' % keys)
        return dict(pairs)
    def no_const(c): raise ValueError('%s is not JSON' % c)
    def canon(text, what):
        try: return json.dumps(json.loads(text, object_pairs_hook=no_dup, parse_constant=no_const), sort_keys=True)
        except ValueError as e: fail('%s is not JSON: %s' % (what, e))
    compared = skipped = 0
    for f in sorted(os.listdir(d)):
        if not (f.startswith('dr') and f.endswith('.yaml')): continue        # as DeferredResolutionRunner globs
        name, rel = f[:-len('.yaml')], '%s/%s' % (group, f)
        sections = scenario_sections(os.path.join(d, f))
        exp = sections.get('expect', [''])[1:]
        fields = expect_fields(rel, exp)
        # An expect: this reader cannot see into (a flow `expect: {...}`, fields indented deeper than 2) is
        # refused, so no json and no outcome in it is skipped.
        if re.sub(r'(^|\s)#.*$', '', sections.get('expect', [''])[0]).strip() or not fields:     # `expect:  # note` is a block
            fail('%s: expect: is not a block of 2-space fields, the form this check reads' % rel)
        json_path = os.path.join(exp_dir, name + '-expected.json')
        lightbend_skip = [x for x in sections.get('lightbendSkip', []) if x.strip()] == ['true']
        if lightbend_skip and os.path.exists(json_path):
            fail('%s is lightbendSkip: true but %s/%s-expected.json exists (stale; delete it)' % (rel, group, name))
        if 'json' not in fields:
            # A resolved success scenario that Lightbend runs needs its -expected.json: nothing else checks its tree.
            if (not lightbend_skip and fields.get('outcome', (0, None))[1] == 'success'
                    and fields.get('isResolved', (0, None))[1] != 'false' and not os.path.exists(json_path)):
                txt = os.path.join(exp_dir, name + '-expected.txt')
                first = open(txt, encoding='utf-8').readline().strip() if os.path.exists(txt) else None
                if first is None: fail('%s: a success scenario with no %s/%s-expected.txt (run make generate)' % (rel, group, name))
                if first == 'isResolved: true':
                    fail('%s: a resolved success scenario with no -expected.json and no expect.json: nothing checks its tree (run make generate)' % rel)
            continue
        i, head = fields['json']
        if head not in ('|', '|-'): fail('%s: expect.json must be a | or |- block to be read here, not %r' % (rel, head))
        yaml_json = canon('\n'.join(block_scalar(exp, i, 2)), '%s expect.json' % rel)
        if lightbend_skip:
            skipped += 1
            continue
        if not os.path.exists(json_path):
            fail('%s has expect.json but no %s/%s-expected.json, and is not lightbendSkip: true (run make generate)' % (rel, group, name))
        lb_json = canon(open(json_path, encoding='utf-8').read(), json_path)
        if yaml_json != lb_json:
            fail('%s: expect.json differs from %s/%s-expected.json (the Lightbend ground truth)\n  YAML:      %s\n  Lightbend: %s'
                 % (rel, group, name, yaml_json, lb_json))
        print('OK (scenario json, checked against Lightbend): %s' % rel)
        compared += 1
    return compared, skipped


def main():
    check = '--check' in sys.argv[1:]
    lightbend_listed = set(re.findall(r'"([^"]+\.conf)"', open(GENERATE_EXPECTED, encoding='utf-8').read()))
    planned, scenarios = [], 0
    for dirpath, _, files in os.walk(TESTDATA):
        for f in sorted(files):
            if not f.endswith('.expectation.md'): continue
            name = f[:-len('.expectation.md')]
            group = posixpath.normpath(os.path.relpath(dirpath, TESTDATA).replace(os.sep, '/'))
            if group in ('.', ''):
                fail('%s is in the root of testdata/hocon/, the Lightbend upstream mirror; the model never writes there' % f)
            conf = os.path.join(dirpath, name + '.conf')
            rel = '%s/%s.conf' % (group, name)
            scenario = os.path.join(dirpath, name + '.yaml')
            if not os.path.exists(conf) and os.path.exists(scenario):
                kind = read_expectation(os.path.join(dirpath, f))['kind']
                if not (kind.startswith('o3co-J') or kind == 'e23-order'):
                    fail('%s: a scenario sidecar must be an o3co-J* decision or an e23-order case, not %r' % (f, kind))
                check_scenario(scenario, '%s/%s.yaml' % (group, name))
                scenarios += 1
                continue
            if not os.path.exists(conf): fail('%s has no %s.conf or %s.yaml' % (f, name, name))
            if rel in lightbend_listed:
                fail('%s is listed in GenerateExpected.java (its expected file comes from Lightbend); '
                     'remove %s or the GenerateExpected entry' % (rel, f))
            fields = read_expectation(os.path.join(dirpath, f))
            result, notes = model.run_file(conf)
            if notes: fail('%s: %s' % (rel, '; '.join(sorted(notes))))
            is_err = isinstance(result, str)
            if is_err and result.startswith(('ERR parse', 'ERR internal')):
                fail('%s: the model cannot evaluate this case (%s); it is outside the modelled subset' % (rel, result))
            if fields['kind'] == 'pending-step-b':
                got = 'ERR' if is_err else strict_json(result, rel)
                want = fields['interim'] if fields['interim'] == 'ERR' else json.dumps(json.loads(fields['interim']), sort_keys=True)
                if got != want:
                    fail('%s: the model gives %s for the interim, the sidecar records %s' % (rel, got, fields['interim']))
                planned.append((group, name, 'json', strict_json(json.loads(fields['e23-final']), rel, 'the e23-final field of %s.expectation.md has' % name, indent=2, ensure_ascii=False) + '\n'))
            elif is_err:
                planned.append((group, name, 'error', result))
            else:                                   # serialized now: a failure leaves every file untouched
                planned.append((group, name, 'json', strict_json(result, rel, indent=2, ensure_ascii=False) + '\n'))

    changed = []
    owned = set()
    for group, name, kind, value in planned:
        out_dir = os.path.join(EXPECTED, group)
        json_path = os.path.join(out_dir, name + '-expected.json')
        err_path = os.path.join(out_dir, name + '.error')
        if kind == 'json':
            path, other = json_path, err_path
            text = value
        else:
            path, other = err_path, json_path
            text = MARKER + '\nMessage: ' + value[len('ERR '):] + '\n'
        owned.add(os.path.normpath(path))
        old = open(path, encoding='utf-8').read() if os.path.exists(path) else None
        if old != text or os.path.exists(other):
            changed.append(os.path.relpath(path, ROOT))
            if not check:
                os.makedirs(out_dir, exist_ok=True)
                open(path, 'w', encoding='utf-8').write(text)
                if os.path.exists(other): os.remove(other)
        print('OK (reference model): %s/%s -> %s' % (group, name, os.path.basename(path)))

    # A model-written .error whose case no longer has an .expectation.md is stale.
    for dirpath, _, files in os.walk(EXPECTED):
        for f in files:
            p = os.path.normpath(os.path.join(dirpath, f))
            if f.endswith('.error') and p not in owned:
                with open(p, encoding='utf-8', errors='replace') as fh:
                    if fh.readline().rstrip('\n') == MARKER:
                        changed.append(os.path.relpath(p, ROOT) + ' (stale)')
                        if not check: os.remove(p)

    if check and changed:
        fail('out of date: ' + ', '.join(changed) + ' (run make generate-model)')
    # Only with --check: the Lightbend files come from `make generate`, which write mode must not depend on.
    lightbend_checked = sum(check_lightbend_group(g, lightbend_listed) for g in LIGHTBEND_CHECKED_GROUPS) if check else 0
    json_checked, json_yaml_only = check_scenario_json() if check else (0, 0)
    print('Done. %d expectation(s); %d written%s; %d scenario(s) checked; %d Lightbend case(s) checked; '
          '%d scenario json(s) equal to Lightbend (%d lightbendSkip with the YAML json only).'
          % (len(planned), 0 if check else len(changed), ' (check)' if check else '', scenarios, lightbend_checked,
             json_checked, json_yaml_only))


if __name__ == '__main__':
    main()
