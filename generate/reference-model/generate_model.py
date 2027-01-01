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
while no case checked it). The Lightbend deferred-resolution scenarios (no lightbendSkip) are checked the
same way, against their expect blocks, except the ones in LIGHTBEND_UNRUN_SCENARIOS.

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
KINDS = {'e23-order', 'e23-view-reentry', 'e23-memo', 'o3co-J1', 'o3co-J2', 'o3co-J3', 'o3co-J4', 'o3co-J5', 'o3co-J7', 'o3co-J8', 'o3co-J10', 'o3co-limit', 'e23-cycle-break'}
MARKER = 'Exception class: o3co reference model (generate/reference-model, not Lightbend)'
# Lightbend-aligned groups checked against their Lightbend-generated expected files (nothing written).
# Every .conf in the group must be listed in GenerateExpected.java and have an `-expected.json` or `.error`.
LIGHTBEND_CHECKED_GROUPS = (
    'numeric-obj-array', 'byte-single-letter', 'concat-errors', 'empty-file', 'leading-zero-value', 'resolve-memo',
    'self-ref-lookback', 'stack-override', 'subst-optional-element', 'unquoted-parens', 'whitespace-predicate',
    'include-env-fallback', 'include-optional-prior', 'optional-cycle-repeat', 'resolution-model', 'subst-removed-target',
)
# The Lightbend-generated deferred-resolution scenarios (no lightbendSkip) the model does not run, each with why.
# Every other one is checked against its expect block (check_scenario, lightbend=True); a scenario that the
# model cannot run and is not listed here fails, and so does one listed here that it can run.
LIGHTBEND_UNRUN_SCENARIOS = {
    'dr01-basic-fallback': 'two sources, withFallback (§8 is not modelled); one is fromMap',
    'dr02-frommap-only-fallback': 'two sources, withFallback (§8); one is fromMap',
    'dr03-multi-layer-fallback': 'three sources, withFallback (§8); fromMap',
    'dr04-self-ref-optional-with-fallback': 'two sources, withFallback (§8)',
    'dr05-required-self-ref-with-fallback-prior': 'two sources, withFallback (§8)',
    'dr10-non-object-override': 'three sources, withFallback (§8)',
    'dr11a-resolve-with-source-keys-absent': 'two sources, resolveWith (§8)',
    'dr15-include-deferred': 'two sources, withFallback (§8); one is fromMap',
    'dr16-frommap-nested-coercion': 'a fromMap source (the model parses HOCON text only)',
    'dr18-cross-layer-cycle': 'two sources, withFallback (§8)',
    'dr21-transitive-cross-layer': 'three sources, withFallback (§8)',
    'dr23-hidden-across-layers': 'two sources, withFallback (§8)',
    'dr29-empty-config-edges': 'two sources, withFallback (§8); one is fromMap',
    'dr30-object-merge-barrier': 'two sources, withFallback (§8)',
    'dr31-nested-key-order-receiver-first': 'two sources, withFallback (§8)',
    'dr33-resolved-config-keeps-ignores-fallbacks': 'two sources, withFallback (§8)',
    'dr34-resolved-config-keeps-unquoted-whitespace': 'two sources, withFallback (§8)',
    'dr35-resolved-config-keeps-ignores-fallbacks-after-substitution': 'two sources, withFallback (§8)',
    'dr73-resolve-with-reads-source-not-receiver': 'two sources, resolveWith (§8)',
    'dr74-resolve-with-receiver-value-not-found': 'two sources, resolveWith (§8)',
    'dr75-resolve-with-source-key-not-merged': 'two sources, resolveWith (§8)',
    'dr76-resolve-with-self-reference-reads-source': 'two sources, resolveWith (§8)',
    'dr77-resolve-with-reference-inside-list-reads-source': 'two sources, resolveWith (§8)',
    'dr80-partial-resolve-with-values-in-place': 'three sources, resolveWith and withFallback (§8)',
    'dr81-partial-resolve-with-forgets-source': 'three sources, resolveWith and withFallback (§8)',
    'dr82-resolve-with-hidden-value-is-not-looked-back-to': 'two sources, resolveWith (§8)',
}
# The error categories of resolution-model §0, as the .error sidecars name them (`Category: <name>`).
CATEGORIES = ('CycleError', 'ResolveError', 'TypeError', 'NotResolved', 'ResolutionLimit', 'ParseError')
# The `Category source:` line of a sidecar whose category is the model's (ErrorCategory.sidecar): Lightbend's own
# category (or none) and the entry's reason.
MODEL_SOURCE = re.compile(r"^Category source: o3co reference model; Lightbend's category: (\w+) \((.+)\)$")
ERROR_CATEGORY = os.path.join(ROOT, 'generate', 'src', 'main', 'java', 'ErrorCategory.java')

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


