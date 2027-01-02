# xx.hocon Fixture Conventions

This document describes the conventions for test fixtures in xx.hocon. It is
NORMATIVE for downstream cluster implementations (3b, 3c, 3e, 3f and future
clusters that add error-expected fixtures).

---

## Fixture groups

Fixtures live under `testdata/hocon/<group>/` and their expected outputs under
`expected/hocon/<group>/`.

### SUCCESS_CONFS

Fixtures that must parse and resolve without error. The generator runs each
through Lightbend (`ConfigFactory.parseFile().resolve()`) and writes
`expected/hocon/<group>/<name>-expected.json`.

Conformance test assertion: parse/resolve succeeds AND the resulting JSON
matches `<name>-expected.json`.

### Generation failures fail the build

`make generate` (`./gradlew run`) exits non-zero if any listed fixture cannot be generated as listed:

- a `SUCCESS_CONFS` or `.properties` fixture that throws;
- an expected-error fixture (`ERROR_CONFS`, `SIDECAR_ERROR_CONFS`, `ENV_VAR_LIST_ERROR_CONFS`) that does not throw (UNEXPECTED SUCCESS);
- a listed fixture that does not exist;
- an `ENV_VAR_LIST_ERROR_CONFS` fixture without its `.env` sidecar.

Each failure is printed as `FAILED: <fixture>: <reason>` when it happens, and listed again at the end. The other
fixtures (and the deferred-resolution scenarios) are still generated first, and the failed fixture's expected file
is not written, so the committed file stays as it was and `git status` shows nothing for it: the exit status is
the signal. An expected-error fixture that errors as intended is OK. Two things still stop the run at once,
before anything is written: a listed case that has an `.expectation.md` (its expected file belongs to the
reference model), and an I/O error while writing an expected file.

### ERROR_CONFS (legacy — JSON sidecar)

Fixtures that are expected to error. The generator captures the exception and
writes a JSON sidecar:

```
expected/hocon/<group>/<name>-expected-error.json
```

Format:

```json
{
  "error": true,
  "type": "<SimpleClassName>",
  "category": "<error category>",
  "message": "<exception message>"
}
```

`category` is the error category of the `.error` sidecar's `Category` line below, from the same mapping, and
runners assert it the same way.

Used by legacy fixture groups (`cycle.conf`, `test13-reference-bad-substitutions.conf`,
`subst-tokenize/st-err*.conf`). New groups should use the `.error` sidecar
convention below.

### ENV_VAR_LIST_SIDECAR — `.env` sidecar for `${X[]}` fixtures (S13c, cluster 3a)

Fixtures under `testdata/hocon/env-var-list/` exercise the spec S13c env-var list
expansion syntax (`${X[]}` and `${?X[]}`). Lightbend typesafe-config 1.4.3 does
NOT implement `[]`, so the generator pre-expands these patterns using a
per-fixture `.env` sidecar before invoking Lightbend.

#### `.env` sidecar format

Each success fixture (and ev03 error fixture) has a paired
`testdata/hocon/env-var-list/<name>.env` file:

```text
# Comments and blank lines are skipped.
S13C_EV01_MY_LIST_0=a
S13C_EV01_MY_LIST_1=b
# Lines without `=` are treated as keys with empty-string values.
```

- Keys follow the spec convention `<NAME>_0`, `<NAME>_1`, ...; lookup stops at
  the first absent index.
- Empty string IS a valid value (see ev10 fixture) — `containsKey` (not
  truthy) determines presence.
- Fixture key prefix is namespaced (e.g. `S13C_EV01_…`) so concurrent
  generator runs and host env do not collide.

#### Hermeticity

`EnvVarListExpander.generateJson` calls `setUseSystemEnvironment(false)` on
`ConfigResolveOptions`, so generator output is invariant under the host's
environment. The required-empty and optional-empty placeholders use a
distinctive sentinel path (`__hocon_gen_NEVER_DEFINED_DO_NOT_SET__`) for
defense in depth. Do not export that name as a shell var or system property in
CI.

#### Multi-file include semantics

`generateJson` pre-expands every `.conf` in the fixture's directory into a
temp dir, then loads the target from the temp dir. This makes
`include "sibling.conf"` work (see ev11-include-context + ev11-inner). For
fixtures that need a sibling include, keep all files in the same directory —
cross-directory includes are NOT pre-expanded.

`ev11-inner.conf` is include-only: it is not in `SUCCESS_CONFS` and has no
expected JSON of its own.

#### Hybrid mode: `ev12c` routes through native Lightbend (no sidecar)

Most env-var-list fixtures use the `.env` sidecar + `EnvVarListExpander`
pipeline above. **`ev12c-include-config-defined-wins.conf` is an exception**:
it has NO `.env` sidecar and is processed via the native Lightbend path
(the `else` branch of the SUCCESS_CONFS loop in `GenerateExpected.java`,
equivalent to plain `ConfigFactory.parseFile(...).resolve()`).

**Why the exception**: ev12c exercises the cross-source case — `${X[]}` in an
included file when `X` is defined as a config key in the *including* file at
root. `EnvVarListExpander.generateJson` pre-expands every `.conf` in
`confDir` against its own source via line-level `isDefinedInConfig`. When
processing `ev12c-inner.conf` (which contains `mylist = ${S13C_EV12C_X[]}`),
the expander would not see that `S13C_EV12C_X` is defined in the *outer*
file, so the regex would replace `${X[]}` with the
`${NEVER_DEFINED_PLACEHOLDER}` sentinel and required-resolution would fail.

