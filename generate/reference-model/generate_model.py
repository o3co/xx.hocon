#!/usr/bin/env python3
"""Write the expected files of E23 / o3co fixtures from the reference model.

A fixture is handled here only if it has a `<name>.expectation.md` sidecar next to its `.conf`
in a group directory under testdata/hocon/. Every other fixture's expected file comes from
Lightbend (generate/src/main/java/GenerateExpected.java, `make generate`), and this script refuses
to write for any `.conf` that GenerateExpected.java lists, or for the root-level upstream mirror.

A sidecar may also sit next to a deferred-resolution scenario (`<name>.yaml`, E12) marked
`lightbendSkip: true`. Its expectation is in the YAML itself (`expect:`), so nothing is written:
the script only checks that the model gives that outcome (see read_scenario for the subset).

Usage (from the repository root):
  python3 generate/reference-model/generate_model.py           # write
  python3 generate/reference-model/generate_model.py --check   # fail if a file would change
"""
import importlib.util, json, os, posixpath, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
TESTDATA = os.path.join(ROOT, 'testdata', 'hocon')
EXPECTED = os.path.join(ROOT, 'expected', 'hocon')
GENERATE_EXPECTED = os.path.join(ROOT, 'generate', 'src', 'main', 'java', 'GenerateExpected.java')
KINDS = {'e23-order', 'e23-view-reentry', 'e23-memo', 'o3co-J1', 'o3co-J2', 'o3co-J3', 'o3co-J4', 'o3co-J5', 'o3co-J7', 'o3co-limit', 'pending-step-b'}
MARKER = 'Exception class: o3co reference model (generate/reference-model, not Lightbend)'

spec = importlib.util.spec_from_file_location('resolution_model', os.path.join(HERE, 'resolution_model.py'))
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


def fail(msg):
    print('ERROR: ' + msg, file=sys.stderr)
    sys.exit(1)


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


# The model's error text starts with one of these for each scenario errorCategory
# (testdata/hocon/deferred-resolution/README.md "Error category mapping").
CATEGORY_PREFIX = {'NotResolved': 'NotResolved:', 'ResolveError': 'UnresolvedSubstitution:', 'TypeError': 'WrongType:'}


def read_scenario(path):
    """The subset of a deferred-resolution scenario YAML that the model runs: `lightbendSkip: true`,
    one source given by `parseString: |`, the build `take` then `resolve` (useSystemEnvironment
    false), and `expect:` with `outcome: error` + `errorCategory`, or `outcome: success` + `json: |-`.
    Returns (document text, allowUnresolved, outcome, category or expected JSON)."""
    lines = open(path, encoding='utf-8').read().split('\n')
    def scalar(key):
        found = [l.split(':', 1)[1].strip() for l in lines if re.match(r'^\s*%s:' % key, l)]
        return found
    def block(key):
        idx = [i for i, l in enumerate(lines) if re.match(r'^\s*%s: \|-?\s*$' % key, l)]
        if len(idx) != 1: fail('%s: needs exactly one %s block' % (path, key))
        out, ind = [], None
        for l in lines[idx[0] + 1:]:
            if not l.strip(): out.append(''); continue
            n = len(l) - len(l.lstrip(' '))
            if ind is None: ind = n
            if n < ind: break
            out.append(l[ind:])
        return '\n'.join(out).strip('\n') + '\n'
    if scalar('lightbendSkip') != ['true']:
        fail('%s: a scenario with an .expectation.md must be lightbendSkip: true (otherwise its expected file comes from Lightbend)' % path)
    ops = re.findall(r'\{\s*op:\s*(\w+)([^}]*)\}', '\n'.join(lines))
    if [o for o, _ in ops] != ['take', 'resolve']:
        fail('%s: the model runs only the build `take` then `resolve`, not %s' % (path, [o for o, _ in ops]))
    opts = dict(re.findall(r'(\w+):\s*(\w+)', ops[1][1]))
    if opts.get('useSystemEnvironment') != 'false':
        fail('%s: the model runs scenarios only with useSystemEnvironment: false' % path)
    au = opts.get('allowUnresolved') == 'true'
    outcome = scalar('outcome')
    if outcome == ['error']:
        cat = scalar('errorCategory')
        if len(cat) != 1 or cat[0] not in CATEGORY_PREFIX: fail('%s: errorCategory %r is not one of %s' % (path, cat, sorted(CATEGORY_PREFIX)))
        return block('parseString'), au, 'error', cat[0]
    if outcome == ['success']:
        return block('parseString'), au, 'success', json.loads(block('json'))
    fail('%s: outcome %r' % (path, outcome))


def check_scenario(path, rel):
    doc, au, outcome, want = read_scenario(path)
    with tempfile.TemporaryDirectory() as d:
        conf = os.path.join(d, 'scenario.conf')
        open(conf, 'w', encoding='utf-8').write(doc)
        result, notes = model.run_file(conf, {}, au)
    if notes: fail('%s: %s' % (rel, '; '.join(sorted(notes))))
    if isinstance(result, str) and result.startswith(('ERR parse', 'ERR internal')):
        fail('%s: the model cannot evaluate this case (%s); it is outside the modelled subset' % (rel, result))
    if outcome == 'error':
        ok = isinstance(result, str) and result.startswith('ERR ' + CATEGORY_PREFIX[want])
    else:
        ok = not isinstance(result, str) and json.dumps(result, sort_keys=True) == json.dumps(want, sort_keys=True)
    if not ok:
        fail('%s: the scenario expects %s %s, the model gives %s' % (rel, outcome, want, result))
    print('OK (reference model, checked): %s -> the expectation in the scenario YAML' % rel)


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
                read_expectation(os.path.join(dirpath, f))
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
                got = 'ERR' if is_err else json.dumps(result, sort_keys=True)
                want = fields['interim'] if fields['interim'] == 'ERR' else json.dumps(json.loads(fields['interim']), sort_keys=True)
                if got != want:
                    fail('%s: the model gives %s for the interim, the sidecar records %s' % (rel, got, fields['interim']))
                planned.append((group, name, 'json', json.loads(fields['e23-final'])))
            elif is_err:
                planned.append((group, name, 'error', result))
            else:
                planned.append((group, name, 'json', result))

    changed = []
    owned = set()
    for group, name, kind, value in planned:
        out_dir = os.path.join(EXPECTED, group)
        json_path = os.path.join(out_dir, name + '-expected.json')
        err_path = os.path.join(out_dir, name + '.error')
        if kind == 'json':
            path, other = json_path, err_path
            text = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + '\n'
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
    print('Done. %d expectation(s); %d written%s; %d scenario(s) checked.'
          % (len(planned), 0 if check else len(changed), ' (check)' if check else '', scenarios))


if __name__ == '__main__':
    main()