def model_category(message):
    """The §0 category of a model error message (the text after `ERR `), or None when it is none of them."""
    for c in ('NotResolved', 'TypeError', 'CycleError', 'ResolveError'):
        if category_matches(c, message): return c
    if message.startswith('ResolutionLimit:'): return 'ResolutionLimit'
    return None


def read_error_sidecar(path):
    """A .error sidecar (docs/fixture-conventions.md "Sidecar format") as (class, category, category source or
    None). Fails unless its lines are `Exception class:`, `Category:` naming a §0 category, optionally
    `Category source:`, then `Message:`."""
    lines = open(path, encoding='utf-8').read().split('\n')
    rel = os.path.relpath(path, ROOT)
    if len(lines) < 3 or not lines[0].startswith('Exception class: '):
        fail('%s: the first line is not "Exception class: "' % rel)
    if not lines[1].startswith('Category: ') or lines[1][len('Category: '):] not in CATEGORIES:
        fail('%s: the second line is not "Category: <one of %s>" (run make generate)' % (rel, ', '.join(CATEGORIES)))
    source = lines[2] if lines[2].startswith('Category source: ') else None
    if source is not None:
        m = MODEL_SOURCE.match(source)
        if not m or m.group(1) not in CATEGORIES + ('none',):
            fail('%s: not a model category source line: %r' % (rel, source))
        if m.group(1) == lines[1][len('Category: '):]:
            fail('%s: the model\'s category is Lightbend\'s own (%s); remove its ErrorCategory.MODEL_CATEGORIES entry'
                 % (rel, m.group(1)))
    if not lines[3 if source else 2].startswith('Message: '):
        fail('%s: no "Message: " line after the category' % rel)
    return lines[0][len('Exception class: '):], lines[1][len('Category: '):], source


def model_category_entries():
    """ErrorCategory.MODEL_CATEGORIES as {fixture path under testdata/: category}."""
    text = open(ERROR_CATEGORY, encoding='utf-8').read()
    names = dict(re.findall(r'static final String (\w+) = "(\w+)";', text))
    return {k: names[c] for k, c in re.findall(r'"((?:hocon|harvested)/[^"]+\.conf)", new ModelCategory\((\w+),', text)}


def check_error_sidecars():
    """Every expected error under expected/ names the §0 category runners assert: each `.error` sidecar (the
    deferred-resolution `-expected.error` has its own format) and each legacy `-expected-error.json`. The
    sidecars whose category is the reference model's are exactly the ErrorCategory.MODEL_CATEGORIES entries,
    with the entry's category, which must be the model's for the case and not Lightbend's own (read_error_sidecar).
    Returns (sidecars checked, model categories checked)."""
    root, n, by_model = os.path.join(ROOT, 'expected'), 0, 0
    entries, seen = model_category_entries(), {}
    for dirpath, _, files in os.walk(root):
        for f in sorted(files):
            path = os.path.join(dirpath, f)
            rel = os.path.relpath(path, ROOT)
            if f.endswith('-expected-error.json'):
                cat = json.load(open(path, encoding='utf-8')).get('category')
                if cat not in CATEGORIES: fail('%s: "category" %r is not one of %s (run make generate)' % (rel, cat, ', '.join(CATEGORIES)))
                n += 1
            elif f.endswith('.error') and not f.endswith('-expected.error'):
                _, cat, source = read_error_sidecar(path)
                n += 1
                if source is None: continue
                fixture = os.path.relpath(path, root).replace(os.sep, '/')[:-len('.error')] + '.conf'
                seen[fixture] = cat
                conf = os.path.join(ROOT, 'testdata', fixture)
                if not os.path.exists(conf): fail('%s: the category is the model\'s, but %s does not exist' % (rel, conf))
                result, notes = model.run_file(conf)
                got = model_category(result[len('ERR '):]) if isinstance(result, str) else None
                if notes or got != cat:
                    fail('%s: the sidecar gives the model\'s category %s, the model gives %s' % (rel, cat, result if got is None else got))
                by_model += 1
    if seen != entries:
        fail('the sidecars with the model\'s category %s are not ErrorCategory.MODEL_CATEGORIES %s (run make generate '
             'and make generate-harvested)' % (sorted(seen.items()), sorted(entries.items())))
    return n, by_model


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