The native Lightbend path has full resolver semantics including
[S14c.2 original-path fallback](spec-checklist.md), which is exactly what
the spec posture under [E6 cross-source](extra-spec-conventions.md#e6)
relies on. See [xx.hocon#22](https://github.com/o3co/xx.hocon/issues/22).

**Hermeticity note**: the native path uses `ConfigResolveOptions.defaults()`,
which leaves `useSystemEnvironment=true`. For ev12c specifically this is
harmless — even if a host exports `S13C_EV12C_X_0`, Lightbend's resolver
hits the original-path config (`S13C_EV12C_X = ["root-val"]`) first and
never consults env. The test's expected JSON pins this behavior, so any
host-env-induced deviation would surface as a fixture failure.

**When to use this hybrid mode**: when the behavior under test cannot be
modeled by per-file textual pre-expansion (cross-source semantics, multi-pass
resolution interactions, etc.). For ordinary `${X[]}` same-source cases, stay
with the `.env` sidecar pipeline.

### HERMETIC_NO_ENV_GROUPS — `setUseSystemEnvironment(false)` for env-unset fixtures

A small array of group-prefix strings in `GenerateExpected.java`
(`HERMETIC_NO_ENV_GROUPS`) selects fixtures that route through the native
Lightbend `SUCCESS_CONFS` path (and, for error fixtures, the
`SIDECAR_ERROR_CONFS` path) **with `useSystemEnvironment` forced to
false**. Currently: `include-env-fallback/`, `subst-removed-target/`,
`include-optional-prior/`, `optional-cycle-repeat/`. Used when the case under test
is the env-UNSET branch of a `${?ENV}` fallback — if a host happened to
define the same env name, the generator would silently bake the host value
into the expected JSON, defeating the regression. Forcing
`useSystemEnvironment=false` at resolve time forces the optional
substitution to its undefined branch, making the expected JSON
bit-exact-stable across machines.

Distinct from `.env` sidecar / `EnvVarListExpander`:

- `.env` sidecar is used when the fixture's `${X[]}` content needs
  *pre-expansion* against a known env (S13c list expansion).
- `HERMETIC_NO_ENV_GROUPS` is for plain `${?ENV}` fallback where the
  expected behaviour is "env undefined, prior assignment wins". No
  pre-expansion; just disable env lookup at resolve time.

The fixture is registered in `SUCCESS_CONFS` normally. The native loop
checks `confName.startsWith(prefix)` against each entry in
`HERMETIC_NO_ENV_GROUPS` and applies the no-env `ConfigResolveOptions`
when a match is found.

#### Adding a new hermetic-no-env group

1. Create fixtures under `testdata/hocon/<group>/`. Use namespaced env-var
   names (e.g., `GH128_IEV01_VAR_UNSET`) for defense-in-depth.
2. Add the fixture paths to `SUCCESS_CONFS` (error fixtures: `SIDECAR_ERROR_CONFS`)
   in `GenerateExpected.java` *and* add `"<group>/"` (with trailing slash) to
   `HERMETIC_NO_ENV_GROUPS`. Both loops resolve through `resolveOptionsFor`, so
   the no-env options apply to success and error fixtures alike.
3. Run `./gradlew run` from `generate/`.
4. Inspect the generated `expected/hocon/<group>/*-expected.json` (and any
   `.error` sidecars) — the optional fallback should resolve as undefined.
5. If the fixture also models an env-SET companion case, that companion
   should be tested at the per-impl layer with an env-injection API
   (`parse(input, { env })` etc.), NOT at the shared-fixture layer where
   hermeticity is the priority.

### ENV_VAR_LIST_ERROR_CONFS — `.error` sidecar with pre-expansion (S13c errors)

Distinct from `SIDECAR_ERROR_CONFS` only in the pre-processing step: source
text is run through `EnvVarListExpander.expandListSubstitutions` (with
`setUseSystemEnvironment(false)`) before Lightbend evaluation. Output format
matches `SIDECAR_ERROR_CONFS` (`<name>.error` plain text). Same UNEXPECTED
SUCCESS safety-net throw.

Currently: `ev03-required-no-elements.conf`,
`ev12a-list-suffix-suppresses-scalar-fallback-required.conf`. Add new
entries to the `ENV_VAR_LIST_ERROR_CONFS` array in `GenerateExpected.java`.

### SIDECAR_ERROR_CONFS — `.error` sidecar (NORMATIVE for clusters 3b, 3c, 3e, 3f)

Fixtures that must cause a parse/resolve error. The generator writes a
plain-text sidecar:

```text
expected/hocon/<group>/<name>.error
```

#### Sidecar format

```text
Exception class: <fully-qualified Java exception class name>
Category: <error category>
Category source: <only where the category is the reference model's, see below>
Message: <exception message verbatim>
```

Example (`ce01-array-plus-object.error`):

```text
Exception class: com.typesafe.config.ConfigException$WrongType
Category: TypeError
Message: ../testdata/hocon/concat-errors/ce01-array-plus-object.conf: 1: Cannot concatenate object or list with a non-object-or-list, SimpleConfigList([1]) and SimpleConfigObject({"b":2}) are not compatible
```

> **Note**: the `../testdata/...` prefix in `Message` is an artifact of the generator's working directory (`generate/` is the gradle cwd; `testdataDir = Path.of("../testdata/hocon")` is relative to that). Conformance tests MUST NOT depend on this prefix — per §Semantics below, message content is not asserted at all.

**`Category`** is one of the error categories of [resolution-model.md §0](resolution-model.md#0-how-to-read-this-document),
spelled as the deferred-resolution scenarios spell `errorCategory`: `CycleError`, `ResolveError`, `TypeError`
(Lightbend's WrongType), `NotResolved`, `ResolutionLimit` (§10.3, §10.4) or `ParseError`. Every `.error` sidecar has
one, in the corpus and in the harvested corpus. The generators take it from Lightbend's exception through
`generate/src/main/java/ErrorCategory.java`, the one Lightbend-to-category mapping in xx.hocon:

| Category | Lightbend 1.4.10 exception |
| --- | --- |
| `ParseError` | `ConfigException.Parse`, `BadPath`, `IO`: failures while loading, a missing required include and an include cycle among them |
| `CycleError` | `ConfigException.UnresolvedSubstitution` whose message (after the origin) says `was part of a cycle` |
| `ResolveError` | any other `ConfigException.UnresolvedSubstitution` |
| `NotResolved` | `ConfigException.NotResolved` |
| `TypeError` | `ConfigException.WrongType` |

Any other exception has no category, and nothing falls back to one. A model-written `.error`
([Resolution-model fixtures](#resolution-model-fixtures)) takes the category of the model's error.

**`Category source`** is present only where the category is the reference model's instead of Lightbend's.
The model is the contract (resolution-model §0), and there are two such cases: Lightbend's exception has no
category (it crashes with `BugOrBroken`), or Lightbend gives the other of a pair it does not reliably tell
apart (a cycle, an unresolved substitution, NotResolved: lbStatus `agrees-except-category`). The line says
which category Lightbend gives and why:

```text
Category source: o3co reference model; Lightbend's category: ResolveError (agrees-except-category: …)
```

These cases are listed, each with its reason, in `ErrorCategory.MODEL_CATEGORIES`. `make generate` and
`make generate-harvested` refuse an entry whose category is Lightbend's own and a fixture with no category, and
`make generate-model-check` fails unless the model gives each listed category and the sidecars with a
`Category source` line are exactly the list. Today there are three: `resolution-model/rv095-rv-xd1`
(CycleError, Lightbend ResolveError) and the harvested `pushcorn-hocon-parser/object-6.error/test` and
`object-7/test` (TypeError, Lightbend crashes).

#### Semantics for conformance test runners

- **Existence** of `<name>.error` is the signal: the fixture is expected to
  fail.
- Conformance tests MUST assert that parse/resolve raises an error of the sidecar's **`Category`**. Each
  implementation maps its own errors to the categories in one place, shared by all of its runners, and
  compares the category exactly. An error that maps to no category matches none. A sidecar without a
  `Category` line, or with an unknown one, is a fault of the fixture, not a gap of the implementation.
- A real difference is a typed known gap of that implementation (the category wanted and the one given),
  never a category collapsed into another or an accepted list of fixtures.
- The message is not asserted. The `Exception class` and `Message` lines are for traceability.
- All four implementations' runners assert the category since v1.15.0 (xx.hocon#153).

#### Generator behaviour

1. For each entry in `SIDECAR_ERROR_CONFS`, the generator attempts
   `ConfigFactory.parseFile(path).resolve()`.
2. If Lightbend throws `ConfigException` (or subtype), the generator writes the
   sidecar. The generator prints `OK (.error sidecar): <name> -> <name>.error`.
3. If Lightbend does NOT throw, the generator FAILS the build: it reports
   `FAILED: <name>: UNEXPECTED SUCCESS: expected error fixture did NOT throw — verify the fixture input …`,
   generates the remaining fixtures, and exits non-zero (see "Generation failures fail the build"). This is the safety net for "fixture was meant to error but Lightbend started accepting it" (regression or typo); without this, a misconfigured fixture is invisible. The only way to add a Lightbend-silent-accept fixture is to exclude it from `SIDECAR_ERROR_CONFS` and document it under §Lightbend quirks (e.g., ce05).

#### Adding a new error-expected fixture group

1. Create fixtures under `testdata/hocon/<new-group>/`.
2. Add fixture paths to `SIDECAR_ERROR_CONFS` in
   `generate/src/main/java/GenerateExpected.java`.
3. Run `./gradlew run` from `generate/`.
4. Verify the run exits 0 (any UNEXPECTED SUCCESS fails it — passing run =
   all expected-errors actually errored).
5. Commit `testdata/hocon/<new-group>/` and `expected/hocon/<new-group>/`
   together.

---

## Lightbend quirks

Some fixtures document spec-required errors that Lightbend 1.4.3 does not
enforce. These cannot have `.error` sidecars because the generator oracle
(Lightbend) does not throw. They are documented here for implementers. Entries
that a later oracle resolved (ce05, since 1.4.10) are kept, marked as resolved.

### ce05-object-plus-scalar (`a = { b: 1 } x`) — resolved in Lightbend 1.4.10

**Since the 1.4.10 oracle** (lightbend/config#862) ce05 is no longer a quirk: Lightbend
raises `WrongType`, so ce05 is in `SIDECAR_ERROR_CONFS` with a Lightbend-generated
`.error` sidecar, like ce01–ce04 and ce06. Implementations MUST reject it as a type error
per HOCON.md L373 ([extra-spec-conventions.md E5](extra-spec-conventions.md#e5)), which
now agrees with Lightbend. Per-impl override entries for ce05 (rs `KNOWN_LIGHTBEND_QUIRKS`,
py `_IMPL_OVERRIDE_ERRORS`) are redundant, and the ts and go fixture runners, which
skipped ce05 while it had no sidecar, now run it.

**Up to 1.4.9 (history):** Spec S10.13 says this should be a type error (object in string
concat). However, Lightbend 1.4.3–1.4.9 silently accepted it: the object wins and the
trailing unquoted scalar `x` is discarded, yielding `{"b": 1}`. ce05 had no `.error`
sidecar (the generator cannot produce one when Lightbend does not throw) and was
excluded from `SIDECAR_ERROR_CONFS`; per the o3co strict-HOCON-spec posture the
implementations rejected it anyway, as a deliberate Lightbend divergence, with the
per-impl tests asserting the error directly.

Other S10.13 coverage runs through ce03 (`[1, 2] 3`), ce04 (`3 [1, 2]`), ce06 (`x { b: 1 }`), and ce12/ce13 for resolved-substitution variants — Lightbend errors on all of these (sidecars produced).

### us02 / us03 / us13 (cluster 3c, formerly strict-spec divergence — re-aligned with Lightbend 2026-05-20)

**Historical context:** these three S8.6 fixtures previously encoded a strict
xx.hocon reading of HOCON.md L270-276 ("an unquoted string may not begin with
`-` or digits") that diverged from Lightbend's pragmatic interpretation. They
were excluded from `SUCCESS_CONFS` and from `SIDECAR_ERROR_CONFS` (Lightbend
accepts them silently), with per-impl override lists pinning them to error.

**Re-alignment:** xx.hocon issue [#31](https://github.com/o3co/xx.hocon/issues/31)
(2026-05-20, @cgordon) surfaced `b = ${a}-bar` rejected by the same strict
reading extended into concat-continuation. Investigation determined this was a
spec-interpretation difference, not a Lightbend divergence to preserve. E8 was
rewritten to adopt Lightbend's reading (see
[extra-spec-conventions.md E8](extra-spec-conventions.md#e8)), and us02/us03/us13
moved into `SUCCESS_CONFS` with their Lightbend-produced `-expected.json`
sidecars:

- `us02-hyphen-no-digit` (`a = -foo`) → `{"a":"-foo"}` — `-` not followed by a
  digit is treated as the start of an unquoted run.
- `us03-hyphen-alone` (`a = -`) → `{"a":"-"}` — same rule.
- `us13-leading-zero` (`a = 01`) → `{"a":1}` — value-start digit-led runs use
  Java numeric semantics (`Long.parseLong` accepts the leading zero).

Per-impl override entries (`IMPL_OVERRIDE_ERRORS` in ts, `KNOWN_LIGHTBEND_QUIRKS`
in rs, `implErrors` in go) are removed as part of the per-impl E8 amendment PRs.

**New concat-continuation fixtures (us17–us30)** were added alongside the E8
rewrite to pin the broader rule across the probe matrix (groups A/B/D/E):
`${a}-bar`, `${a}-`, `${a}--bar`, `${a}-1`, `${a}1bar`, `${a}.bar`, `${a}_bar`,
`"foo"-bar`, `"foo".bar`, `"foo"1bar`, `${a}-${a}`, `${a}-${b}`, `foo-${a}`,
`"foo"-${a}`. All ship with `-expected.json` sidecars from Lightbend output.

Other S8.6 coverage: us01/us04-us12/us14/us16 (Lightbend value-layer-equivalent;
in `SUCCESS_CONFS`), us15 (`a = 1e+x`) — `+` reservation, error in both Lightbend
and impl (`.error` sidecar in `SIDECAR_ERROR_CONFS`).

**Unquoted-`+` fixtures (us31–us59)** pin the full rule of E8 step 4 (S8.1): outside
quotes `+` is legal only inside a run that parses as a number (the exponent sign,
`1e+5`) or as the `+=` operator. Errors (`SIDECAR_ERROR_CONFS`): us31–us34, us36–us39,
us47–us52, us59 (`-.5e+3`, since the 1.4.10 oracle: a run starting `-.` does not
convert, so its `+` is outside a number), and key position us56/us57. Successes
(`SUCCESS_CONFS`): us35, us40–us46, us53, key position us54/us55, and the `+=` guard
us58 (`x = [1]` then `x += 2`; a scalar prior value is avoided because `1`
concatenated with `[2]` is a resolve-time type error, which would not isolate `+`).
Lightbend output (1.4.6, regenerated on 1.4.10) for every one matches the convention,
so none of them is a Lightbend quirk. Up to 1.4.9 us59 was a success (-500); the
implementations follow that until their lexer PRs for
[#140](https://github.com/o3co/xx.hocon/issues/140) land.

**Number-lex edge fixtures (us60–us67, S8.4)** have no `+`; they pin which
`.`-bearing runs are numbers (E8 number-lex steps 1–3). A run Java parses is a
number: us60 `1.` → `1`, us61 `1.e5` → `100000`, us62 `-1.` → `-1`. Otherwise it is
unquoted text: us63 `-.5` → `"-.5"` (since the 1.4.10 oracle a run starting `-.` fails
conversion, lightbend/config#861; up to 1.4.9 it was `-0.5`, which the implementations
still produce until [#140](https://github.com/o3co/xx.hocon/issues/140) lands), us64
`1.5.`, us66 `-.`, us67 `1.e`, and us65 `.5` (a leading `.` is never number-lexed).
All are in `SUCCESS_CONFS`, generated by Lightbend 1.4.6 and regenerated on 1.4.10;
none is a Lightbend quirk.

### ir03 / ir04 (cluster 3e, S12.5 strict-spec divergence)

Two S12.5 fixtures encode strict-HOCON-spec behaviour where Lightbend silently
accepts spec-violating dotted-include paths:

- `ir03-include-dot-foo-equals` (`include.foo = 1`) — spec says parse error
  (HOCON.md L570 reserves `include` from beginning a key path expression);
  Lightbend's tokenizer joins `include.foo` into a single unquoted token, then
  PathParser splits it later; `isIncludeKeyword` matches only the bare 7-char
  `include` token, so the joined form silently parses as a regular nested key:
  `{"include":{"foo":1}}`.
- `ir04-include-nested-object` (`a = { include.bar = 1 }`) — same mechanism
  inside a nested object literal. Lightbend produces `{"a":{"include":{"bar":1}}}`.

**Conformance test treatment:** both are EXCLUDED from `SIDECAR_ERROR_CONFS`
(the safety net would fire on Lightbend's silent accept). The `.conf` files are
kept on disk for per-impl test loading. Per the o3co strict-HOCON-spec posture
(see [extra-spec-conventions.md E9](extra-spec-conventions.md#e9)),
**implementations MUST reject `ir03`/`ir04`** per HOCON.md L570 — a deliberate
Lightbend divergence.

The remaining S12.5 negative fixtures (ir01 `include = 1`, ir02 `include : 1`,
ir10 `include += [1]`, ir12 `include` + newline + `foo.conf`, ir13
`include { x = 1 }`) all cause Lightbend to throw via the include-statement
parser (text after `include` is not a valid include argument); these live in
`SIDECAR_ERROR_CONFS` with `.error` sidecars produced.

### ef01–ef06 (cluster 3h, S3.1 — empty document parses to `{}`)

Six fixtures pin the S3.1 rule that an empty document is valid HOCON parsing
to the empty object:

- `ef01-empty.conf` — fully empty file
- `ef02-whitespace-only.conf` — three spaces
- `ef03-newlines-only.conf` — newlines only
- `ef04-comment-only.conf` — only `# only a comment\n`
- `ef05-bom-only.conf` — only the UTF-8 BOM (`ef bb bf`)
- `ef06-mixed-ws-comment.conf` — whitespace + comment + blank lines

HOCON.md L130-132 describes the *JSON baseline* ("Empty files are invalid
documents"); the L134 HOCON relaxation parses any file not beginning with `[`
or `{` as if enclosed in `{}`, so an empty document is `{}`. Lightbend's
`ConfigFactory.parseString("")` returns `SimpleConfigObject({})` — verified
across all 6 variants.

**Conformance test treatment:** all 6 are processed as `SUCCESS_CONFS` so the
generator emits `expected/hocon/empty-file/<name>-expected.json = {}` matching
Lightbend's output, and **the sidecars are normative as-is** — implementations
must parse each fixture to `{}`; no per-impl override list applies.

*(History: cluster 3h originally shipped these under a strict-spec divergence
posture — impls rejected via per-impl override lists, treating Lightbend's
accept as a quirk. That posture rested on misreading the L130-132 JSON
baseline as HOCON-normative and was revoked 2026-07-23; see
[extra-spec-conventions.md E10](extra-spec-conventions.md#e10).)*

### properties-conflict/pc01–pc04 (cluster 3h, S23.4)

Four `.properties` fixtures encode the L1485 "object wins" rule for dotted
keys that conflict with scalar keys:

- `pc01-forward.properties` — `a=hello\na.b=world` → `{a:{b:"world"}}` (object wins)
- `pc02-reverse.properties` — same content, reverse order → same result (order-independent)
- `pc03-deep-forward.properties` — `a.b.c=v1\na.b=v2` → `{a:{b:{c:"v1"}}}` (object wins at deeper level)
- `pc04-deep-reverse.properties` — `a.b=v1\na.b.c=v2` → `{a:{b:{c:"v2"}}}`

**Generator note**: these are processed via `PROPERTIES_CONFS` (a new
fixture class), running through Lightbend's direct `ConfigFactory.parseFile(.properties)`
path — NOT via a wrapping `.conf` with `include "...properties"`. Lightbend's
include path is order-dependent (insertion order leaks through) and silently
violates the L1485 rule for pc02/pc03. The direct `parseFile(.properties)`
path is spec-compliant; per-impl conformance tests should match that contract
by calling each impl's `parseProperties()` / `propsToObjectVal()` / etc.
function directly on the `.properties` file, NOT via `include`.

---

## Test-package registry fixtures (E11 — `include package(...)`)

The `include-package/` fixture group is structurally different from all other
groups because Lightbend has no concept of `package(...)`. This group follows
the **per-impl registry population model**:

1. No `expected/hocon/include-package/` directory. The Java generator is NOT
   run for these fixtures and MUST NOT be added to `SIDECAR_ERROR_CONFS`,
   `SUCCESS_CONFS`, or any other generator array.
2. Each fixture requires per-impl test code to **pre-populate a registry**
   (impl-specific) with test-package content before calling `parse()`.
3. Expected outputs are described in `testdata/hocon/include-package/README.md`
   — a human-readable description of the merged output (for success fixtures)
   or the error category (for error fixtures).

### `_packages/` convention

Test-package content lives in `testdata/hocon/include-package/_packages/`. The
leading `_` marks this directory as non-fixture: per-impl test runners that
iterate a directory for `.conf` files MUST skip `_packages/`. The authoritative
registry key for each file is the `# Registry key:` comment inside the file —
the filesystem path encodes `/` as `_` for filesystem compatibility but is NOT
the registry key.

### Per-impl override: ipk03 (collision test)

ipk03 exercises go.hocon / rs.hocon explicit-registry collision policy. ts.hocon
and py.hocon have no explicit registry (both resolve `(identifier, file)` through
a resolver hook — Node `require.resolve` by default in ts, a filesystem-convention
resolver in py), so ipk03 is not applicable to them. Their runners must skip it:

- ts.hocon: `it.skip` in `tests/conformance/include-package.test.ts` (or an equivalent skip list)
- py.hocon: `skip_reason` on the ipk03 case in `tests/test_include_package_fixtures.py`
- rs.hocon: `KNOWN_LIGHTBEND_QUIRKS` — mark as go/rs only
- go.hocon: `implErrors` — mark as go/rs only

### Why no `.error` sidecars for this group

The generator oracle (Lightbend) does not throw on `package(...)` syntax —
it would parse it as an unknown qualifier or a token error with different
semantics than E11 intends. Lightbend error messages cannot be used as
conformance targets here. Instead, per-impl conformance tests assert error
category directly (any `HoconError` for parse-error fixtures; registration
error before parse for ipk03; cycle error for ipk13/ipk14).

This follows the same spirit as ir03 / ir04 / ef01–ef06 (and ce05 up to the 1.4.9 oracle), but with the
additional twist that the expected outcome is never "Lightbend says X"; it is
always "E11 spec says X".

---

## Format-ingestion fixtures (F-items — the format adapters)

`testdata/format-ingestion/` is structurally different from every group above
because **there is no oracle**. Lightbend has no equivalent of these adapters,
so the expectations are not generated: they encode the project's own F-item
decisions from [`format-ingestion-mapping.md`](format-ingestion-mapping.md), and their entire value
is differential — the four implementations must agree with them and with each
other. Nothing under this directory is produced by `generate/`, and it lives
under `testdata/` rather than `expected/` for that reason (`make clean` deletes
generated JSON).

### File layout

```text
testdata/format-ingestion/
  manifest.json                        — the case list; the only entry point
  env/fi1*.env.json                    — `env-vars` inputs: {prefix, vars}
  env/fi1*.env                         — `dotenv` inputs
  jsonc/fi2*.jsonc
  toml/fi3*.toml
  yaml/fi4*.yaml
  properties/fi5*.properties
  <dir>/<id>-expected.json             — success expectation, compact + key-sorted
```

Prefix blocks follow the format: `fi1x` env, `fi2x` JSONC, `fi3x` TOML,
`fi4x` YAML, `fi5x` Properties.

The env block `fi10`–`fi19` is now full. A further env case takes the two-digit
form (`fi110`); case order is the `cases[]` array, never lexical order of the ids, so
the widened id sorts where the manifest puts it.

### Manifest schema

Each entry of `cases[]`:

| Field | Required | Meaning |
| --- | --- | --- |
| `id` | yes | Case id; also the origin description passed to the adapter. |
| `format` | yes | `env` / `jsonc` / `toml` / `yaml` / `properties`. |
| `input` | yes | Path to the input, relative to the manifest. |
| `kind` | `env` only | `env-vars` (a JSON `{prefix, vars}` document mounted through the bulk-mount entry point) or `dotenv` (`.env` text). |
| `prefix` | optional, `dotenv` only | Mount prefix handed to the `.env` entry point; absent means `""` (mount everything). `env-vars` inputs carry their prefix inside the JSON document instead. |
| `expect` | yes | `ok` or `error`. |
| `expected` | when `ok` | Path to the expected JSON. |
| `cites` | optional | Substring the error message must contain. Present only where the wording is the adapter's own; omitted where the message comes from an underlying decoder and therefore differs per language. |
| `note` | yes | Which F-item the case pins, and why the case is shaped that way. |

### Per-impl runner contract

A runner reads `manifest.json`, and for each case reads `input`, dispatches on
`format` (and `kind`), then:

- `expect: "error"` — the adapter must raise the implementation's adapter-error
  type. When `cites` is present, the message must contain it verbatim; there is
  no other message assertion.
- `expect: "ok"` — the produced config, rendered as JSON, must equal `expected`.

A `dotenv` case may carry `prefix`; pass it to the `.env` entry point (all four accept
an optional prefix and default to `""`). `fi18-dotenv-prefix` is vacuous without it —
the line it expects to be filtered away is one the dialect otherwise refuses, so a
runner that ignores `prefix` fails the case rather than silently passing it.

Two properties of the *reading* step are load-bearing and easy to get wrong:

1. **Read the input verbatim.** `fi24-cr-terminated-comment` separates a `//`
   comment from the next line with a lone CR, which is the whole point of the
   case. A text-mode read with universal-newline translation (Python's
   `Path.read_text()` default) rewrites that CR to an LF before the adapter sees
   it and the case passes without testing anything. Read bytes, or open with
   `newline=""`.
2. **Do not decode the BOM away.** `fi17-bom` and `fi51-bom` pin F0.9, so the
   U+FEFF has to reach the adapter. Decoding with `utf-8-sig` (or any
   BOM-consuming reader) makes both cases vacuous.

### Adding a format

`properties` was added after the first four, and the shape of that change is the
template: the fixtures and the manifest entries land here, and **each of the four
runners needs a dispatch branch for the new `format` value** — one `case` arm
calling that implementation's Properties adapter. Until a runner has it, an
unknown `format` hits its `default` arm, which panics or throws in all four. So
a new format is not a xx.hocon-only change: land the runner branches alongside
it, or the corpus sync breaks the consuming repos.

### Deliberate gaps

Not every F-item can be a shared fixture, and the ones that cannot are listed so
their absence reads as a decision rather than an oversight:

- **F1.9** (a process-environment entry that is not valid UTF-8) needs invalid
  bytes injected into a real process environment — `env-vars` fixtures are JSON
  documents, so they cannot carry an undecodable name or value at all, and the
  behaviour differs on Windows, where the environment is UTF-16. Covered by
  per-impl unit tests only.
- **F5.1 / YAML scalar resolution** (`010`, `no`, timestamps) is delegated to
  the YAML library in use; a fixture would report the libraries' differences as
  divergences of ours. See the F5 "Scope" section of the spec — YAML fixtures
  quote any scalar whose resolution is not portable.
- **F5.3 on the YAML parse path** depends on what each library hands over, and
  the injected-tree entry point (`FromValue` / `from_value`) that F5.3 also
  governs is not reachable from a manifest-driven runner.

---

## Scenario YAML fixtures (E12 — deferred substitution resolution)

The `deferred-resolution/` fixture group is structurally different from all other
groups because each scenario is **multi-step** (parse layer A, FromMap layer B,
`withFallback` chain, then `resolve()` with options). A single `.conf` file
cannot encode this structural information. Instead, each fixture is a YAML
scenario file with explicit step sequencing.

This group is normative for E12 cross-impl conformance. The Java generator
**does** run these scenarios through Lightbend (with the exception of nine
fixtures marked `lightbendSkip: true`).

### File layout

```text
testdata/hocon/deferred-resolution/
  README.md                      — schema spec + per-impl test runner contract
  dr01-basic-fallback.yaml       — scenario fixtures (dr01..dr84)
  dr02-frommap-only-fallback.yaml
  ...
expected/hocon/deferred-resolution/
  dr01-basic-fallback-expected.json  — Lightbend-resolved JSON (success cases)
  dr01-basic-fallback-expected.txt   — getter assertions + isResolved (success cases)
  dr06-required-self-ref-no-fallback-expected.error  — error category + message (error cases)
  dr11b-resolve-with-unresolved-source-expected.skip — lightbendSkip rationale
```

### Schema overview

Each scenario YAML has four top-level sections:

1. `sources:` — input atoms keyed by id; each is either `parseString` (with optional `parseOptions`) or `fromMap`.
2. `build:` — ordered list of operations (`take`, `extract`, `withFallback`, `resolve`, `resolveWith`) that produce intermediate named artifacts.
3. `expect:` — expected outcome of the final artifact (`success` with `json` / `isResolved` / `getter`, or `error` with `errorCategory` and optional `errorAt` / `errorContains`).
4. `lightbendSkip:` (optional) — when `true`, the Java generator skips the scenario and emits only a `.skip` file. Per-impl tests still run the scenario.

Full schema reference: [`testdata/hocon/deferred-resolution/README.md`](../testdata/hocon/deferred-resolution/README.md).

### Per-impl test runner contract

Per-impl conformance tests:

1. **Read scenario YAML**.
2. **Materialise sources** in declaration order:
   - `parseString` → impl's `ParseStringWithOptions` (or equivalent) with `ResolveSubstitutions: false` UNLESS `parseOptions.resolveSubstitutions = true` is set.
   - `fromMap` → impl's `FromMap`.
3. **Execute `build` steps** in order, maintaining a name→artifact map.
4. **Validate `expect`**:
   - `outcome: success`: the final artifact must succeed all `getter` assertions (read as below) and, if there is an expected JSON (next bullet), JSON-equal it.
   - **Which JSON a runner compares**: every runner compares the final artifact with `expected/hocon/deferred-resolution/<name>-expected.json` when that file exists, and with the YAML `expect.json` only when it does not. The `-expected.json` is the source: Lightbend generated it, and it is the cross-impl ground truth. The YAML `json` is a convenience copy for whoever reads the scenario. Where both exist, `make generate-model-check` fails unless they are equal as JSON values: key order and layout do not matter, but a number and a boolean differ, and so do `1` and `1.0`. `make generate` is stricter: `DeferredResolutionRunner` compares the YAML `json` in its own key order and number spelling with Lightbend's sorted output, so write the YAML `json` with its keys sorted. The YAML `json` is the only source when there is no `-expected.json`, which is the case for a `lightbendSkip: true` scenario (today dr17 and dr32). A scenario that Lightbend runs, with a YAML `json` but no `-expected.json`, also fails the check (run `make generate`).
   - **Every resolved success scenario has a tree expectation**: an `-expected.json` or a YAML `json`. A runner fails a resolved success scenario that has neither, because nothing checks its tree. It fails the same way when both exist and differ. Either is a fault of the fixture, to be fixed in xx.hocon, not a gap of the implementation, so a runner does not accept it as a known gap. `make generate-model-check` fails a success scenario Lightbend runs that does not state `isResolved: false`, has neither, and whose `-expected.txt` says `isResolved: true` or is missing. For a `lightbendSkip` scenario only the runner sees whether the result is resolved.
   - **No YAML `json` with `isResolved: false`**: a scenario must not carry a YAML `expect.json` together with `isResolved: false`. An unresolved result has no tree to compare, so the pair is a fault of the fixture, to be fixed in xx.hocon, not a gap of the implementation: a runner fails the scenario and does not accept it as a known gap. `make generate-model-check` fails it (`generate_model.py`, the scenario json check), and refuses an `isResolved` that is not `true` or `false`; no scenario has the pair today.
   - **An expected tree needs a resolved result**: a runner fails an unresolved result when the scenario has an expected tree, unless the scenario states `isResolved: false` (then the only tree there can be is an `-expected.json`, never a YAML `json`, as above). With `isResolved: false` stated, the runner compares no tree and relies on the getters. `DeferredResolutionRunner` already refuses a YAML `json` on a scenario Lightbend leaves unresolved, and writes no `-expected.json` for one.
   - **Getter assertions** probe the path as `DeferredResolutionRunner` probes Lightbend: with the string getter first. `expectString` / `expectInt` / `expectArray` read the value there. `expectError: TypeError` (Lightbend's WrongType) is required when the value there is an object, a list, or a kept stack whose top entry is an object, whether resolved or not: the string getter rejects its type before anything else. `expectError: NotResolved` is required when the value there is any other value kept unresolved (a substitution, a kept concatenation, a kept stack of other entries). A path passes through an object, and through the top object of a kept stack only where the key's stack in that object ignores fallbacks (Lightbend's peek, resolution-model §11 J7); otherwise, the key absent there or its value an object, the probe is NotResolved (`b = ${m}` / `b = {x = 1}`: `b` is TypeError, `b.x` is 1, `b.y` is NotResolved; with `b = {x = {k = 1}}` instead, `b.x` and `b.x.k` are NotResolved). An unresolved sibling does not matter: with `a.x.y = 1` / `a.z = ${m}`, `a.x.y` is 1. A path that continues below a scalar or a list is TypeError.
   - **Typed number getters** ([#171](https://github.com/o3co/xx.hocon/issues/171)): `expectInt` reads the path with the implementation's integer getter (Lightbend `getInt`; go `GetInt64E`, rs `get_i64`, py `get_int`; ts has no integer getter and reads `getNumber`, so dr72, where Lightbend truncates `"1.5"` to 1, is a ts gap until #171 settles it). `expectDouble` reads it with the floating-point getter (Lightbend `getDouble`; go `GetFloat64E`, rs `get_f64`, py `get_float`, ts `getNumber`). Both convert a string value as the getter does. `expectError` with `probe: int` or `probe: double` probes with that getter instead of the string getter: `{ path: "a", probe: int, expectError: TypeError }` says the integer getter raises WrongType on `a`. An implementation that also converts a string to a number on a typed decoding path of its own (go `Unmarshal`, py `decode`, rs serde, ts schema) asserts the same expectations there. dr62–dr72 use these.
   - **Unknown keys**: a runner must reject any getter or `expect:` key it does not know. It fails the run; it does not skip the key. A key a runner skips passes without being checked (a runner that did not know `expectDouble` would pass dr62 without calling the double getter). The known getter keys are `path`, `probe`, `expectInt`, `expectDouble`, `expectString`, `expectArray`, `expectObject` and `expectError`; the known `expect:` keys are `outcome`, `json`, `isResolved`, `getter`, `errorAt`, `errorCategory` and `errorContains`. `DeferredResolutionRunner` applies the same rule, to `lightbendSkip` scenarios too.
   - A getter assertion sets exactly one `expect…` key. Write `expectDouble` with a decimal point (`1.0`, not `1` or `1e3`: YAML 1.1 reads `1e3` as a string). `make generate` compares each getter expectation with Lightbend's result and reports a difference as `UNEXPECTED` (a `<name>-expected.UNEXPECTED` file, and `make generate` exits non-zero), so the YAML values are Lightbend's.
   - `outcome: error`: the build step at index `errorAt` (or any step if `errorAt` omitted) must raise an error mapped to `errorCategory`. `errorContains` is substring-matched against the error message.

**Order: checks no known gap may accept, before step errors.** A runner makes the checks that no known gap may
accept before it acts on an error raised by a build step (compares it with an expected error, or accepts it as a
known gap). Those checks are: the tree consistency of the Lightbend `-expected.json` against the YAML `expect.json`;
the other fixture faults decidable from the fixture alone (a YAML `json` with `isResolved: false`; for a scenario
Lightbend runs, a resolved success with no tree, which its `-expected.txt` decides); and an unknown getter or
`expect:` key. A missing tree that only the result shows (a `lightbendSkip` scenario) is checked once there is a
result. Otherwise a known gap of the step-error kind could absorb a fixture whose two trees disagree, and the fault
would never surface. *Today all four implementations check the tree consistency only after a step error. Unknown
`expect:` keys they already check before acting on a step error; py checks unknown getter keys only later. This affects no fixture: `generate_model.py`'s scenario json
check (`make generate-model-check`) fails a tree disagreement on the fixtures themselves, and `DeferredResolutionRunner`
(`make generate`) an unknown key. Each implementation adopts the order at its next runner change.*

### Generator behaviour (DeferredResolutionRunner)

`generate/src/main/java/DeferredResolutionRunner.java` runs each `.yaml` through
Lightbend `com.typesafe.config` and emits:

- `<name>-expected.json` — resolved JSON (success scenarios). For `isResolved=false` configs (AllowUnresolved=true), Lightbend's raw render is preserved as-is because unresolved substitutions are not valid JSON.
- `<name>-expected.txt` — human-readable record of `isResolved` and per-getter assertion results (`<path>: <value>` or `<path>: ERROR: <category>`; `<path> [getDouble]` for `expectDouble`, and `[getInt]` / `[getDouble]` for an `expectError` with `probe`).
- `<name>-expected.error` — `Category: <cat>\nAt: <step>\nMessage: <msg>` for error scenarios. WARN lines are appended when the fixture's expected category or `errorContains` does not match Lightbend's output — these indicate intentional Lightbend divergence (decision 10) or fixture-author mismatches that need review.
- `<name>-expected.skip` — `lightbendSkip` rationale for skipped scenarios.

The generator wires into the existing `GenerateExpected.main` pipeline; running
`./gradlew run` produces all `dr*` outputs alongside the existing groups.

### lightbendSkip mechanism

Eleven fixtures are currently marked `lightbendSkip: true`:

- **dr11b** (`ResolveWith with unresolved source`): intentional Lightbend divergence per E12 decision 10. Lightbend does NOT precondition-check the source; E12 deliberately strengthens this to `NotResolved`. Lightbend cannot produce ground truth here.
- **dr17** (`E11 package include + deferred resolve`): Lightbend has no `package(...)` qualifier (E11 is non-JVM extension). Per-impl tests run with their registered package content; Lightbend skips.
- **dr32** (`nested key order after withFallback, names swapped`): Lightbend orders object fields by key hash, so it keeps the nested value in the receiver's field for dr31 and in the fallback's field for dr32. The receiver-first order of [resolution-model §8.3](resolution-model.md) does not depend on the names; per-impl tests assert the YAML `json`.
- **dr42** (`lookup through a kept stack, judged on the raw stack, reader last`): Lightbend's peek through a kept stack uses whatever value it holds, so with these key names it finds the already-resolved `x = 5`, and with the reader named first (dr41) it fails with NotResolved. [resolution-model §11 J7](resolution-model.md) judges the raw stack in every order: NotResolved. Its `.expectation.md` (`kind: o3co-J7`) records the decision, and `make generate-model-check` checks that the reference model gives the YAML's outcome (see "Resolution-model fixtures" below).
- **dr43** (`the same through a substitution entry, reader last`): Lightbend uses the memoized `t` (`x = 5`) for these key names, and NotResolved with the reader named first. J7 walks the kept stack again with no memoized result answering, so it is NotResolved in every order. Its `.expectation.md` (`kind: o3co-J7`) is checked like dr42's.
- **dr44** (`the same through a nested copy d = {c = ${a}}, reader last`): as dr43; `find` starts again from the root when it meets a kept stack, so the copy inside `d` is judged on the raw stack too. Checked like dr42.
- **dr47** (`a memoized list does not answer the second descent, reader last`): Lightbend uses the memoized `s = [5]` for these key names and omits the reader; J7 judges the raw list `[${r}]`, so NotResolved. Checked like dr42.
- **dr50**, **dr51** (`a cycle through a kept stack, each line order`, py.hocon#79): document order decides where the cycle breaks ([resolution-model §11 J9](resolution-model.md), E23 document order). dr50 (stack first) loads with `a` and `b` kept; dr51 (reader first) is NotResolved. Lightbend 1.4.10 is order-stable here but key-name-dependent: "part of a cycle" in both orders with these names, NotResolved with b → q, a → c (dr52, Lightbend-generated). We choose key-name independence. Each has an `.expectation.md` (`kind: e23-order`) checked like dr42's; dr50's `expect:` is `isResolved: false` with `NotResolved` getters on the kept root fields, which the model checks as "the resolve succeeds and those root fields stay kept".
- **dr78**, **dr79**, **dr83**, **dr84** (`ResolveWith on a field with several assignments`): Lightbend throws `BugOrBroken` ("replace in parent not possible"). [resolution-model §8.4](resolution-model.md) says what the result is; per-impl tests assert the YAML `json`.

Marking a scenario `lightbendSkip: true` ALSO requires the runner to write a
`.skip` file documenting the rationale. The fixture YAML's `description` field
is used verbatim — fixture authors must explain WHY Lightbend cannot verify the
scenario in the description.

### Why YAML and not `.conf`?

Multi-step scenarios cannot be encoded in a single `.conf`. Earlier fixture
groups (subst-tokenize, env-var-list) encode multi-aspect behavior via paired
sidecars (`.env`, `.error`); for E12 the structural complexity (parse with
options → fromMap → multiple withFallback → resolve with options) exceeds what
sidecars can express cleanly. YAML's named-key + structured-list shape maps
directly to the step sequence.

---

## Resolution-model fixtures

The `resolution-model/` group pins the resolver rules of
[`docs/resolution-model.md`](resolution-model.md): merge stacks, look-back views, restricted lookup,
memoization and the cycle rule (E23 rule 1). It is the first group that mixes Lightbend expectations with
expectations no oracle provides, so every case states where its expected file comes from. There are two
kinds:

| kind | marker | expected file written by |
| --- | --- | --- |
| **lightbend** | listed in `SUCCESS_CONFS` / `SIDECAR_ERROR_CONFS` in `GenerateExpected.java`; no sidecar | Lightbend 1.4.10 (`make generate`), like any other group |
| **E23 / o3co** | `<name>.expectation.md` with `kind:` set to `e23-order`, `e23-view-reentry`, `e23-memo`, `e23-cycle-break` (E23 rule 1, resolution-model §6.3), `o3co-J1` … `o3co-J5`, `o3co-J7`, `o3co-J8`, `o3co-J10`, or `o3co-limit` (the limits after a cycle break and on the size of a value, resolution-model §10.3, §10.4) | the reference model (`make generate-model`) |

The `.expectation.md` sidecar lives next to the `.conf` in `testdata/`, not in `expected/`, because it is
hand-written input: it names the E23 rule, the resolution-model §11 decision (J1–J5, J7) or the §10.3 or §10.4 limit, and records
Lightbend's own result for comparison.

A sidecar may also sit next to a `deferred-resolution/` scenario (`<name>.yaml`) that is `lightbendSkip: true`
(dr42–dr44 and dr47, `kind: o3co-J7`; dr50 and dr51, `kind: e23-order`). Such a scenario's expectation is its own `expect:` block, so the model writes nothing:
`make generate-model` and `make generate-model-check` run the scenario's document through the model (one
`parseString` source, `take` then `resolve` with `useSystemEnvironment: false`) and fail unless the model gives
that outcome.

### The generator boundary

`generate/reference-model/` is an **expectation generator, not a fifth implementation** (see its
`README.md`):

- `make generate-model` writes expected files only for cases that have an `.expectation.md`.
- It **refuses**, with a non-zero exit, any case that `GenerateExpected.java` lists, and any case in the root of
  `testdata/hocon/` (the Lightbend mirror). So a Lightbend-aligned case can never be overwritten by the model.
- Symmetrically, `GenerateExpected` throws if a case it lists has an `.expectation.md`.
- It fails on any case the model cannot evaluate: a parse error, an internal error, or a missing include target.
- `make generate-model-check` fails if any model-written file is out of date, or if a model-written `.error`
  is left over from a case that no longer has a sidecar.
- Its error expectations use the ordinary `.error` sidecar. The `Exception class:` line is
  `o3co reference model (generate/reference-model, not Lightbend)`, and `Category:` is the category of the
  model's error. Runners treat it like any `.error` file: the case must fail with that category, and the
  message is not asserted.

### Runner contract

- **lightbend** and **E23 / o3co** cases are asserted like every other `.conf` fixture: `-expected.json`
  equality, or an error of the sidecar's `Category` for `.error`. An `o3co-limit` `.error` case has
  `Category: ResolutionLimit`: it must fail with the implementation's resolution-limit error (resolution-model
  §10.3, §10.4), not with another one.
- `*-inner.conf` files are include targets, not cases.
- The group is in `HERMETIC_NO_ENV_GROUPS`. Cases that need an environment variable set (the own-path env
  fallback of resolution-model §4.4, J5) are per-impl tests.

The zig-hocon conformance rows that resolution-model.md cites (`self-referential-examples/…`,
`plus-equals-field-separator/…`, …) and their key-renamed variants are not copied into this group; they
arrive with the suite vendoring ([#132](https://github.com/o3co/xx.hocon/issues/132)).

---

## Model corpora (sibling set, concatenation-join set)

`testdata/model-corpora/sibling-set/` and `testdata/model-corpora/concat-join-set/` publish the documents of the reference model's
sibling gate (resolution-model §12) and concatenation-join gate (§10.2 item 1) with the model's expected outcomes
in both modes, as JSON Lines sharded by family (`<family>.jsonl`). They are generated by
`generate/reference-model/publish_corpora.py` and checked by `make corpora-check` (part of
`make generate-model-check`). Each group's README says what a runner compares: the outcome, an error's category,
the strict value with its key order, and under `allowUnresolved` `isResolved`, the getters, the kept form and its
weight. `lbStatus` (sibling set) is metadata, never compared. Records over 16 KiB, theoretically the accepted
exponential kept-value class (xx#156), are listed in the group's `excluded.json` and not published. The corpora sit outside `testdata/hocon/`, so no `.conf`
group runner reads them: an implementation fetches `testdata/model-corpora/` and runs it with its own runner.

## Fixture naming convention

| Prefix | Group | Coverage |
| --- | --- | --- |
| `ce01`–`ce15` | `concat-errors/` | S10.4 / S10.13 / S10.19 concat type-check (cluster 3b) |
| `st01`–`st20` | `subst-tokenize/` | Substitution tokenization (Phase 4) |
| `st-err01`–`st-err11` | `subst-tokenize/` | Substitution tokenization errors (Phase 4) |
| `na01`–`na21` | `numeric-obj-array/` | Numeric-object-to-array conversion (Phase 6 #2, S15; na13–na21 the concat-time conversion of resolution-model §1.3 rule 0) |
| `ev01`–`ev11` | `env-var-list/` | S13c env-var list expansion `${X[]}` / `${?X[]}` (cluster 3a) |
| `ev12a`–`ev12b` | `env-var-list/` | S13c.5 — list suffix suppresses scalar env-var fallback (cluster 3g follow-up) |
| `ev13` | `env-var-list/` | S13c — optional list expansion in isolation, not inside concat (cluster 3g follow-up) |
| `us01`–`us67` | `unquoted-starts/` | S8.6 unquoted-string-starts (cluster 3c); `us17`–`us30` concat-continuation ([E8](extra-spec-conventions.md#e8), xx.hocon [#31](https://github.com/o3co/xx.hocon/issues/31)); `us31`–`us59` the unquoted-`+` rule (S8.1, E8 step 4) in value and key position — 17 `.error` sidecars (us59 since the 1.4.10 oracle), 12 success guards incl. the `+=` operator (`us58`); `us60`–`us67` S8.4 number-lex edges without `+` (`1.`, `-.5`, `1.5.`, `.5`, …), all success |
| `ir01`–`ir14` | `include-reservation/` | S12.5 strict-spec `include` reservation at key-path start (cluster 3e) |
| `sr01`–`sr11` | `self-ref-lookback/` | S13a.13 optional self-ref in value concatenation look-back (cluster 3f) |
| `ef01`–`ef06` | `empty-file/` | S3.1 empty document parses to `{}` (cluster 3h; reject-posture revoked 2026-07-23 per [E10](extra-spec-conventions.md#e10)) — `{}` sidecars normative, no override |
| `bsl01`–`bsl09` | `byte-single-letter/` | S21.4 binary single-letter K/M/G/T/P/E byte abbreviations (cluster 3h) — per-impl `getBytes()` assertion |
| `pc01`–`pc04` | `properties-conflict/` | S23.4 `.properties` object-wins conflict (cluster 3h) — direct `.properties` parse, no `.conf` wrapper |
| `ipk01`–`ipk14` | `include-package/` | E11 `include package(...)` qualifier — service-locator pattern; no Lightbend sidecars; per-impl registry-population model (see "Test-package registry fixtures" section above) |
| `dr01`–`dr48` (with `dr11a`/`dr11b`), `dr49`–`dr61`, `dr73`–`dr84` | `deferred-resolution/` | E12 deferred substitution resolution lifecycle — multi-step scenario YAML format (parse / withFallback / resolve); Lightbend ground truth via `DeferredResolutionRunner`; 11 `lightbendSkip` (dr11b, dr17, dr32, dr42, dr43, dr44, dr47, dr50, dr51, dr78, dr79) per "Scenario YAML fixtures (E12)" section above; dr33–dr35 pin that a resolved Config merged again keeps ignoresFallbacks and quotedness (§8.3; Lightbend-generated); dr36–dr48 pin resolution-model §8.2 / J7 (a lookup through a kept stack under allowUnresolved); dr50–dr52 pin J9 (a cycle through a kept stack, broken in document order); dr53 is J10's shape under allowUnresolved (Lightbend-generated; J10's copy count is pinned by `limit_probes.py`); dr54–dr56 pin the kept-stack rules of the C2 round (§8.2 a substitution whose target is a pending merge, §3.2 W2 over a kept stack; Lightbend-generated); dr57 pins §11 J5 under allowUnresolved, dr58–dr61 the left-to-right joins of §8.2's pending-merge rule (Lightbend-generated); dr73–dr81 pin `resolveWith` (§8.4) |
| `kh01`–`kh09` | `key-hyphen-position/` | S8.6 in key position (xx.hocon [#42](https://github.com/o3co/xx.hocon/issues/42), v1.5.3) — hyphen-start segments accepted in field keys per Lightbend; previously over-strict in ts/rs/go. kh08 pins the hyphen-then-digit branch (`-1bar` accepted verbatim, not number-lexed); `kh09` pins the same inside `${…}` (xx.hocon [#204](https://github.com/o3co/xx.hocon/issues/204)) |
| `pw01`–`pw13` | `path-expr-whitespace/` | Path-expression literal whitespace preservation (xx.hocon [#42](https://github.com/o3co/xx.hocon/issues/42), v1.5.3) — whitespace adjacent to dots in path expressions taken verbatim per Lightbend; `pw04` is a combined-regression guard (no whitespace at dot); `pw06` pins trailing-dot rule still errors (BadPath); `pw07` pins HOCON_WS tab coverage adjacent to dot; `pw08`–`pw13` pin the same inside `${…}` (xx.hocon [#199](https://github.com/o3co/xx.hocon/issues/199)), where whitespace after the `${` and before the `}` is dropped |
| `ar01`–`ar03` | `array-root/` | S3.5 array-root document rejected with a **type** error at the Config boundary after a successful syntax parse (Lightbend `WrongType` "has type LIST rather than object at file root"); `ar03` pins S14b.1 — an included file with array root is invalid (L993-994), error names the *included* file. `.error` sidecars; per-impl tests assert the impl's type-mismatch error class, not a syntax error |
| `pe01`–`pe08` | `path-empty-segment/` | S11.7 empty path segments in **key** position (xx.hocon [#68](https://github.com/o3co/xx.hocon/issues/68)) — the spec's own invalid examples `a..b` (L517) and paths starting/ending with `.` (L518-519). `pe03` (trailing dot) and `pe08` (substitution position) were already rejected by all four impls and act as regression guards; `pe01`/`pe02`/`pe04`/`pe05`/`pe06` were the 4-way gap. `pe07` is the S11.6 SUCCESS guard: a **quoted** empty segment (`a."".b`) is legal |
| `rq01`–`rq40` | `subst-removed-target/` | S13.10 — a **required** substitution whose target field was removed by an undefined optional is an error (xx.hocon [#123](https://github.com/o3co/xx.hocon/issues/123)). `rq01`–`rq16` are `.error` sidecars: field value, forward reference, both-optionals concat (S13.15), array element, string / object / array concat, nested path, optional cycle, optional self-ref (S13a.4), an optional closing a cycle, two include fix-up cases (`rq12`/`rq13`), the include fallback reaching a removed original path (`rq14`), a later object that merges rather than hides (`rq15`), and a kept prior value that is itself the reference (`rq16`); `rq29` (also `.error`, numbered after the guards) pins that a fixed-up path that is found but removed does not fall back to the original path even when that has a value. A required self-ref whose only prior was removed is left to [#125](https://github.com/o3co/xx.hocon/issues/125) (multi-level prior). `rq30`–`rq33` (`-pending-125`) are EXPECTED-LB success fixtures that fail in all four impls until #125: two undefined optionals over a value, or a self-ref chain, lose the bottom layer, so the field looks removed; impls mark them pending with a pointer to #125, not a pinned wrong value. `rq34`–`rq38` (`-window`) are acceptance rows for the #67 window, which #123 moved into: configs Lightbend loads that a single-slot #123 fix rejected (`rq34`–`rq37`), and a list path that must stay an error (`rq38`, `.error`). `rq39` (sibling-leaf optional overrides of an object default; rs/ts/py silently drop a leaf today) and `rq40` (`.error`, rq11 over a prior object) were added from the rs #123 review. `rq17`–`rq28` are success guards: optional reference, prior value kept (incl. the [#115](https://github.com/o3co/xx.hocon/issues/115) object case without include), later definition, hidden references (S13a.5), empty parent object, include fallback finding a value, and the optional cycles / self-ref under `rq09`–`rq11` on their own (`rq25`–`rq28`) — a `.error` fixture passes on any error, so these catch a fix that makes the optional itself fail. Each include case has its own `-inner.conf`. The group is in `HERMETIC_NO_ENV_GROUPS` (both loops); its `${?}` env names are `GH123_`-namespaced, and the path optionals in `rq09`–`rq11` / `rq25`–`rq28` (`${?a}`, `${?b}`) find a value in the document first, so env is not reached |
| `io01`–`io20` | `include-optional-prior/` | S13.11 through a root-level include (xx.hocon [#115](https://github.com/o3co/xx.hocon/issues/115)) — an undefined optional that an included file assigns to a root-level key leaves the including file's prior value in place. All success fixtures. `io01`–`io08` are the rs/ts/py gap (scalar, array, object, object + reference, both optionals, object concat, nested include, optional path reference; `io01` is differential fuzz seed 25); `io09`–`io15` are the shapes already right in all four impls (include under a key, nested field, optional after or inside the included file, dotted key, self-ref across the include, no include). `io16` (numbered after the guards; S14b.3, not S13.11) is the same root cause without an optional: an included `a = ${b}` must merge with `a`'s prior object. `io17`–`io19` are #67-window acceptance rows found by the #115 reviews: a hidden array under an included object is never evaluated (`io17`), a scoped prior must not leak into `${a}` (`io18`), and a live required prior under an included object is an error (`io19`, `.error`, BREAKING for rs/ts/py). `io20`: a folded self-ref must survive an included `${?U} { … }` concat. Each include case has its own `-inner.conf` (`io07` also `-inner-inner.conf`). In `HERMETIC_NO_ENV_GROUPS`; env names are `GH115_`-namespaced, and `io08`'s path optional is the dotted `${?gh115_missing.b}`, which no env var can satisfy |
| `oc01`–`oc06` | `optional-cycle-repeat/` | A substitution cycle written twice ([go.hocon#218](https://github.com/o3co/go.hocon/issues/218), [rs.hocon#199](https://github.com/o3co/rs.hocon/issues/199)): `a = ${?b}` / `b = ${?a}` / `a = ${?b}` / `b = ${?a}` overflowed the stack in go and rs (process crash) and gave a `ParseError` in ts/py; Lightbend gives `{}`. `oc02` (required form) is `.error`; `oc04` repeats the cycle through an include (go crashed); `oc05`/`oc06` are guards already right in all four. In `HERMETIC_NO_ENV_GROUPS`, since `${?a}` / `${?b}` would otherwise reach env vars |
| `rm01`–`rm03` | `resolve-memo/` | #67 / #125 window step (a): resolved values are memoized per value instance, not per path. `rm01` (zig-hocon `self-referential-examples/033`): rs/ts/py cache the lower layer's `bar.foo = 42` under the live path, giving `baz = 42` instead of 43; go errors. `rm02` (`.error`): rs/ts/py cache a field of `${b}` under `gh67_y.c` although `gh67_y` is a list. `rm03` is a guard: a path through an object-valued alias, right in rs/ts/py, failing in go until the #67 window lands. In `HERMETIC_NO_ENV_GROUPS`, since Lightbend would read `${gh67_y.c}` from an env var of that name; the `gh67_` prefix keeps it hermetic for runners that leave env lookup on |
| `so01`–`so04` | `stack-override/` | #67 / #125 window, [E23](extra-spec-conventions.md#e23) "re-enter": the common defaults-then-override shape `server = ${defaults}` / `server { port = 8080, url = …${server.host}… }` resolves in Lightbend (`so01`, all four impls fail today). `so04` has the other order, where `${defaults}` wins and `url` follows it to `:80`; all four fail, and rs/ts/py silently give `:8080`. Written as one concatenation it is a re-entry and an error (`so02`, `.error`). `so03` reads the merged object from outside (go fails today) |
| `uf01`–`uf17` | `unquoted-forbidden/` | S8.1 backtick — the one forbidden character (L245-247) still accepted by unquoted-string lexers in all four impls (xx.hocon [#68](https://github.com/o3co/xx.hocon/issues/68)); the other forbidden characters were already rejected. `uf01` value position, `uf02` key position, `uf03` mid-token; `uf04` is the SUCCESS guard (backtick inside a quoted string is ordinary content). `uf05`–`uf11` (S8.1 `:` / `=`): a `:` or `=` after a value — an unquoted string (`uf05` `a = x:y`, `uf06` `a = x=y`, `uf08` `a = x = y`), a number (`uf07` `a = 1:2`), a substitution (`uf11` `${a}:x`), a list item (`uf09`) and a nested object's value (`uf10`) — is a Parse error in Lightbend 1.4.10; ts, py and rs read the token as text and concatenate it, go rejects it. `uf12` is their SUCCESS guard (`:` / `=` quoted, alone or concatenated). `uf13`–`uf16` pin that `//` inside `${…}` is a parse error (xx.hocon [#200](https://github.com/o3co/xx.hocon/issues/200)), and `uf17` is their SUCCESS guard (a quoted `//`, a single `/`) |
| `qc01`–`qc12` | `quoted-control/` | S1.2.4 raw C0 control (U+0000–U+001F) inside a **double-quoted** (non-triple) string (xx.hocon [#130](https://github.com/o3co/xx.hocon/issues/130)) — Lightbend 1.4.9 rejects every one; the four impls rejected only LF (`subst-tokenize/st-err07`). Error cases: `qc01` tab, `qc02` U+0001, `qc03` NUL, `qc04` U+001F, `qc05` CR (value position), `qc06` key, `qc07` substitution path (the key exists, written with an escaped tab, so a lenient parser resolves it instead of failing for an unrelated reason), `qc08` `include`. SUCCESS guards: `qc09` the same controls written as escapes (value and key), `qc10` DEL / C1 (outside the C0 range), `qc11` triple-quoted (S9.1, kept verbatim), `qc12` unquoted (S8.8). The `.conf` files hold raw control bytes — edit them with a script, not an editor |
| `ue01`–`ue06` | `unicode-escape/` | S1.2 (§Unchanged from JSON, L118; no S-item covers a valid pair yet) a `\uXXXX` surrogate pair inside a quoted string is one character, as in JSON (xx.hocon [#134](https://github.com/o3co/xx.hocon/issues/134)): `\uD83D\uDE00` is U+1F600. `ue01` value, `ue02` key, `ue03` substitution path (the key is written with the raw character, so a parser that keeps the two code units fails to find it), `ue04` two adjacent pairs between other text plus a BMP escape, `ue05` lowercase hex, `ue06` the reverse of `ue03` (the key escaped, the path raw). An unpaired surrogate is S1.2.6 (out of scope) and has no fixture. A runner that compares through a JSON round trip cannot tell a combined pair from two kept code units, except in `ue03` and `ue06` |
| `ie01`–`ie13` | `include-end/` | S14a.5, S14a.8 (§Include syntax) where an include ends (xx.hocon [#129](https://github.com/o3co/xx.hocon/issues/129)): each `(` is closed and no `)` is left over (`ie01`–`ie05`), and a newline, a comma, `}` or the end of the document follows (`ie06`–`ie10` are the rejected forms, `ie11`–`ie13` the accepted ones). `ie00-inner.conf` is include-only. |
| `wp01`–`wp16` | `whitespace-predicate/` | The whitespace set of [resolution-model.md §1.3](resolution-model.md#13-resolved-concatenation-joining-pieces): exactly the 29 code points of Lightbend 1.4.10's `ConfigImplUtil.isWhitespace` (xx.hocon [#168](https://github.com/o3co/xx.hocon/issues/168)), all Lightbend-generated. U+0085 (NEL) is text, not whitespace ([E1](extra-spec-conventions.md#e1)): `wp01` / `wp02` NEL between two lists / two objects is a WrongType error (the reference model counted it as whitespace that §1.3 rule 3 drops); `wp03`–`wp10` a NEL at the end of a value, of a key, after a number, as a list item, between two substitutions, after a quoted string, in a substitution path, and at the start and in the middle of a value is kept (rs.hocon trimmed a trailing NEL with `str::trim_end`). `wp11`–`wp16` pin one code point per other class of the set, each in the same six positions on five lines (the end of a key and of a value, between two lists, around a substitution path, inside a value, between two objects): `wp11` U+00A0 (no-break, which Java's `isWhitespace` leaves out and Lightbend adds back), `wp12` U+3000 (Zs), `wp13` U+2028 (Zl, not a newline), `wp14` U+001C (C0 separator), `wp15` U+FEFF (mid-document), `wp16` CR (not a newline; a line whose value ends in CR ends in CR LF). The `.conf` files hold the raw characters — edit them with a script, not an editor |
| `rv001`–`rv173` | `resolution-model/` | [resolution-model.md](resolution-model.md) (#67 / #125–#128 window) — merge stacks (§2), look-back views (§4), restricted lookup (§3), memo (§5), the cycle rule (§6, E23 rule 1), the limits after a cycle break (§10.3) and the size of a value (§10.4). 154 Lightbend-aligned under 1.4.10 (123 json, 31 `.error`: `rv001`–`rv112`, `rv117`, `rv118`, `rv123`–`rv130`, `rv132`–`rv139`, `rv141`, `rv143`–`rv146`, `rv148`, `rv150`–`rv153`, `rv156`–`rv162`, `rv164`–`rv169`, `rv171`), 19 E23 / o3co (`rv113`–`rv116`, `rv119`–`rv122`, `rv131`, `rv140`, `rv142`, `rv147`, `rv149`, `rv154`, `rv155`, `rv163`, `rv170`, `rv172`, `rv173`, each with an `.expectation.md`). In `HERMETIC_NO_ENV_GROUPS`. See "Resolution-model fixtures" above |

### Sibling include-target files

Some fixtures use `include "<sibling>.conf"` directives that load a sibling
`.conf` in the same group directory. The sibling target files are named
`<base>-inner.conf` (e.g. `ir05-inner.conf`, `ir09-inner.conf`) and are NOT
standalone fixtures — they are not listed in `SUCCESS_CONFS` /
`SIDECAR_ERROR_CONFS` and no `*-expected.json` is generated for them. Per-impl
test runners that iterate a fixture directory directly (rather than reading
the canonical `_CONFS` arrays from `GenerateExpected.java`) MUST skip
`*-inner.conf` files.

Future clusters should use a new prefix and group directory, and add their
error fixtures to `SIDECAR_ERROR_CONFS`.