class Unmodelled(Exception):
    """A scenario whose sources or build the model does not run (several sources, `fromMap`, other ops)."""


def read_scenario(path, lightbend=False):
    """The one shape of deferred-resolution scenario YAML the model runs; anything else is refused:

        lightbendSkip: true          (lightbend=True: absent, a Lightbend-checked scenario, see LIGHTBEND_UNRUN_SCENARIOS)
        sources:
          <id>:
            parseString: |
              <HOCON>
            parseOptions:            (optional; resolveSubstitutions: false, and originDescription, which only
              resolveSubstitutions: false              names the source in messages)
        build:
          - { op: take, source: <id>, as: <name other than result> }
          - { op: resolve, this: <name>, allowUnresolved: <bool>, useSystemEnvironment: false[, as: result] }
        expect:
          outcome: error             with errorCategory and errorAt: 1 (the resolve step; the source must parse)
          outcome: success           with json: |- (a resolved result), isResolved: true if given, and getters
          outcome: success           with isResolved: false (allowUnresolved: true only), and at most a
                                     getter list of { path: "<dotted path>", expectError: NotResolved },
                                     { path: ..., expectError: TypeError }, { path: ..., expectInt: <integer> }
                                     or { path: ..., expectString: "<text>" }, read as the runner's
                                     string-getter probe reads them (getter() below)

    With lightbend=True also: errorContains, which is not checked (error messages are out of scope,
    docs/resolution-model.md §0); no errorAt, which lets the error come from parsing or from the resolve;
    a resolved success without json (its tree is then the scenario's Lightbend-generated -expected.json);
    and the typed getters expectDouble, expectArray and `probe: int` / `probe: double`
    (docs/fixture-conventions.md "Typed number getters"). Those, and every other getter on a path they read,
    are not checked: typed getters are out of scope (§0). The JSON and the error category still are. Every
    other getter is compared with getter(), which reads the value the model holds there by its kind: a
    number for expectInt, a string for expectString. DeferredResolutionRunner reads them with Lightbend's
    getInt / getString, which also convert a string or a number; getter() is stricter, so a difference can
    only fail the check, never pass it.

    Each section is read only from its own top-level block, and the HOCON text is opaque. Sources or a
    build the model does not run raise Unmodelled; any other shape outside the subset fails.
    Returns a dict: doc, au (allowUnresolved), outcome ('error', 'success' or 'kept', a success with
    isResolved: false), category (error), json (success; None if absent), getters [(path, 'kind: value')],
    unchecked (the paths read by typed getters) and parse_error_ok (no errorAt)."""
    sections = scenario_sections(path)
    skip = [x for x in sections.get('lightbendSkip', []) if x.strip()]
    if lightbend and skip:
        fail('%s: a Lightbend-checked scenario must not be lightbendSkip' % path)
    if not lightbend and skip != ['true']:
        fail('%s: a scenario with an .expectation.md must be lightbendSkip: true (otherwise its expected file comes from Lightbend)' % path)
    allowed = {'description', 'xref', 'lightbendSkip', 'sources', 'build', 'expect'}
    if set(sections) - allowed: fail('%s: sections %s are outside the modelled subset' % (path, sorted(set(sections) - allowed)))
    src = sections.get('sources', [''])[1:]
    ids = [l.strip()[:-1] for l in src if re.match(r'^  [A-Za-z0-9_]+:$', l)]
    if len(ids) != 1: raise Unmodelled('the model runs exactly one source, not %s' % ids)
    keys = [(i, l.strip()) for i, l in enumerate(src) if re.match(r'^    [A-Za-z]+:', l)]
    if [k.split(':')[0] for _, k in keys] not in (['parseString'], ['parseString', 'parseOptions']):
        raise Unmodelled('the source must be parseString (with parseOptions at most), not %s' % [k.split(':')[0] for _, k in keys])
    if keys[0][1] not in ('parseString: |', 'parseString: |-'): fail('%s: parseString must be a | block' % path)
    doc = '\n'.join(block_scalar(src, keys[0][0], 4)).strip('\n') + '\n'
    opts = [l.strip() for l in block_scalar(src, keys[1][0], 4) if l.strip()] if len(keys) == 2 else []
    # originDescription only names the source in error messages and origins: no value depends on it
    if len(keys) == 2 and [o for o in opts if not re.fullmatch(r'originDescription: "[^"]*"', o)] != ['resolveSubstitutions: false']:
        fail('%s: parseOptions other than resolveSubstitutions: false and originDescription are outside the modelled subset' % path)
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
        raise Unmodelled('the model runs only the build `take` then `resolve`, not %s' % [st.get('op') for st in steps])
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
    r = {'doc': doc, 'au': au, 'outcome': outcome, 'category': None, 'json': None, 'getters': [], 'unchecked': [],
         'parse_error_ok': False}
    if outcome == 'error':
        known = {'outcome', 'errorCategory', 'errorAt'} | ({'errorContains'} if lightbend else set())
        if set(fields) - known:
            fail('%s: expect fields %s cannot be checked by the model' % (path, sorted(set(fields) - known)))
        at = fields.get('errorAt', (0, None))[1]
        if lightbend and at is None: r['parse_error_ok'] = True       # parseString or the resolve may raise it
        elif at != '1': fail('%s: errorAt must be 1 (the resolve step)' % path)
        cat = fields.get('errorCategory', (0, None))[1]
        if cat not in ('NotResolved', 'ResolveError', 'TypeError', 'CycleError'):
            fail('%s: errorCategory %r is outside the modelled subset' % (path, cat))
        r['category'] = cat
        return r
    def getters(kinds):
        out = []
        if 'getter' not in fields: return out
        i, head = fields['getter']
        if head: fail('%s: expect.getter must be a block list' % path)
        item_ind = None
        for l in exp[i + 1:]:
            if not l.strip() or l.strip().startswith('#'): continue        # YAML comments do not end the list
            n = len(l) - len(l.lstrip(' '))
            if n <= 2: break
            if item_ind is None: item_ind = n
            if n != item_ind: fail('%s: getter items are not aligned (%d and %d spaces)' % (path, item_ind, n))
            g = re.fullmatch(r'- \{ path: "([A-Za-z0-9_.]+)",\s+(probe: (?:int|double),\s+)?(expectError: (?:NotResolved|TypeError)'
                             r'|expectInt:\s+-?[0-9]+|expectString:\s+"[^"\\]*"|expectDouble:\s+-?[0-9.]+|expectArray:\s+\[[^\]]*\]) \}', l.strip())
            k = g and ('probe' if g.group(2) else g.group(3).split(':')[0])
            if not g or k not in kinds:
                fail('%s: getter %r is outside the modelled subset (%s)' % (path, l.strip(), ', '.join(kinds)))
            v = g.group(3).split(':', 1)[1].strip()
            out.append((g.group(1), 'probe' if k == 'probe' else '%s: %s' % (k, json.loads(v) if k == 'expectString' else v)))
        if not out: fail('%s: expect.getter is empty' % path)
        return out
    plain = ('expectError', 'expectInt', 'expectString')
    if outcome == 'success' and fields.get('isResolved', (0, None))[1] == 'false':
        if not au: fail('%s: isResolved: false needs allowUnresolved: true' % path)
        if set(fields) - {'outcome', 'isResolved', 'getter'}:
            fail('%s: expect fields %s cannot be checked by the model' % (path, sorted(set(fields) - {'outcome', 'isResolved', 'getter'})))
        r['outcome'], r['getters'] = 'kept', getters(plain)
        return r
    if outcome == 'success':
        if set(fields) - {'outcome', 'json', 'isResolved', 'getter'} or fields.get('isResolved', (0, 'true'))[1] != 'true':
            fail('%s: a success scenario must be a resolved json with getters (isResolved: true if given)' % path)
        if 'json' in fields:
            i, head = fields['json']
            if head not in ('|', '|-'): fail('%s: expect.json must be a | block' % path)
            r['json'] = json.loads('\n'.join(block_scalar(exp, i, 2)))
        elif not lightbend: fail('%s: expect.json is missing' % path)
        gs = getters(plain + (('expectDouble', 'expectArray', 'probe') if lightbend else ()))
        typed = {p for p, g in gs if g.split(':')[0] in ('expectDouble', 'expectArray', 'probe')}
        r['getters'] = [(p, g) for p, g in gs if p not in typed]
        r['unchecked'] = sorted(typed)
        if r['json'] is None and not r['getters'] and not lightbend: fail('%s: nothing to check' % path)
        return r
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


def check_scenario(path, rel, lightbend=False):
    """The model must give the scenario's expectation (read_scenario). Returns False for a Lightbend
    scenario whose sources or build the model does not run (Unmodelled), True when it was checked."""
    try: sc = read_scenario(path, lightbend)
    except Unmodelled as e:
        if lightbend: return False
        fail('%s: %s' % (rel, e))
    doc, au, outcome = sc['doc'], sc['au'], sc['outcome']
    # The source must parse: an error then comes from the resolve step (errorAt 1), not from parseString.
    # Without errorAt (Lightbend scenarios only), a type error while parsing is that error too.
    model.PHASE[0] = 'parse'; model.NOTES.clear(); del model.KEEP[:]
    try: root = model.parse_file(path, doc)
    except model.HardError as e:
        if sc['parse_error_ok'] and category_matches(sc['category'], str(e)):
            if model.NOTES: fail('%s: %s' % (rel, '; '.join(sorted(model.NOTES))))
            print('OK (reference model, checked%s): %s -> the expectation in the scenario YAML (raised while parsing)'
                  % (' against Lightbend' if lightbend else '', rel))
            return True
        fail('%s: the source does not parse in the model (%s); the resolve step would never run' % (rel, e))
    except SyntaxError as e:
        fail('%s: the source does not parse in the model (%s); the resolve step would never run' % (rel, e))
    sys.setrecursionlimit(20000)                      # as run_file does
    model.PHASE[0] = 'resolve'
    R = model.Resolver(root, {}, au)
    R.notes |= model.NOTES
    try: out, err = R.resolve_obj(root, model.View(), None), None
    except model.HardError as e: out, err = None, str(e)
    except (model.ReEntry, RecursionError) as e: fail('%s: the model cannot evaluate this case (%r)' % (rel, e))
    if R.notes: fail('%s: %s' % (rel, '; '.join(sorted(R.notes))))
    if outcome == 'error':
        if err is None or not category_matches(sc['category'], err):
            fail('%s: the scenario expects error %s, the model gives %s' % (rel, sc['category'], 'ERR ' + err if err else 'a value'))
    elif err is not None:
        fail('%s: the scenario expects success, the model gives ERR %s' % (rel, err))
    elif outcome == 'kept':
        # The resolve must succeed and leave something unresolved (isResolved false); each getter is read
        # as the runner's string-getter probe reads it (E12 decision 12 for an unresolved value).
        if all(model.field_resolved(f) for f in out.fields.values()):     # stops at the first unresolved field
            fail('%s: the scenario expects isResolved: false, the model resolves everything' % rel)
    else:
        try: value = model.to_json(out)
        except model.HardError as e: fail('%s: the scenario expects a resolved success, the model gives ERR %s' % (rel, e))
        want = sc['json']
        lb_json = os.path.join(EXPECTED, 'deferred-resolution', os.path.basename(path)[:-len('.yaml')] + '-expected.json')
        if want is None and lightbend and os.path.exists(lb_json):     # the tree Lightbend wrote (check_scenario_json)
            want = json.load(open(lb_json, encoding='utf-8'))
        if want is not None and strict_json(value, rel) != json.dumps(want, sort_keys=True):
            fail('%s: the scenario expects %s, the model gives %s' % (rel, json.dumps(want, sort_keys=True), strict_json(value, rel)))
    for p, expect in sc['getters']:                                        # only the paths the getters name
        got = getter(out, p.split('.'))
        if got != expect:
            fail('%s: the getter on %r expects %s, the model gives %s' % (rel, p, expect, got))
    note = ' (the typed getters on %s are not checked, §0)' % ', '.join(repr(p) for p in sc['unchecked']) if sc['unchecked'] else ''
    print('OK (reference model, checked%s): %s -> the expectation in the scenario YAML%s'
          % (' against Lightbend' if lightbend else '', rel, note))
    return True


def check_lightbend_group(group, lightbend_listed):
    """The model must give every case of a Lightbend-aligned group its Lightbend-generated expected file:
    the same JSON, or an error of the class its `.error` names. Any other layout of the group's files fails:
    a .conf without exactly one expected file, an expected file without its .conf. A case with an
    .expectation.md is the model's own (an o3co decision Lightbend does not share, such as E2-E4): main()
    writes and checks it, and it is skipped here. A file that is only an include target is not a case either:
    it is skipped when GenerateExpected does not list it, it has no expected file, and a case of the group
    includes it (directly or through another target); any other unlisted .conf fails. Returns the number of
    cases checked."""
    d = os.path.join(TESTDATA, group)
    if not os.path.isdir(d): fail('LIGHTBEND_CHECKED_GROUPS: %s is not a group under testdata/hocon/' % group)
    every = sorted(f[:-len('.conf')] for f in os.listdir(d) if f.endswith('.conf'))
    cases = [c for c in every if '%s/%s.conf' % (group, c) in lightbend_listed or os.path.exists(os.path.join(d, c + '.expectation.md'))]
    targets, todo = set(), list(cases)
    while todo:                                       # the include targets reached from the cases
        text = open(os.path.join(d, todo.pop() + '.conf'), encoding='utf-8').read()
        # a commented-out include includes nothing; a # or // inside quotes can only drop an include, and its
        # target then fails as an unlisted .conf, never hides
        text = re.sub(r'(#|//).*', '', text)
        for t in re.findall(r'\binclude\s+"([^"/]+)\.conf"', text):
            if t in every and t not in cases and t not in targets: targets.add(t); todo.append(t)
    exp_dir = os.path.join(EXPECTED, group)
    for t in sorted(targets):
        if any(os.path.exists(os.path.join(exp_dir, t + x)) for x in ('-expected.json', '.error')):
            fail('%s/%s.conf: an include target with an expected file (list it in GenerateExpected.java, or remove the file)' % (group, t))
    confs = [c for c in every if c not in targets and not os.path.exists(os.path.join(d, c + '.expectation.md'))]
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
            cls, cat, _ = read_error_sidecar(err_path)
            got = model_category(result[len('ERR '):]) if isinstance(result, str) else None
            if got != cat:
                fail('%s: Lightbend gives %s (%s), the model gives %s' % (rel, cat, cls, result if got is None else got))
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
    has a tree expectation"), and a YAML json next to `isResolved: false` is refused ("No YAML json with isResolved:
    false"). An `expect:` this reader cannot read is refused. No model is involved.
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
        # isResolved, a trailing comment stripped; anything but true or false is refused, so no spelling slips past
        resolved_field = re.sub(r'\s+#.*$', '', fields['isResolved'][1]).strip() if 'isResolved' in fields else None
        if resolved_field not in (None, 'true', 'false'):
            fail('%s: isResolved must be true or false, not %r' % (rel, fields['isResolved'][1]))
        json_path = os.path.join(exp_dir, name + '-expected.json')
        lightbend_skip = [x for x in sections.get('lightbendSkip', []) if x.strip()] == ['true']
        if lightbend_skip and os.path.exists(json_path):
            fail('%s is lightbendSkip: true but %s/%s-expected.json exists (stale; delete it)' % (rel, group, name))
        if 'json' not in fields:
            # A resolved success scenario that Lightbend runs needs its -expected.json: nothing else checks its tree.
            if (not lightbend_skip and fields.get('outcome', (0, None))[1] == 'success'
                    and resolved_field != 'false' and not os.path.exists(json_path)):
                txt = os.path.join(exp_dir, name + '-expected.txt')
                first = open(txt, encoding='utf-8').readline().strip() if os.path.exists(txt) else None
                if first is None: fail('%s: a success scenario with no %s/%s-expected.txt (run make generate)' % (rel, group, name))
                if first == 'isResolved: true':
                    fail('%s: a resolved success scenario with no -expected.json and no expect.json: nothing checks its tree (run make generate)' % rel)
            continue
        if resolved_field == 'false':
            fail('%s: expect.json together with isResolved: false (an unresolved result has no tree to compare; a fixture fault, '
                 'docs/fixture-conventions.md "No YAML json with isResolved: false")' % rel)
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


def check_lightbend_scenarios():
    """Every deferred-resolution scenario without lightbendSkip (its expect block holds Lightbend's result) that
    the model runs must give that result; the ones it does not run are LIGHTBEND_UNRUN_SCENARIOS, exactly.
    Returns the number checked."""
    d = os.path.join(TESTDATA, 'deferred-resolution')
    names = sorted(f[:-len('.yaml')] for f in os.listdir(d) if f.endswith('.yaml'))
    lb = [n for n in names if not re.search(r'^lightbendSkip:\s*true\s*$', open(os.path.join(d, n + '.yaml'), encoding='utf-8').read(), re.M)]
    for n in sorted(set(LIGHTBEND_UNRUN_SCENARIOS) - set(lb)):
        fail('LIGHTBEND_UNRUN_SCENARIOS: %s is not a Lightbend deferred-resolution scenario' % n)
    n_checked = 0
    for n in lb:
        rel = 'deferred-resolution/%s.yaml' % n
        ran = check_scenario(os.path.join(d, n + '.yaml'), rel, lightbend=True)
        if ran and n in LIGHTBEND_UNRUN_SCENARIOS: fail('%s: the model runs it; remove it from LIGHTBEND_UNRUN_SCENARIOS' % rel)
        if not ran and n not in LIGHTBEND_UNRUN_SCENARIOS:
            fail('%s: the model does not run its sources or build; add it to LIGHTBEND_UNRUN_SCENARIOS with the reason' % rel)
        n_checked += ran
    return n_checked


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
            if is_err:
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
            message = value[len('ERR '):]
            cat = model_category(message)
            if cat is None: fail('%s/%s: the model\'s error %r has no category (resolution-model §0)' % (group, name, message))
            text = MARKER + '\nCategory: ' + cat + '\nMessage: ' + message + '\n'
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
    lightbend_scenarios = check_lightbend_scenarios() if check else 0
    sidecars, sidecars_by_model = check_error_sidecars() if check else (0, 0)
    print('Done. %d expectation(s); %d written%s; %d scenario(s) checked; %d Lightbend case(s) checked; '
          '%d scenario json(s) equal to Lightbend (%d lightbendSkip with the YAML json only); %d Lightbend scenario(s) checked; '
          '%d expected error(s) with a category (%d of them the model\'s, checked).'
          % (len(planned), 0 if check else len(changed), ' (check)' if check else '', scenarios, lightbend_checked,
             json_checked, json_yaml_only, lightbend_scenarios, sidecars, sidecars_by_model))


if __name__ == '__main__':
    main()
