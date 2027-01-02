# Extra-Spec Conventions

Cross-implementation behaviors **not enumerated by the [Lightbend HOCON spec](https://github.com/lightbend/config/blob/main/HOCON.md)** but agreed across the four implementations:

- [o3co/ts.hocon](https://github.com/o3co/ts.hocon)
- [o3co/rs.hocon](https://github.com/o3co/rs.hocon)
- [o3co/go.hocon](https://github.com/o3co/go.hocon)
- [o3co/py.hocon](https://github.com/o3co/py.hocon)

## Role of this file

The HOCON spec (`refs/lightbend-config/HOCON.md`) defines a finite set of normative behaviors. This file captures *behaviors that fall outside the spec's explicit scope* but that the four implementations have nevertheless aligned on. Typical sources:

- **Implicit-by-absence**: the spec enumerates a set (e.g. whitespace characters) without saying anything about non-members. The non-membership has observable consequences in some impls (typically when a stdlib helper is broader than the spec's enumeration).
- **Cross-impl conventions agreed by project policy** that go beyond what HOCON.md requires (e.g. API shape, error message format, error-recovery behavior).

Items here use an **E-prefix** namespace (`E1`, `E2`, …) to keep them clearly distinct from canonical spec items (`S1.1`, `S6.5`, etc.) tracked in [`spec-checklist.md`](spec-checklist.md). E-items do **not** count toward the compliance-matrix denominator; they are a separate axis of cross-impl convergence.

## Status legend

Same glyphs as `spec-checklist.md`:

| Glyph | Meaning |
| --- | --- |
| ✅ | Test exists and passes |
| ⚠️ | Test exists, partial pass / known-incorrect-but-pinned |
| ❌ | Test exists and fails (or known violation) |
| 🤷 | No test — implementation claim only, unverified |

## Items

### E1 — NEL (U+0085) is ordinary char in unquoted strings (not whitespace, not newline)

**Source**: implicit-by-absence. HOCON.md §Whitespace (L165–184) enumerates the whitespace set but does not list U+0085 (NEL). The "newline" definition at L182–184 restricts newline to U+000A specifically. Therefore NEL is a non-whitespace, non-newline character — it falls into ordinary unquoted-string content per S8.8 ("control characters not in the forbidden set are allowed").

**Why an E-item rather than an S-item**: the spec asserts what *is* in HOCON_WS, not what is *not* in HOCON_WS. Treating "X is not in HOCON_WS" as a canonical spec item would force a row for every Unicode codepoint not enumerated — infeasible and not the spec's intent. NEL is called out separately because **Go's `unicode.IsSpace()` and Rust's `char::is_whitespace()` both include NEL**, making it a real footgun for stdlib-using implementations. ECMAScript regex `\s` does **not** include NEL — enumerated over the whole codepoint space on 2026-07-31, `\s` is the Unicode `White_Space` property minus U+0085 plus U+FEFF, so a JS implementation reaching for `\s` gets the right answer here for the wrong reason and the wrong answer for U+FEFF. (An earlier revision of this line claimed the opposite.)

| Impl | Status | Test | Notes |
|---|---|---|---|
| ts.hocon | ✅ | `tests/xx-groups.test.ts` (`whitespace-predicate/` wp01–wp10) | Hardcoded whitespace set; JS regex `\s` is not used. NEL has always been an ordinary char. |
| rs.hocon | ✅ | `tests/conformance_whitespace_predicate.rs` (wp01–wp10) | Since v1.15.0 ([rs.hocon#214](https://github.com/o3co/rs.hocon/pull/214)). Before it, the unquoted-string run was cut with `str::trim_end()`, which strips Unicode `White_Space` and so a trailing NEL: `a = x<NEL>` gave `"x"`, `a<NEL> = 1` the key `a`, `[<NEL>]` `[""]` (xx.hocon#168). |
| go.hocon | ✅ | `internal/lexer/lexer_test.go` (`TestSpecS8_8_NELAllowedInUnquoted`) | Reached convergence on 2026-05-15 via [#78](https://github.com/o3co/go.hocon/pull/78); `isUnquotedForbidden` was previously routed through `unicode.IsSpace()` and silently treated NEL as whitespace. The S6 work replaced that with the spec-faithful `isHoconWhitespace()` predicate. |
| py.hocon | ✅ | `tests/conformance/test_conformance.py` (`whitespace-predicate/` wp01–wp10) | Hardcoded set in `_is_hocon_whitespace` (`src/hocon/_internal/lexer/lexer.py`); Python `str.isspace()`, which includes NEL, is not used. |

**Fixtures**: `testdata/hocon/whitespace-predicate/` wp01–wp10 pin NEL in every position (Lightbend-generated; xx.hocon#168), and resolution-model.md §1.3 gives the whole whitespace set.

### E2 — Numeric-key array conversion: leading-zero key forms rejected (`"00"` ≠ `"0"`)

**Source**: implicit-by-absence + cross-impl convention. HOCON.md §Conversion of numerically-indexed objects to arrays (L1184–L1219) requires conversion of objects whose keys "parse as positive integers" but does not specify whether `"00"` and `"0"` are the same key (they parse to the same `int` in every common stdlib parser). Lightbend's reference impl uses `Integer.parseInt(key, 10)` and `HashMap<Integer, ConfigValue>`, so `"00"` and `"0"` collide at the HashMap level — the surviving value depends on object key iteration order, which Java does not guarantee.

**o3co convention**: each integer N is canonicalised to exactly one textual form (`Integer.toString(N)`). Keys with leading zeros (`"00"`, `"01"`, `"007"`) are pre-filtered out by the regex `^(0|[1-9][0-9]*)$` before integer parsing. This guarantees deterministic conversion across the four impls and avoids the Lightbend collision race.

**Why an E-item rather than an S-item**: the spec is silent on whether `"00"` is a "valid" integer key. We are tightening — Lightbend accepts the form, we reject it.

| Impl | Status | Test | Notes |
| --- | --- | --- | --- |
| ts.hocon | ✅ | `tests/s15-numeric-obj-array.test.ts` (na08: `getList` → `["b"]`) | Pre-filter regex applied in `numericObjectToArray` helper before `parseInt`. |
| rs.hocon | ✅ | `tests/s15_fixtures.rs` (`na08_leading_zero_rejected_only_canonical_zero_eligible`) | Pre-filter applied in `numeric_object_to_array` helper before `from_str`. |
| go.hocon | ✅ | `numeric_array_test.go` (`TestS15_Fixture_na08_LeadingZeroRejected`) | Pre-filter applied in `numericObjectToArray` helper before `strconv.ParseInt`. |
| py.hocon | 🤷 | (no accessor-level test — na08 is loaded only as a parse-tree conformance fixture) | Pre-filter regex `_CANONICAL_INT` applied in `numeric_object_to_array` (`src/hocon/numeric_array.py`) before `int()`. |

**Fixture**: `testdata/hocon/numeric-obj-array/na08-leading-zero.conf` + sibling `expected/.../na08-leading-zero.divergence.md` (records Lightbend's non-deterministic `["a"]`-or-`["b"]` behaviour).

### E3 — Numeric-key array conversion: leading `+` key forms rejected (`"+1"` ≠ `"1"`)

**Source**: implicit-by-absence + cross-impl convention. Same spec section as E2. Lightbend's `Integer.parseInt("+1", 10)` returns 1, so Lightbend treats `"+1"` and `"1"` as the same integer key. JS `Number.parseInt("+1", 10)`, Rust `i32::from_str("+1")`, and Go `strconv.ParseInt("+1", 10, 32)` all also accept the leading `+` — relying on the native parser to reject this form would silently break canonical-text guarantee.

**o3co convention**: same canonicalisation as E2. The pre-filter regex `^(0|[1-9][0-9]*)$` rejects any leading sign character. `"+1"` is ineligible; only `"1"` is.

**Why an E-item rather than an S-item**: the spec is silent on this form. We are tightening — Lightbend accepts the form (and produces a deterministic, but non-canonical, result), we reject it.

| Impl | Status | Test | Notes |
| --- | --- | --- | --- |
| ts.hocon | ✅ | `tests/s15-numeric-obj-array.test.ts` (na10a: `getList` → `["b"]`) | Same pre-filter as E2. |
| rs.hocon | ✅ | `tests/s15_fixtures.rs` (`na10a_plus_sign_rejected`) | Same pre-filter as E2. |
| go.hocon | ✅ | `numeric_array_test.go` (`TestS15_Fixture_na10a_PlusSignRejected`) | Same pre-filter as E2. |
| py.hocon | 🤷 | (no accessor-level test — na10a is loaded only as a parse-tree conformance fixture) | Same pre-filter as E2. |

**Fixture**: `testdata/hocon/numeric-obj-array/na10a-plus-sign.conf` + sibling `expected/.../na10a-plus-sign.divergence.md`.

### E4 — Numeric-key array conversion: leading `-` key forms rejected, including `"-0"` (`"-0"` ≠ `"0"`)

**Source**: implicit-by-absence + cross-impl convention. Same spec section as E2. Lightbend's `Integer.parseInt("-0", 10)` returns 0; the negative-filter `if (i < 0) continue;` does NOT skip `-0` because the parsed int is 0, not less than 0. So `"-0"` and `"0"` collide at the HashMap level the same way as E2 (`"00"` ↔ `"0"`).

**o3co convention**: same canonicalisation as E2. The pre-filter regex `^(0|[1-9][0-9]*)$` rejects any leading sign character — for negatives, this is the *only* mechanism (no separate post-parse `i < 0` filter is needed since the regex already excludes `-`).

**Why an E-item rather than an S-item**: the spec says "positive integers" but does not specify the textual form for zero or for negatives. We are tightening uniformly — leading `-` is rejected for *any* value, not just `< 0`.

| Impl | Status | Test | Notes |
| --- | --- | --- | --- |
| ts.hocon | ✅ | `tests/s15-numeric-obj-array.test.ts` (na10b: `getList` → `["b"]`) | Same pre-filter as E2/E3. |
| rs.hocon | ✅ | `tests/s15_fixtures.rs` (`na10b_minus_zero_rejected`) | Same pre-filter as E2/E3. |
| go.hocon | ✅ | `numeric_array_test.go` (`TestS15_Fixture_na10b_MinusZeroRejected`) | Same pre-filter as E2/E3. |
| py.hocon | 🤷 | (no accessor-level test — na10b is loaded only as a parse-tree conformance fixture) | Same pre-filter as E2/E3. |

**Fixture**: `testdata/hocon/numeric-obj-array/na10b-minus-zero.conf` + sibling `expected/.../na10b-minus-zero.divergence.md` (records Lightbend's non-deterministic `["a"]`-or-`["b"]` behaviour, identical mechanism to E2's na08).

<a id="e5"></a>

### E5 — Trailing scalar after object in concat is a type error (not silently discarded)

**Source**: cross-impl convention. HOCON.md §Value concatenation (L373) requires: "it is invalid for arrays or objects to appear in a string value concatenation." Lightbend 1.4.3 violates this: given `a = { b: 1 } x`, the parser silently accepts the input, the object wins, and the trailing unquoted scalar `x` is discarded → `a = {"b": 1}`. No error is raised. This was discovered empirically during Phase 6 #3b xx.hocon fixture generation (cluster 3b) — Lightbend's generator did NOT throw on the `ce05-object-plus-scalar.conf` fixture, contradicting the spec.

**o3co convention**: each of the four implementations (ts.hocon / rs.hocon / go.hocon / py.hocon) MUST raise a type error (`ResolveError` or per-impl resolver-layer equivalent) for `{object} scalar` concatenation. The error fires in the pairwise-fold `joinPair` helper introduced by Phase 6 #2 (S15 work). The same rule extends to `[array] scalar`, `scalar {object}`, `scalar [array]` (covered by ce03–ce06 in the `concat-errors/` fixture group); up to Lightbend 1.4.9 the asymmetry — where Lightbend errored on some but not others — was documented in `fixture-conventions.md` "Lightbend quirks" (resolved in 1.4.10, see the update below).

**Update 2026-11-28 (oracle 1.4.10):** Lightbend 1.4.10 rejects this concatenation too (lightbend/config#862, by lejmr). `a = { b: 1 } x` is a `WrongType` error, and so are text after an array and text joined to an object or array after resolution (`x = s` / `a = [1] ${x}`). **E5 is no longer a divergence from Lightbend.** The convention is unchanged, and ce05 now has a Lightbend-generated `.error` sidecar like ce01–ce04.

**Why an E-item rather than an S-item** (as written when Lightbend accepted it): HOCON.md L373 is unambiguous, but Lightbend's reference implementation did not enforce it for this specific cell before 1.4.10. Tracking this as an E-item makes the deliberate Lightbend divergence explicit (parallel to the strict-spec posture for S8.6 cluster 3c and S12.5 cluster 3e). The S10.13 row in `compliance-matrix.md` already represents the canonical spec rule; E5 documents the specific Lightbend divergence in narrative form so implementers know what they are tightening beyond Lightbend.

| Impl | Status | Test | Notes |
| --- | --- | --- | --- |
| ts.hocon | ✅ | `concat-errors/ce05-object-plus-scalar.conf` loaded by `tests/concat-errors.test.ts`, gated on the `.error` sidecar: skipped up to the 1.4.9 oracle, run since the 1.4.10 sidecar; the rejection itself is pinned by `tests/resolver.test.ts` (C1, object literal + unquoted scalar) | Flipped ✅ via [ts.hocon#101](https://github.com/o3co/ts.hocon/pull/101) (Phase 6 #3b); impl rejects via `joinPair` type-mismatch branch |
| rs.hocon | ✅ | `concat-errors/ce05-object-plus-scalar.conf` loaded by `tests/concat_errors_test.rs`; the sidecar now takes precedence, so ce05 in `KNOWN_LIGHTBEND_QUIRKS` is redundant | Flipped ✅ via [rs.hocon#89](https://github.com/o3co/rs.hocon/pull/89) (Phase 6 #3b); `join_pair` discriminator on the catch-all arm returns `Err(ResolveError::concat_type_mismatch(...))` when either side is `HoconValue::Object(_)` before string-concat |
| go.hocon | ✅ | `concat-errors/ce05-object-plus-scalar.conf` loaded by `internal/resolver/concat_errors_test.go`, driven by sidecar presence: skipped up to the 1.4.9 oracle, run (`must-error`) since the 1.4.10 sidecar; the rejection itself is pinned by the `TestSpecS10_13_ObjectPlusScalarErrors` unit test | Flipped ✅ via [go.hocon#87](https://github.com/o3co/go.hocon/pull/87) (Phase 6 #3b, BREAKING); `joinPair` `default:` case rewritten to discriminate object operands before falling through to `concatStrings` |
| py.hocon | ✅ | `concat-errors/ce05-object-plus-scalar.conf` loaded by `tests/conformance/test_error_fixtures.py`; the sidecar and `_IMPL_OVERRIDE_ERRORS` name the same fixture, so the override entry is redundant | Rejected as a concat type mismatch in the resolver, as in the siblings. |

**Fixture**: `testdata/hocon/concat-errors/ce05-object-plus-scalar.conf`, with `expected/hocon/concat-errors/ce05-object-plus-scalar.error` since the 1.4.10 oracle. Up to 1.4.9 it had no sidecar (Lightbend silently accepted it): rs and py asserted the error through a per-impl override list, which they can now drop, and the ts and go fixture runners skipped it (each pins the rejection in a unit test); the sidecar now turns those runners on for ce05.

<a id="e6"></a>

### E6 — `${X[]}` config-defined wins, `[]` suffix is a no-op when X is a config key

**Source**: implicit-by-absence + cross-impl convention + Lightbend 1.4.6 reference alignment. HOCON.md §Environment variable list expansion (L902–L920) introduces the `${X[]}` syntax for "expanding an environment variable into a list of values". The spec says the syntax is "only supported for environment variables and not system properties or path expressions", but does not specify the behaviour when `X` is *also* defined as a config key — in the same source OR cross-source via include scope. Two plausible readings:

- **(a) Config wins, suffix is no-op** — `${X[]}` resolves to whatever `X` is bound to in config (string, list, etc.); the env vars `X_0`, `X_1`, ... are ignored.
- **(b) Error** — `[]` on a non-env-var path is unsupported syntax; should error.

**o3co convention**: reading (a). When `NAME` resolves to a config value **anywhere reachable via the standard substitution lookup path** — prefixed lookup against the merged config tree, plus original-path fallback per [S14c.2](spec-checklist.md) when the substitution originates from an included file — the `[]` suffix is stripped and the resolution returns the config value. Env vars `NAME_0`, `NAME_1`, ... are not consulted. This matches both the principle "config provided by the user always wins" that runs through HOCON (e.g. the `${?...}` optional-substitution semantics) and Lightbend 1.4.6's `ResolveSource.java::lookupSubst` which calls `expandEnvVarList` only when prefixed AND unprefixed config lookups both miss.

**Cross-source applicability**: when `${X[]}` appears in an included file and `X` is defined in the including (parent) file at a path reachable via prefix-stripped lookup, the config wins. Example: `outer { include "inner.conf" }`, `inner.conf: y = ${X[]}`, `outer.conf: X = ["root-val"]` → `outer.y = ["root-val"]` (the env-var-list branch is NOT consulted even when no env vars are set). Pinned by [`ev12c-include-config-defined-wins`](../testdata/hocon/env-var-list/ev12c-include-config-defined-wins.conf).

**Why an E-item rather than an S-item**: the spec text is silent on the config-key conflict case (same-source or cross-source). We are establishing a convention aligned with Lightbend 1.4.6's reference behavior to keep the four impls aligned and make user expectations predictable; tightening to reading (b) is a defensible alternative that the spec also allows.

| Impl | Status | Test | Notes |
| --- | --- | --- | --- |
| ts.hocon | ✅ same-source + cross-source | `tests/env-var-list.test.ts` (ev05, loaded in [ts.hocon#100](https://github.com/o3co/ts.hocon/pull/100); ev12c) | Resolver checks config presence before delegating to `resolveEnvList`; matches `${X}` same-source precedence. Cross-source (`${X[]}` in included file with X at root) uses the S14c.2 original-path config fallback, shipped in v1.5.3 for [xx.hocon#22](https://github.com/o3co/xx.hocon/issues/22) C4 (closed 2026-05-25). |
| rs.hocon | ✅ same-source + cross-source | `tests/env_var_list_test.rs` (ev05) loaded in [rs.hocon#88](https://github.com/o3co/rs.hocon/pull/88); cross-source pinned by `lightbend_test03_includes_with_substitution_fallback` + ev12c sync | Config lookup wins; `resolve_env_list` consulted only when path is not config-defined in either prefixed or original-path scope. S14c.2 original-path fallback shipped in [rs.hocon#44](https://github.com/o3co/rs.hocon/pull/44). |
| go.hocon | ✅ same-source + cross-source | `s13c_env_var_list_test.go` (ev05, loaded in [go.hocon#86](https://github.com/o3co/go.hocon/pull/86); ev12c) + `internal/resolver/resolver_test.go` (`TestResolver_IncludeRelativizeListSuffixFallbackToParent`) | The `${X[]}` branch runs only after both the prefixed and the original-path (S14c.2) config lookups miss — the branch reorder shipped in v1.5.3 for [xx.hocon#22](https://github.com/o3co/xx.hocon/issues/22) C2 (closed 2026-05-25). |
| py.hocon | ✅ same-source + cross-source | `tests/conformance/test_conformance.py` (ev05, ev12c) | The S14c.2 original-path config fallback runs before `_resolve_env_list` (`src/hocon/_internal/resolver/substitution_resolver.py`). |

**Fixtures**:

- Same-source: [`ev05-config-defined-wins.conf`](../testdata/hocon/env-var-list/ev05-config-defined-wins.conf) + expected. Generator pre-expansion uses `EnvVarListExpander.isDefinedInConfig` to detect the config-defined case before falling through to env-var lookup.
- Cross-source: [`ev12c-include-config-defined-wins.conf`](../testdata/hocon/env-var-list/ev12c-include-config-defined-wins.conf) (outer) + [`ev12c-inner.conf`](../testdata/hocon/env-var-list/ev12c-inner.conf) + expected. NO `.env` sidecar — routes through native Lightbend 1.4.6 (the EnvVarListExpander per-file pre-expansion cannot model cross-source config-key awareness). See [`fixture-conventions.md`](fixture-conventions.md) hybrid-mode note.

<a id="e7"></a>

### E7 — Whitespace between path expression and `[]` is allowed in `${X []}` / `${?X []}`

**Source**: implicit-by-absence + cross-impl convention. HOCON.md L902–L920 introduces `${X[]}` without specifying tokenizer behaviour for whitespace between the path expression and the `[]` suffix. Substitution body tokenization (HOCON.md L1410–L1450) generally allows whitespace inside `${...}` body (e.g. `${ X }` is equivalent to `${X}`), so allowing `${X []}` matches that general permissiveness. Per-impl tokenizers can each decide independently, but uniform handling avoids cross-impl friction.

**o3co convention**: any number (including zero) of ASCII horizontal whitespace characters (`0x20` SPACE or `0x09` TAB) between the path expression and `[]` is accepted and treated identically to no-whitespace. The substitution body up to and including the `[]` is a single token sequence at the tokenizer level. Other Unicode horizontal whitespace (NBSP, etc.) is out of scope for this convention.

**Why an E-item rather than an S-item**: HOCON.md does not enumerate this tokenizer cell. We are not tightening or loosening — we are picking the lenient side of an unspecified degree of freedom.

| Impl | Status | Test | Notes |
| --- | --- | --- | --- |
| ts.hocon | ✅ | `tests/env-var-list.test.ts` (ev09) + `tests/lexer.test.ts` (NBSP/CR rejection regressions) — [ts.hocon#100](https://github.com/o3co/ts.hocon/pull/100) | Tokenizer accumulates pending whitespace; at `[` arm validates ASCII space/tab only (I2 multi-agent-review fix). Other Unicode whitespace (NBSP, CR, Zs) errors with `HOCON extra-spec E7`. |
| rs.hocon | ✅ | `tests/env_var_list_test.rs` (ev09) + `tests/lexer_test.rs` (NBSP/CR rejection regressions) — [rs.hocon#88](https://github.com/o3co/rs.hocon/pull/88) | Same: `pending_ws` allow-list restricted to `0x20`/`0x09` (I2 fix). |
| go.hocon | ✅ | `s13c_env_var_list_test.go` (ev09) + `internal/lexer/lexer_test.go` sub-tests — [go.hocon#86](https://github.com/o3co/go.hocon/pull/86) | Same: ASCII strict check on `pendingWs` at `[` arm (I2 fix). |
| py.hocon | ✅ | `tests/conformance/test_conformance.py` (ev09) | Same ASCII-only check at the `[` arm (`src/hocon/_internal/lexer/lexer.py`, error text `HOCON extra-spec E7`). Unlike ts/rs, the NBSP/CR rejection has no dedicated regression test. |

**Fixture**: `testdata/hocon/env-var-list/ev09-whitespace-before-suffix.conf` + `expected/hocon/env-var-list/ev09-whitespace-before-suffix-expected.json`. Generator regex permits `[ \t]*` (ASCII space or tab) between path expression and `[]`.

<a id="e8"></a>

### E8 — Leading `-` / digit handling: strict at value-start, pragmatic at concat-continuation (aligned with Lightbend)

**Update 2026-11-28 (oracle 1.4.10):** in Lightbend 1.4.10 a `-` still starts number-lexing (step 1 is unchanged), but a run that begins with `-.` no longer converts to a number (lightbend/config#861, "Read -.33 like .33"). Step 3's conversion fails, so the run stays text: `-.5` and `-.5e3` are strings. `-.5e+3` is a parse error, because once the run is not a number its `+` is outside a number (step 4). `a = [1]` / `a += -.5` gives `[1, "-.5"]`. The convention below (step 3, step 4, the behaviour table and the fixture lists) is amended to 1.4.10; the eligibility rule is unchanged. The four implementations still follow 1.4.9, so their status is ⏳ until their lexer PRs land. Tracked in [#140](https://github.com/o3co/xx.hocon/issues/140) (BREAKING; one PR per implementation). The fixtures `us59` (now `.error`) and `us63` (now `"-.5"`) follow 1.4.10.

**Source**: cross-impl convention, aligned with the spec-author reference implementation (Lightbend 1.4.3). HOCON.md §Unquoted strings L270-276 states:

> An unquoted string may not *begin* with the digits 0-9 or with a hyphen (`-`, 0x002D) because those are valid characters to begin a JSON number. The initial number character, plus any valid-in-JSON number characters that follow it, must be parsed as a number value.

**Reading of L270-276 "begin"**: read as *value-position begin* (the first component of a concatenation), not as *token-begin at any lexer position*. Justifications:

1. **Reference-implementation disambiguation rule**: Lightbend at value-start enters number-lex for any digit **or any `-`** (its `firstNumberChars` is `0123456789-`), whatever follows the `-`. The run it consumes is then parsed as a Java number; when that fails and the run holds no reserved character, the run falls back to unquoted text and concatenates with what follows. So `-foo` and a lone `-` still come out as the strings `"-foo"` / `"-"` (the run `-` does not parse), while `-1` and `-0.5` are numbers (measured on 1.4.6, 2026-10-16; this corrects the earlier reading that `-` needed a following digit). A run that starts with `-.` is the exception: up to 1.4.9 it converted (`-.5` was -0.5, `-.5e+3` was -500), and since 1.4.10 it does not (`-.5` is `"-.5"`, `-.5e+3` is an error; see the update note).
2. **Concatenation continuation**: when a value-token (`${...}`, `"..."`, a prior unquoted run, etc.) has already been emitted, the next unquoted run is a *continuation of the same value*, not the *begin* of a new unquoted string. L270's "begin" applies to the start of a value-position unquoted run, not to every lexer offset within a concatenation.
3. **Reference-implementation authority**: HOCON.md and Lightbend's reference implementation are maintained by the same project. Where xx.hocon's prior strict reading and Lightbend's pragmatic reading both derive from the spec text, we adopt the reference-implementation reading.

**o3co convention**: each of the four implementations (ts.hocon / rs.hocon / go.hocon / py.hocon) MUST implement the following behavior, which matches Lightbend 1.4.3 empirically, and Lightbend 1.4.10 for runs starting `-.` (probe matrix at [`generate/src/main/java/ProbeIssue31.java`](../generate/src/main/java/ProbeIssue31.java), groups A–F):

| Position | Leading character | Behavior |
| --- | --- | --- |
| **value-start** | digit `0-9` | greedy number-lex via Java numeric semantics: `Long.parseLong` first, `Double.parseDouble` second; fall back to unquoted text on parse failure. An integer-form literal beyond the implementation's integer range is not settled by this row: see [#99](https://github.com/o3co/xx.hocon/issues/99) and E19 (Lightbend itself reads it as a string — note under step 3). `01` → `1` (number, not `"01"` string). |
| **value-start** | `-` (any following character) | greedy number-lex as above (e.g. `-1`, `-0.5`, `-1.`, `-1.5e+3`). |
| **value-start** | `-` whose run does not parse (`-foo`, lone `-`, `-.`, and any run starting `-.`: `-.5`, `-.5e3`) | the run falls back to unquoted text and concatenates with what follows (`"-foo"`, `"-"`, `"-."`, `"-.5"`, `"-.5e3"`). If the run contains `+` it is an error instead (step 4: `-.5e+3`). |
| **value-start** | `+` | **reject** — HOCON `+=` operator reservation, distinct from number-lex. |
| **concat-continuation** (after `${...}`, `"..."`, prior unquoted, etc.) | any unquoted-permissible character except `+` | continue the unquoted run; no number-lex attempted. `${a}-bar` → `"foo-bar"`. Characters that would terminate an unquoted token (`}`, `]`, `,`, `=`, `:`, whitespace, comment markers, etc.) still terminate it as usual. |
| **concat-continuation** | `+` | **reject** (same operator-reservation reason as value-start). |

**Notes on characters not listed above**: characters outside L270's `0-9` / `-` / `+` set (e.g. `.`, `_`, letters) follow the spec's normal unquoted-string rules in both positions. Example: `a = .5` → `".5"` (string, since `.` is not in L270's disallow list); `${a}.bar` → `"foo.bar"` (concat-continuation extends with `.bar`).

**Value-start number-lex algorithm** (informative; matches Lightbend `Tokenizer.pullNumber`):

1. **Eligibility**: attempt number-lex if the first character is `0-9` or `-` (any following character). `+` is rejected up front (operator reservation).
2. **Greedy consume**: consume the maximal run of characters in the class `[0-9.eE+-]` (Lightbend's `pullNumber` character set; adopted for compatibility).
3. **Parse**: a run that starts with `-.` fails conversion (JSON requires a digit before the decimal point, so `-.5` is treated like `.5`; Lightbend 1.4.10, lightbend/config#861). Otherwise try `Long.parseLong` first, then `Double.parseDouble`, on the consumed run. On success, emit a number token. *Lightbend-only note (not a requirement):* Lightbend parses an integer-form run (no `.` / `e` / `E`) with `Long.parseLong` only, so an integer beyond `long` falls back to unquoted text and comes back as a **string** (measured on 1.4.6, unchanged on 1.4.10: `9223372036854775808`, a 409-digit integer). `9223372036854775808.0` is a NUMBER: since 1.4.10 (lightbend/config#860) it keeps its double value (`9.223372036854776E18`); up to 1.4.9 it was clamped to `Long.MAX_VALUE`. Duration and byte-size saturation (E21) is unchanged on 1.4.10. The o3co behaviour for integers beyond the implementation's range is E19 (beyond the double range: error) and [#99](https://github.com/o3co/xx.hocon/issues/99) (between int64 and the double range: undecided).
4. **Parse-failure handling, and the `+` rule**: `+` is a forbidden character in unquoted text ([S8.1](spec-checklist.md), HOCON.md L245), so outside quotes a `+` is accepted in exactly two places: as part of a consumed run that parses as a number in step 3 (in practice the exponent sign right after `e` / `E`, e.g. `1e+5`, `1.e+5`, `-1.5e+3`), and as the `+` of the `+=` operator. **Any other `+` outside quotes is a parse error**, in value and key position alike:
    - If the consumed run contains `+` and step 3 fails, emit a reserved-character error — do *not* fall back to unquoted text. `us15` `a = 1e+x` (consumes `1e+x`), `a = 1+2`, `a = 1.2.3+build`, `a = 1e+5.5`, `a = 1e+5e5`, `a = 1e+5-` all error, and so does `a = -.5e+3` (us59), whose run starts with `-.` and so never converts.
    - A `+` outside any number run is a reserved-character error: a leading `+` (`a = +1`, rejected by step 1), and a `+` after an unquoted run (`a = abc+1`, `a = 1x+2`, `a = x1e+5`, `a = .5e+3` — `.` is not number-lex eligible), and in a key (`a+b = 1`, `a.1e+5 = 1`).
    - If the consumed run contains no `+` and step 3 fails, emit the consumed characters as the start of an unquoted run and continue lexing in the unquoted state (matches `a = 1.2.3` → unquoted `"1.2.3"`, `a = 1e-x` → `"1e-x"`, `a = 1e-5e5` → `"1e-5e5"`).
    - A run that parses as a number may be followed by unquoted text; the two concatenate as usual (`a = 1e+5ms` → `"1e+5ms"`, `a = 1e+5 ms` → `"1e+5 ms"`, `1e+5x = 1` → key `"1e+5x"`). The `+` is legal here because it sits inside the valid number run.

The side effect: a `+` that is not inside a valid number run is always an error, whether it is caught by eligibility (step 1), by parse-failure handling, or by the unquoted lexer. The same `+` rejection applies in concat-continuation position per the behavior table.

**History**: E8 was originally added 2026-05-17 with a strict reading — leading `-` always errored when no digit followed, and `01` lexed as `number(0) + unquoted("1")` → `"01"` string. External issue [#31](https://github.com/o3co/xx.hocon/issues/31) (2026-05-20, reported by @cgordon) surfaced the `b = ${a}-bar` case, which the strict reading rejected by extending the same `-` rule into concat-continuation positions. Investigation (recorded in the issue reply and the probe matrix) determined this is a spec-interpretation difference, not a Lightbend divergence to preserve. E8 was rewritten 2026-05-20 to adopt the reference-implementation reading; us02/us03/us13 fixtures moved from per-impl error overrides to `SUCCESS_CONFS` with `-expected.json`.

**Why an E-item rather than (just) an S-item**: HOCON.md L270-276 is the canonical spec rule (S8.6 in [`spec-checklist.md`](spec-checklist.md)). E8 records (a) the project's chosen reading of "begin" (value-position vs token-position), (b) the concat-continuation handling rule which HOCON.md does not explicitly enumerate, and (c) the `+` exception (HOCON operator reservation, not number-lex). The S8.6 matrix row will flip ❌→✅ as each impl PR merges this amendment.

| Impl | Status | Test | Notes |
| --- | --- | --- | --- |
| ts.hocon | ✅ | `tests/s8-unquoted-starts.test.ts`: every `unquoted-starts` fixture us01–us67 (a mix of success and error fixtures: us15 and the `+` errors among us31–us59, alongside valid exponent forms such as us35 `1e+5` and us53 `1.e+5`) | [ts.hocon#213](https://github.com/o3co/ts.hocon/pull/213): `+` outside quotes only as an exponent sign inside a number run (S8.1 + step 4), in value and key position; a leading `-` always enters number-lex. Before it, `us15` (`a = 1e+x`) and `abc+1` / `1x+2` were accepted as strings. The 1.4.10 `-.` change ([#140](https://github.com/o3co/xx.hocon/issues/140); us59, us63) is in since v1.15.0 ([ts.hocon#243](https://github.com/o3co/ts.hocon/pull/243)). |
| rs.hocon | ✅ | `tests/s8_unquoted_starts.rs`: us01–us67 walked from the fixture directory and checked against the sidecars | [rs.hocon#189](https://github.com/o3co/rs.hocon/pull/189): the same rule; `1+= 2` and `1e+5+= 2` are errors as in Lightbend. Before it, `us15` was pinned by a known-gap tripwire. The 1.4.10 `-.` change ([#140](https://github.com/o3co/xx.hocon/issues/140); us59, us63) is in since v1.15.0 ([rs.hocon#207](https://github.com/o3co/rs.hocon/pull/207)). |
| go.hocon | ✅ | `s8_unquoted_starts_test.go` and the units-default harness: us01–us67 | [go.hocon#208](https://github.com/o3co/go.hocon/pull/208): `readNumber` follows Lightbend's pullNumber (greedy `[0-9.eE+-]` run, Java number grammar) and the `-` dispatch. Before it, go accepted `1e+5.5` / `1e+5.2` / `1e+5e5` / `1e+5-` and read `1.` / `1.e5` / `-1.` / `-.5` as strings (us49–us53, us60–us63). The 1.4.10 `-.` change ([#140](https://github.com/o3co/xx.hocon/issues/140); us59, us63) is in since v1.15.0 ([go.hocon#230](https://github.com/o3co/go.hocon/pull/230)). |
| py.hocon | ✅ | `tests/conformance/test_conformance.py` and `tests/conformance/test_error_fixtures.py`: us01–us67, no xfail | [py.hocon#51](https://github.com/o3co/py.hocon/pull/51): the same rule; also `-.5e+3`, ASCII-only digits, and a backtracking-safe number regex. Before it, `us15` was a strict xfail. The 1.4.10 `-.` change ([#140](https://github.com/o3co/xx.hocon/issues/140); us59, us63) is in since v1.15.0 ([py.hocon#71](https://github.com/o3co/py.hocon/pull/71)). |

**Fixtures**:

- **Existing (move to `SUCCESS_CONFS`)**: `testdata/hocon/unquoted-starts/us02-hyphen-no-digit.conf` → `{"a":"-foo"}`, `us03-hyphen-alone.conf` → `{"a":"-"}`, `us13-leading-zero.conf` → `{"a":1}`. All gain `-expected.json` sidecars reflecting Lightbend output.
- **New (concat-continuation, added in this amendment as `us17`–`us30`)**: cases from probe groups A/B/D/E — `${a}-bar`, `${a}-`, `${a}--bar`, `${a}-1`, `${a}1bar`, `${a}.bar`, `${a}_bar`, `"foo"-bar`, `"foo".bar`, `"foo"1bar`, `${a}-${a}`, `${a}-${b}`, `foo-${a}`, `"foo"-${a}`. All in `SUCCESS_CONFS` with `-expected.json` matching Lightbend output.
- **`+` rejection (unchanged)**: any `+` in a value position outside `+=` (e.g. probe cases A8 `${a}+bar`, F5 `a = +foo`) remains an error; new error fixtures may be added if not already covered by existing `+=`-related tests.
- **Unquoted `+` (step 4), added as `us31`–`us59`** — expected outputs generated by Lightbend 1.4.6 (regenerated on 1.4.10, which changes only us59):
  - Errors (`.error` sidecars, `SIDECAR_ERROR_CONFS`; `us15` `1e+x` predates them): value position `us31` `1+2`, `us32` `1.2.3+build`, `us33` `1.0.0+abc`, `us34` `+1`, `us36` `1x+2`, `us37` `abc+1`, `us38` `abc+`, `us39` `a+b`, `us47` `x1e+5`, `us48` `.5e+3`, `us49` `1e+5.5`, `us50` `1e+5.2`, `us51` `1e+5e5`, `us52` `1e+5-`, `us59` `-.5e+3` (since 1.4.10; up to 1.4.9 a success, -500); key position `us56` `a+b = 1`, `us57` `a.1e+5 = 1`.
  - Successes (`-expected.json`, `SUCCESS_CONFS`): `us35` `1e+5` → `100000`, `us40` `1e+5ms` → `"1e+5ms"`, `us41` `1e+5 ms` → `"1e+5 ms"`, `us42` `1.5e+3s` → `"1.5e+3s"`, `us43` `1e+5x` → `"1e+5x"`, `us44` `1e-x` → `"1e-x"`, `us45` `1e-5e5` → `"1e-5e5"`, `us46` `-1.5e+3` → `-1500`, `us53` `1.e+5` → `100000`; key position `us54` `1e+5 = 1` → `{"1e+5":1}`, `us55` `1e+5x = 1` → `{"1e+5x":1}`; operator guard `us58` `x = [1]` / `x += 2` → `{"x":[1,2]}`.
  - `us44` / `us45` have no `+`; they pin the contrast with `us15` / `us51` (a failed run without `+` falls back to unquoted text, one with `+` errors).
- **Number-lex edges without `+` (S8.4; steps 1–3 and the no-`+` branch of step 4), added as `us60`–`us67`** — all `SUCCESS_CONFS`, generated by Lightbend 1.4.6 (regenerated on 1.4.10, which changes only us63). Numbers, because Java parses the consumed run: `us60` `1.` → `1`, `us61` `1.e5` → `100000`, `us62` `-1.` → `-1`. Strings, because the run does not convert (or, for `.5`, is never number-lexed — `.` is not eligible in step 1): `us63` `-.5` → `"-.5"` (since 1.4.10, a run starting `-.` fails step 3; up to 1.4.9 it was `-0.5`), `us64` `1.5.` → `"1.5."`, `us65` `.5` → `".5"`, `us66` `-.` → `"-."`, `us67` `1.e` → `"1.e"`.

**Note on cross-file consistency**: the migration of us02/us03/us13 to `SUCCESS_CONFS` requires synchronized updates to [`fixture-conventions.md`](fixture-conventions.md) (the "us02 / us03 / us13 (cluster 3c)" section under "Lightbend quirks") and [`generate/src/main/java/GenerateExpected.java`](../generate/src/main/java/GenerateExpected.java) (the `SUCCESS_CONFS` array + the related code comments). Both currently document the prior strict-reject treatment. These updates ship in the same PR as this E8 rewrite to avoid a divergent intermediate state.

**Downstream BREAKING note**: the F3 change (`a = 01` → `1` number, was `"01"` string) is a value-type-change for the specific leading-zero literal case. All other changes are additive (expand the set of inputs that parse successfully). Each impl PR should call this out in its CHANGELOG / release notes.

<a id="e9"></a>

### E9 — `include` reserved at the start of a key path (Lightbend tolerates dotted-include silently)

**Source**: cross-impl convention. HOCON.md §Path expressions L570-572 states:

> As a special rule, the unquoted string `include` may not begin a path expression in a key, because it has a special interpretation (see below).

Lightbend 1.4.3 enforces this rule only for the bare form (`include = 1`, `include : 1`, `include += [1]`, `include { x = 1 }`, and forms where text after `include` is not a valid include argument such as `include\nfoo.conf`). For the dotted form, the tokenizer joins `include.foo` into a single unquoted token before the parser can apply the reservation rule, then PathParser splits it later — by which time `isIncludeKeyword` (which matches only the bare 7-char `include`) has already passed. Result: `include.foo = 1` and `a = { include.bar = 1 }` are silently accepted as regular nested keys.

**o3co convention**: each of the four implementations (ts.hocon / rs.hocon / go.hocon / py.hocon) MUST reject ALL forms where the first parsed path element equals the bare unquoted string `include`, including the dotted form. Detection runs post-PathParser on the constructed element list — uniform for both `include = 1` (one token) and `include.foo = 1` (one joined token, post-split into `["include", "foo"]`). Quoted-form `"include"` bypasses the reservation. Substitution paths (`${include}`, `${include.foo}`) are NOT subject to the reservation (Codex-verified; the L570 rule says "begin a path expression in a key", which substitutions are not).

**Why an E-item rather than an S-item**: HOCON.md L570 IS the canonical spec rule; the matrix already marks S12.5 as ❌ in all 3 impls. E9 documents the specific Lightbend divergence pattern (silent accept for dotted-include) and the per-fixture treatment, parallel to E5 and E8.

| Impl | Status | Test | Notes |
| --- | --- | --- | --- |
| ts.hocon | ✅ | `include-reservation/ir03-include-dot-foo-equals.conf` + `ir04-include-nested-object.conf` loaded by `tests/include-reservation.test.ts` with both in the per-impl `IMPL_OVERRIDE_ERRORS` list (no xx.hocon `.error` sidecar; Lightbend doesn't throw) | Flipped ✅ via [ts.hocon#102](https://github.com/o3co/ts.hocon/pull/102) (Phase 6 #3e); `parseObject()` checks first parsed path element post-PathParser with `firstWasQuoted` provenance from `parseKey()` private return-type refactor |
| rs.hocon | ✅ | `include-reservation/ir03-include-dot-foo-equals.conf` + `ir04-include-nested-object.conf` loaded by `tests/include_reservation_test.rs` with both in `KNOWN_LIGHTBEND_QUIRKS` + dedicated `_per_impl` override tests | Flipped ✅ via [rs.hocon#90](https://github.com/o3co/rs.hocon/pull/90) (Phase 6 #3e); `parse_object()` snaps `first_key_is_quoted` before `parse_key()` advances, then checks `!first_key_is_quoted && key[0] == "include"` post-return |
| go.hocon | ✅ | `include-reservation/ir03-include-dot-foo-equals.conf` + `ir04-include-nested-object.conf` loaded by `internal/parser/include_reservation_test.go` with `implErrors` per-impl override map | Flipped ✅ via [go.hocon#88](https://github.com/o3co/go.hocon/pull/88) (Phase 6 #3e); `parseField` captures `firstTokenIsQuoted` + `firstTokenType` before `parseKey`, checks `key[0] == "include" && !firstTokenIsQuoted && firstTokenType == lexer.TokenString` post-return |
| py.hocon | ✅ | `include-reservation/ir03-include-dot-foo-equals.conf` + `ir04-include-nested-object.conf` loaded by `tests/conformance/test_error_fixtures.py` with both in `_IMPL_OVERRIDE_ERRORS` | The parser rejects an unquoted `include` as the first element of a key path (`src/hocon/_internal/parser/parser.py`). |

**Fixtures**: `testdata/hocon/include-reservation/ir03-include-dot-foo-equals.conf`, `ir04-include-nested-object.conf`. No `.error` sidecars (Lightbend silent-accept; see `fixture-conventions.md` "Lightbend quirks"). The remaining S12.5 negative fixtures (ir01, ir02, ir10, ir12, ir13) live in `SIDECAR_ERROR_CONFS` with generator-produced `.error` sidecars (Lightbend's include-statement parser rejects each).

<a id="e10"></a>

### E10 — Empty document parses to `{}` (REVOKED reject-convention; corrected 2026-07-23)

**Status: REVOKED as a divergence.** E10 originally (cluster 3h, 2026-05-19) mandated that every o3co impl reject empty documents at the parser entry, reading HOCON.md L130-132 as the canonical rule and classifying Lightbend's silent accept as a quirk. That reading was wrong; the entry is retained (with its anchor) as the correction record, because per-impl code comments and matrix history reference E10.

**The misreading**: HOCON.md §Omit root braces L130-132 states:

> JSON documents must have an array or object at the root. Empty files are invalid documents, as are files containing only a non-array non-object value such as a string.

The subject of that paragraph is *JSON documents* — it describes the JSON baseline that the section then relaxes. The HOCON-normative sentence is the next paragraph (L134-136): "In HOCON, if the file does not begin with a square bracket or curly brace, it is parsed as if it were enclosed with `{}` curly braces." An empty document does not begin with `[` or `{`, so it is parsed as if enclosed in `{}` — i.e. the empty object. When this section wants to state a HOCON-normative invalidity it says so explicitly (L138: "A **HOCON file** is invalid if…"); L130-132 never mentions HOCON.

**Reference-implementation confirmation** (decisive under the lightbend-as-spec-interpretation-authority rule, `differential/known-divergences.json`):

- `ConfigDocumentParser.parse()` throws `"Empty document"` **only** in the `ConfigSyntax.JSON` branch; CONF mode routes an empty token stream through the brace-omission path to an empty root object.
- Lightbend's own test suite pins the rule as JSON-scoped: `// JSON does not support empty documents` + `parseJSONFailuresTest("", "Empty document")` (`ConfigDocumentParserTest.scala`), and uses `ConfigFactory.parseString("")` freely as a valid empty config elsewhere.
- Behavior verified across all 6 variants: `parseString("")`, `"   "`, `"\n\n"`, `"# only comment\n"`, BOM-only, `"  # x \n  \n"` — all return empty config, no exception.

**Corrected convention**: empty / whitespace-only / comment-only / BOM-only documents are **valid HOCON** and parse to `{}`, at the top-level parse entry and on every include path alike. The former include-path-only "Lightbend-compat carve-out" ([go.hocon#105](https://github.com/o3co/go.hocon/issues/105)) is no longer a carve-out — it is the rule. S3.1 in `spec-checklist.md` has been redefined accordingly; the per-impl reject guards were removed in all four impls on 2026-07-23 (see the shipped-changes table below and the [matrix roll-up](compliance-matrix.md#2026-07-23--s31-correction-shipped-in-all-four-impls-same-day-roll-up)).

| Impl | Status | Change shipped |
| --- | --- | --- |
| ts.hocon | ✅ ([#153](https://github.com/o3co/ts.hocon/pull/153), 2026-07-23) | `assertNonEmptyDocument` guard removed from `buildResolveContext()` + include-loader package paths (`empty-check.ts` deleted); conformance tests assert `{}` per sidecars, override list dropped |
| rs.hocon | ✅ ([#146](https://github.com/o3co/rs.hocon/pull/146), 2026-07-23) | `assert_non_empty_document` + 4 entry-point call sites removed; file-include carve-out and package `has_content` short-circuit removed — every path flows through `parse_tokens` |
| go.hocon | ✅ ([#155](https://github.com/o3co/go.hocon/pull/155), 2026-07-23) | `parseRoot` EOF-only reject removed; `isEmptyOrCommentOnlyHocon` carve-out + package zero-byte special-case removed |
| py.hocon | ✅ ([#11](https://github.com/o3co/py.hocon/pull/11), 2026-07-23) | Parser-entry reject removed (`empty_check.py` deleted); empty-file group folded into conformance + adapter corpora asserting `{}` |

**Fixtures**: `testdata/hocon/empty-file/ef01-empty.conf`, `ef02-whitespace-only.conf`, `ef03-newlines-only.conf`, `ef04-comment-only.conf`, `ef05-bom-only.conf`, `ef06-mixed-ws-comment.conf`. All 6 ship `-expected.json` sidecars containing `{}` (Lightbend-generated) — the sidecars were always correct and are now normative as-is; no per-impl override list applies.

<a id="e11"></a>

### E11 — `include package(...)` qualifier: package-scoped include resolver (service-locator pattern)

**Source**: spec extension agreed by cross-impl convention. HOCON.md does not enumerate include qualifiers beyond `file(...)`, `url(...)`, and `classpath(...)`. `classpath(...)` is a JVM-host-specific qualifier (it relies on JVM classpath resource scanning), with no defined behavior in non-JVM HOCON parsers. E11 introduces a new host-neutral qualifier `package("<identifier>", "<file>")` for the non-JVM HOCON ecosystem, where compile-time embedding (Go `//go:embed`, Rust `include_str!`) or runtime module resolution (Node `require.resolve`) is the only way to ship and locate `.conf` files alongside library packages.

**o3co convention**: each of the four implementations (ts.hocon / rs.hocon / go.hocon / py.hocon) MUST recognize a new include qualifier `package("<identifier>", "<file>")` with the following abstract semantics:

- A `package(...)` include resolves to a HOCON document body via an **impl-provided lookup**. The lookup maps the pair `(identifier, file)` to a string of HOCON source text (the "registered content").
- The resolved string is then parsed as a HOCON document and merged into the including object per existing include semantics (HOCON.md §Includes).
- The **concrete lookup mechanism is impl-defined** (see per-impl table below). Some impls maintain an explicit registry populated by the package's own code; others delegate to host-provided module resolution. The abstract `(identifier, file) -> content` contract is what's normative; the surface API and lifetime are per-impl.

Closest existing analogy: JVM `ServiceLoader` / JNDI, **not** classpath. The qualifier does NOT auto-discover packages, does NOT auto-merge `reference.conf` files (no `ConfigFactory.load()` equivalent), and does NOT auto-resolve transitive packages.

**Why an E-item rather than an S-item**: this is a project-introduced extension to HOCON syntax, not present in HOCON.md. By policy these live in the E-prefix namespace. Conceptually parallel to `classpath(...)` but with host-neutral, service-locator semantics in place of JVM resource scanning.

#### Spec decisions

The following decisions are normative for all four impls:

1. **Identifier shape — non-empty required, Go-module-path form recommended**: the identifier MUST be a non-empty HOCON string, and parsers MUST NOT validate its shape beyond that — identifiers are opaque registry keys at the parser layer. For cross-impl portability, identifiers used in *portable* `.conf` files (intended to work across ts.hocon / go.hocon / rs.hocon / py.hocon) SHOULD be Go-module-path-style strings `<host>/<org>/<name>` (e.g., `github.com/o3co/auth`). Rationale: a parser-level validator is hard to specify exactly across language ecosystems (npm scopes, internal naming, private registries), and would block legitimate impl-local use cases; cross-impl portability of `.conf` files is a *.conf-author* responsibility enforced by convention. `.conf` files not meant to be portable MAY use other forms — e.g. npm-style names (`@scope/foo`), which ts.hocon resolves through `require.resolve`, or a bare short name such as `auth`, which go.hocon's `RegisterPackage("auth", …)` accepts. All four implementations enforce exactly this rule and nothing more: an empty identifier is rejected (ts `validatePackageIdentifier` in `src/internal/resolver/include-loader.ts`, py `_validate_package_identifier` in `src/hocon/_internal/resolver/include_loader.py`, rs `src/parser.rs`, go `RegisterPackage` in `registry.go`), and any non-empty string is accepted.

2. **Two-arg form mandatory**: only `package("identifier", "file")` (two string arguments) is recognized. The one-arg form `package("identifier/file")` MUST be rejected as a parse error. Rationale: avoids longest-prefix-match ambiguity at the registry layer (e.g., distinguishing `github.com/o3co/auth` from `github.com/o3co/auth.policy`); the two-arg signature matches the multi-arg style HOCON already uses for `include required(...)` constructs and is unambiguous to tokenize.

3. **Collision policy** (impl-scoped; ts.hocon and py.hocon have no registry): for impls that maintain an explicit registry (go.hocon, rs.hocon), registering two **different** contents under the same `(identifier, file)` key MUST raise an error at registration time. Re-registering **byte-identical** content under the same key is allowed (idempotent — common during test re-init or hot-reload). For impls that delegate to host module resolution (ts.hocon via `require.resolve`), collision is resolved by the host's module resolution algorithm — ts.hocon does NOT detect collisions and app authors MUST NOT install conflicting packages. Rationale: silent last-wins in explicit registries creates debugging nightmares when package load order affects effective config; explicit failure surfaces the conflict at the source.

4. **Lookup failure**: hard error at parse time. Encountering `include package("X", "Y")` where `("X", "Y")` cannot be resolved (registry miss in go.hocon / rs.hocon; `require.resolve` throws in ts.hocon) MUST raise a clear error indicating the missing entry (and, in Go's case, hinting at the likely-missing `_ "..."` import). No silent empty-include fallback. Rationale: forgotten registrations / missing dependencies should surface at the include site, not silently produce broken downstream config — this is also the lesson taken from `gurkankaymak/hocon` parsing `classpath(...)` as a silent filesystem fallback.

   **Note on empty content**: registered-but-empty content (zero bytes, or content that parses to an empty HOCON document) is NOT a lookup failure. It succeeds and contributes an empty object (`{}`) to the merge, consistent with HOCON's existing handling of empty include targets.

5. **Identifier and file equality**: both `<identifier>` and `<file>` arguments are compared **byte-exact, case-sensitive**, after HOCON string unescaping. Implementations MUST NOT apply Unicode normalization (NFC/NFD/NFKC/NFKD), case-folding, or path-separator canonicalization. Rationale: prevents cross-host divergence (Node, Cargo, and Go modules each have different default normalization stances); makes registry behavior predictable; matches how HOCON itself treats string keys elsewhere.

6. **File argument constraints**: the `<file>` argument MUST satisfy the following at the parser layer (any violation is a parse error):
   - non-empty string
   - forward-slash separators only (backslash `\` rejected)
   - no leading `/` (absolute paths rejected)
   - no `.` or `..` segments (path traversal rejected)
   - no consecutive `/` (e.g., `a//b.conf` rejected)
   - no implicit percent-decoding at the parser layer

   Allowed examples: `reference.conf`, `conf/reference.conf`, `subdir/nested/x.conf`.
   Rejected examples: `""`, `/abs/path.conf`, `../escape.conf`, `./x.conf`, `conf\\x.conf`, `conf//x.conf`, `conf/./x.conf`.

   Rationale: prevents host-asymmetric behavior between ts.hocon (which concatenates `identifier + "/" + file` into a module-resolution path) and go.hocon / rs.hocon (which use the pair as opaque registry keys). Forbids traversal patterns that could escape package boundaries in the TS host-resolution case.

7. **Required form**: `include required(package("X", "Y"))` is supported and follows existing `required(...)` semantics — a lookup failure in this position is always an error regardless of any future "optional include" toggle.

8. **Cycle detection**: `include package(...)` participates in the same include-cycle detection as `include file(...)` / `include url(...)`. The cycle-detection key for a `package(...)` include MUST include the qualifier kind plus the byte-exact pair, i.e., `("package", <identifier>, <file>)`. Self-includes and mutual-includes via `package(...)` MUST raise an include-cycle error consistent with existing include semantics.

#### Non-goals (explicit)

The following are out of scope for E11 and are NOT to be inferred from the qualifier's name:

- **Auto-discovery of packages**: no implementation scans the installed package set on its own initiative. Resolution requires either (a) explicit registration (go.hocon, rs.hocon, and py.hocon via its `package_resolver` kwarg) or (b) the host's existing module-resolution surface (ts.hocon via Node). In all four cases, only packages reachable by these mechanisms can be resolved; the parser does not enumerate.
- **Auto `reference.conf` merge**: no `ConfigFactory.load()` equivalent. Each `include package(...)` is its own explicit include statement in the consuming `.conf`.
- **Transitive auto-resolution**: packages that include other packages' configs MUST cascade-register manually. A `register()` in Rust calling `dep_pkg::register()` is the recommended convention; in Go, transitive `_ "..."` imports propagate naturally via Go's import side-effects.
- **Wildcard / glob lookups**: `include package("X", "*.conf")` or `include package("X", "conf/*")` is not supported. Each include statement targets exactly one registered file.
- **Identifier shape validation at parse time**: see decision 1 — the parser requires a non-empty identifier and does not enforce Go-module-path syntax.

| Impl | Status | Lookup mechanism | Registration / population | Notes |
| --- | --- | --- | --- | --- |
| ts.hocon | ✅ | Host module resolution via Node `require.resolve(identifier + "/" + file, { paths: [path.dirname(includingConfFile)] })` by default | Implicit: any package whose tree contains the file at the resolved path is reachable. No explicit HOCON-level registration. App may override starting `paths` via parser option. | Collision semantics deferred to Node's module resolution (decision 3). Bundler/edge runtimes where `require.resolve` does not work raise a clear runtime error. **Coverage gap**: the fixture loop `tests/conformance/include-package.test.ts` (ipk01–ipk14 through an injected in-memory `packageResolver`, ipk03 n/a) passes when pointed at this repo's fixtures (checked 2026-10-16), but it reads them from a sibling `../incl-pkg-xx` checkout that no clone has, and ts.hocon's `make testdata` does not sync `include-package/`, so it skips in CI. What does run: `tests/e11-parser-package.test.ts` (two-arg / `required(...)` parse, one-arg rejection), `tests/e11-must-fixes-regression.test.ts` (comma, empty content, resolver propagation through nested includes) and `tests/include-package-default-resolver.test.ts` (resolve + miss through a real `node_modules`). [ts.hocon#208](https://github.com/o3co/ts.hocon/pull/208): `make testdata` syncs `include-package/`, and `tests/conformance/include-package.test.ts` runs ipk01–ipk14 from the synced copy (ipk03 n/a), failing rather than skipping when the fixtures are missing. |
| rs.hocon | ✅ | Explicit per-parser registry (`HashMap<(Identifier, File), String>`) populated by builder methods | `Parser::register_package(identifier, file, content)` called explicitly with `include_str!`-loaded content. Cascade convention for transitive deps: `pkg_a::register(p)` internally calls `pkg_b::register(p)`. | Registry lifetime = parser instance. Multiple parsers do not share registry. Test isolation trivial. Conformance: `tests/include_package_test.rs` (ipk01–ipk14, fixture bodies inlined; built with `--features include-package`, which CI enables via `--all-features`). |
| go.hocon | ✅ | Global registry (process-wide), parallel to `database/sql.Register` | `hocon.RegisterPackage(identifier, file, content)` called from the providing package's `init()` after `//go:embed`. App side: `_ "<module-path>"` import triggers `init()`. Test helper `hocon.ResetPackageRegistry()` provided for test isolation. | Registry lifetime = process. App authors must include `_ "..."` imports for each config-providing dep. Idempotent re-registration of byte-equal content allowed (decision 3). Conformance: `e11_include_package_test.go` (`TestE11IncludePackageConformance`, ipk01–ipk14 read from `testdata/hocon/include-package/`). |
| py.hocon | ✅ | No registry. The default resolver looks for `<base>/<identifier>/<file>`, with base = the `resolve_from` option, else the parse `base_dir`, else the including file's directory, else the CWD | Implicit, as in ts.hocon: callers needing package-manager semantics pass a `package_resolver(identifier, file, including_file, base_dir) -> path` callable to `parse` / `parse_file`. | No registration API, so ipk03 (collision) is n/a, as for ts.hocon. Conformance: `tests/test_include_package_fixtures.py` (ipk01–ipk14 through an in-memory resolver; ipk03 skipped). |

**Fixtures** (under `testdata/hocon/include-package/`; its `README.md` has the per-fixture outcome table and the `_packages/` content layout):

- `ipk01-basic.conf` — happy-path: `include package("github.com/example/lib", "reference.conf")` with registry populated.
- `ipk02-one-arg-rejected.conf` — `include package("github.com/example/lib/reference.conf")` (one-arg) → parse error (decision 2).
- `ipk03-collision.conf` — sibling test setup registers same `(id, file)` key twice with different content → registration-time error (decision 3; go.hocon + rs.hocon only — n/a for ts.hocon and py.hocon, which have no registration API).
- `ipk04-lookup-miss.conf` — `include package("github.com/example/missing", "x.conf")` with empty registry → parse error (decision 4).
- `ipk05-required-miss.conf` — `include required(package("github.com/example/missing", "x.conf"))` → parse error (decision 7).
- `ipk06-byte-exact-id-case.conf` — register `Foo/Bar` then `include package("foo/bar", "x.conf")` → lookup miss (decision 5: case-sensitive identifier).
- `ipk07-byte-exact-file-case.conf` — register `Reference.conf` then `include package("github.com/example/lib", "reference.conf")` → lookup miss (decision 5: case-sensitive file).
- `ipk08-empty-content.conf` — register `("github.com/example/lib", "empty.conf")` with empty string content, `include package(...)` succeeds and merges `{}` (decision 4 note).
- `ipk09-file-empty.conf` — `include package("foo", "")` → parse error (decision 6).
- `ipk10-file-absolute.conf` — `include package("foo", "/etc/passwd")` → parse error (decision 6).
- `ipk11-file-traversal.conf` — `include package("foo", "../escape.conf")` → parse error (decision 6).
- `ipk12-file-backslash.conf` — `include package("foo", "x\\y.conf")` → parse error (decision 6).
- `ipk13-cycle-self.conf` — register `("foo", "x.conf")` whose content body is `include package("foo", "x.conf")` → include-cycle error (decision 8).
- `ipk14-cycle-mutual.conf` — register `("foo", "a.conf")` including `("foo", "b.conf")` and vice versa → include-cycle error (decision 8).

No Lightbend `.error` sidecars (Lightbend has no concept of `package(...)`) — per-impl conformance tests use per-impl override lists, following the `IMPL_OVERRIDE_ERRORS` / `KNOWN_LIGHTBEND_QUIRKS` / `implErrors` pattern established by E5 / E9 / E10. ts.hocon and py.hocon exempt `ipk03` (no registry, so no collision to detect — see decision 3).

**Prior art** (non-JVM HOCON parsers, surveyed 2026-05-20):

- `go-akka/configuration` exposes an `IncludeCallback(filename string) -> *HoconRoot` parser option — the closest existing hook, but at a lower abstraction level (raw callback rather than typed package registry). The tokenizer accepts only bare `include "..."` (no qualifier syntax), so `package(...)` cannot be layered on top without a tokenizer-level addition.
- `gurkankaymak/hocon` parses `classpath(...)` syntactically but silently treats the inner path as a filesystem path. This is the anti-pattern E11 spec decision 4 explicitly rejects: accepting a qualifier syntax without delivering its semantics produces runtime surprises.
- `mockersf/hocon.rs` (Rust) has no pluggable include resolution; resolution is fully internal. Repository is archived/unmaintained.
- No existing non-JVM HOCON parser implements a `package(...)`-equivalent qualifier. E11 establishes the first such convention in the cross-impl o3co stack.

**Tracking issue**: [#33](https://github.com/o3co/xx.hocon/issues/33).

<a id="e12"></a>

### E12 — Deferred substitution resolution: Lightbend-aligned `parse / withFallback / resolve()` lifecycle

**Source**: external request + Lightbend-parity convention. HOCON.md L130–L240 (object merge) and L660–L720 (substitutions) describe substitution and merge semantics but do NOT prescribe the public API lifecycle through which callers invoke them. Lightbend Java exposes `ConfigFactory.parseString(s)` returning an **unresolved** `Config`, followed by explicit `Config.withFallback(...)` composition and `Config.resolve(...)` resolution as distinct operations (with `ConfigFactory.defaultReferenceUnresolved()` existing specifically for callers that want to defer resolution). The three impls deviated by fusing parse-and-resolve into a single call (`ParseString` / `parseString` / `parse`), which prevents callers from composing programmatic fallback layers between parse and resolve. External request [o3co/go.hocon#99](https://github.com/o3co/go.hocon/issues/99) (cgordon) surfaced this with a concrete CI use case where `${CI_RUN_NUMBER}` cannot be parsed because the value is only available from a programmatic fallback layer.

**o3co convention**: each of the four implementations (ts.hocon / rs.hocon / go.hocon / py.hocon) MUST expose a public API that allows the canonical Lightbend lifecycle:

1. **Parse without resolving** — `ParseStringWithOptions(input, ParseOptions{ResolveSubstitutions: false})` (or the language-idiomatic equivalent) returns a `Config` whose `IsResolved()` is `false` if the input contains any unresolved `${...}` substitutions.
2. **Compose fallback layers** — `c.WithFallback(other)` accepts both resolved and unresolved operands. Substitution placeholders survive merge unchanged.
3. **Resolve explicitly** — `c.Resolve(ResolveOptions{...})` performs a single top-level resolve operation over the entire fallback stack, with options for hermetic resolution (`UseSystemEnvironment=false`) and partial resolution (`AllowUnresolved=true`).
4. **Construct configs from in-memory data** — `FromMap(values, originDescription)` produces a `Config` from a plain-key map for use as a fallback layer.

The existing `ParseString` / `parseString` / `parse` (no options) entry points remain as parse-and-resolve convenience wrappers and produce identical results to `ParseStringWithOptions(..., {ResolveSubstitutions: true})` — backward compatibility is preserved.

**Why an E-item rather than an S-item**: HOCON.md is silent on API surface. The lifecycle separation is an *interface* convention, not a behavioral spec item — there is no S-item it clarifies. Conceptually parallel to E11: a project-introduced cross-impl convention. Cross-spec *behavioral* interactions (s13a, s10) ARE clarified by E12 — see § "Cross-spec interactions" below — but those clarifications are anchored in E12 because they describe the spec items' behavior *under the new lifecycle*, not at parse time alone.

#### Spec decisions

The following decisions are normative for all four impls:

1. **Existing `ParseString` / `ParseFile` behavior preserved** for backward compatibility. They continue to parse and resolve in one shot. A future major version MAY flip this default to align with Lightbend's parse-only-by-default semantics; out of scope for v1. Rationale: cross-impl release cadence requires minor (not major) bump for E12; preserving existing parse-and-resolve avoids forcing downstream code changes.

2. **`ParseOptions` v1 fields**: `ResolveSubstitutions: bool` (default `true`) and `OriginDescription: string` (default empty). Other Lightbend `ConfigParseOptions` fields (`setSyntax`, `setAllowMissing`, `setIncluder`, `setClassLoader`) are deferred to follow-on. Rationale: minimal v1 scope; defaults match Lightbend semantics for the included fields.

3. **`ResolveOptions` v1 fields**: `UseSystemEnvironment: bool` (default `true`, Lightbend default) and `AllowUnresolved: bool` (default `false`, Lightbend default). Custom resolver chain (Lightbend `ConfigResolveOptions.appendResolver`) is deferred. Rationale: covers issue #99's hermetic-resolve and partial-resolution needs; custom-resolver is a Lightbend 1.3.2+ feature with no current cross-impl demand.

4. **Options encoding per language**: each impl uses its idiomatic pattern. **Go**: builder pattern with `DefaultParseOptions()` / `DefaultResolveOptions()` factory functions + chainable `WithX()` setter methods. **`ParseOptions{}` zero-value literal is NOT valid invocation** (would mean `ResolveSubstitutions=false` and `UseSystemEnvironment=false`, contradicting Lightbend defaults). **TypeScript**: `Partial<ParseOptions>` interface — omitted fields take Lightbend defaults. **Rust**: `Default` impl returning Lightbend defaults + chainable builder methods (`.with_resolve_substitutions(false)`, etc.). The hard cross-impl constraint: an invocation equivalent to "use all defaults" MUST produce Lightbend default behavior without requiring the caller to set anything.

5. **`WithFallback` accepts unresolved operands**. Existing semantic for resolved operands is preserved (deep merge with receiver-wins precedence). New behavior: when either operand is unresolved, the merge operates at the unresolved-tree level — substitution placeholders survive into the merged tree. The result is unresolved iff either operand is unresolved. Non-object values do not merge: `obj.WithFallback(nonObj).WithFallback(otherObj)` ignores `otherObj` per Lightbend `ConfigMergeable` semantics (HOCON.md §Merge L191-L207). A resolved Config merged again (`WithFallback`, `ResolveWith`, `GetConfig(…).WithFallback`) keeps its objects' ignoresFallbacks and its strings' quotedness, as Lightbend's resolved values do; an object that a substitution copies out of it still has the flag cleared (resolution-model §5.5) ([resolution-model §8.3](resolution-model.md); dr33–dr35). Rationale: required for the issue #99 use case; preserves Lightbend parity.

6. **Single-pass, transitively-recursive resolution over the fallback stack**: `Resolve()` performs **one top-level resolve operation** over the entire merged fallback stack, with **transitive recursive substitution evaluation**. A literal "single tree walk" is not required; what matters is that `a = ${b}; b = ${c}; c = 1` resolves `a` to `1` (not `${b}`), regardless of whether the chain crosses fallback layers. Rationale: Lightbend documents this as "ideally resolve once on the full stack"; transitive resolution is implicit in HOCON.md §Substitutions but explicit here to prevent impl divergence.

7. **Hidden substitutions are not evaluated**. Substitutions in *overridden* values (HOCON.md §Substitutions L670–L703) MUST be discarded before resolution. `foo = ${nonexist}\nfoo = 42` resolves to `{foo: 42}` without error. Across fallback layers, the receiver's keys win — fallback substitutions hidden by the receiver are dropped. Rationale: HOCON-spec compliance; an impl that evaluates hidden substitutions would fail valid Lightbend-produced configs.

8. **Cross-layer cycle detection**: substitution cycles that emerge only after `WithFallback` (e.g., receiver `a=${b}`, fallback `b=${a}`) MUST be detected at resolve time. The algorithm is impl-internal; the conformance requirement is the outcome. Rationale: single-source cycles are already covered by S13a.6-9; this clarifies that cycle detection extends to merged trees.

9. **`ResolveWith(source)` is distinct from `WithFallback(source).Resolve()`**: substitutions in the receiver are looked up in `source` **only** (then the environment), and `source`'s keys are NOT merged into the result. Conformance: MUST in go.hocon (where issue #99 was filed); MAY in ts.hocon / rs.hocon v1 (follow-on PR acceptable). Rationale: Lightbend parity; the two operations have distinct use cases (template-with-lookup vs. composition).

   - The receiver's own values are not read, as in Lightbend: `x = ${a}` / `a = 1` with a source `a = 2` gives `x = 2`. A caller who wants them passes them as the source: `receiver.ResolveWith(receiver.WithFallback(source).Resolve())`.
   - A look-back (`a = [1]` / `a += 2`) still reads the receiver's earlier value. Lightbend throws `BugOrBroken` there and on every other field left with several assignments ([#151](https://github.com/o3co/xx.hocon/issues/151)); o3co resolves such a field as in any document, without the source's keys.
   - The rules are in [resolution-model §8.4](resolution-model.md). Until 1.15.0 the implementations looked in the receiver first ([#202](https://github.com/o3co/xx.hocon/issues/202)).

10. **`ResolveWith` precondition** (intentional Lightbend divergence): the `source` argument MUST be resolved (or substitution-free). If unresolved, `ResolveWith` MUST raise `NotResolved` BEFORE attempting to resolve the receiver. Lightbend does NOT precondition-check (it surfaces the source's resolution failure as `ConfigException.UnresolvedSubstitution`); E12 deliberately strengthens this to surface the *caller's mistake* clearly. Rationale: passing an unresolved source is virtually always a programmer error; an early-precondition error is more actionable than a downstream resolution failure.

11. **`IsResolved()`** is whole-config granularity: returns `false` if any substitution placeholder remains in the value tree. No per-value `isResolved` — matches Lightbend.

12. **Getters on unresolved paths raise `NotResolved`**. Reading a path whose value is unresolved, or which can only be reached through a value kept unresolved, returns the language-idiomatic `NotResolved` error; an unresolved sibling elsewhere in a parent does not matter (`a.x.y = 1` / `a.z = ${m}`: `a.x.y` is 1), as in Lightbend. `AllowUnresolved=true` does NOT make getters lenient — it only makes `Resolve()` itself non-erroring. Paths that resolve cleanly are returned; paths that don't error at getter call. Matches Lightbend. A typed getter checks the type first: the string getter on an object or a list raises WrongType whether or not it is resolved, as in Lightbend 1.4.10, and the deferred-resolution scenarios probe that way (docs/fixture-conventions.md "Getter assertions").
    - **A lookup through a kept merge stack can fail the resolve** (added 2026-11-29, [#146](https://github.com/o3co/xx.hocon/issues/146)): under `AllowUnresolved=true`, `a = ${missing}` / `a = {x = ${?unset}}` keeps a merge stack (the object over the unresolved substitution). A substitution that looks a key up through it (`${?a.x}`, or `${?c.x}` with `c = ${a}`) and reaches the kept substitution before the key's raw stack ignores fallbacks makes `Resolve()` itself raise `NotResolved`, for `${?…}` as for `${…}`. This includes the look-back of `+=` (`a = ${missing}` / `a.l += 1`). It matches Lightbend when the walk reaches the kept substitution, except where Lightbend's answer depends on key names. The rule is [resolution-model §8.2 / §11 J7](resolution-model.md); dr36–dr48 pin it.
    - **The presence check is not a getter** (added 2026-10-16, user decision): `has(path)` / `Has` / `has_path`-style calls answer whether the path is present in the tree. A path whose value is an unresolved substitution is present, so they return `true`, and they never raise `NotResolved`. A container holding an unresolved value is present too (`true`), and an absent path is `false`. This diverges from Lightbend, whose `hasPath` raises `NotResolved` on a path whose value is unresolved (measured on 1.4.6: `a = ${missing}` → `hasPath("a")` raises; `b { x = ${missing} }` → `hasPath("b")` is `true`). go's `Has` and rs's `has` return `bool`, so raising would need a signature change; the four implementations share the non-raising answer instead. Measured before the v1.14.0 fixes: go `true`, ts `false`, py (draft) raised. Aligned in the v1.14.0 window: [ts.hocon#217](https://github.com/o3co/ts.hocon/pull/217) (`false` → `true`), [py.hocon#52](https://github.com/o3co/py.hocon/pull/52) (no raise); go and rs already answered `true`. A path below an unresolved value (`t.q` with `t = ${missing}`) cannot be confirmed and answers `false`.

13. **`FromMap(values, originDescription)`**: constructs a `Config` from a plain-key map (keys are NOT path expressions). Type coercion follows Lightbend `ConfigValueFactory.fromMap` semantics: booleans, numbers (int/float), strings, lists (homogeneously typed recursively), nested maps, and null. The `originDescription` argument provides source-location info for error messages; an empty string means "use default origin". Rationale: covers issue #99's programmatic-fallback use case. `FromAnyRef` (Lightbend scalar/list/null roots) is deferred — requires publishing a `ConfigValue` public type.

14. **Include resolution stays at parse phase**, regardless of `ResolveSubstitutions`. `ParseStringWithOptions(..., {ResolveSubstitutions: false})` returns a `Config` with all `include` directives (including E11 `include package(...)`) already expanded; only `${...}` substitutions are deferred. Rationale: matches Lightbend (includes are parse-time, substitutions are resolve-time); avoids surprising interaction with E11 by keeping include resolution timing invariant.

#### Cross-spec interactions

E12 clarifies the behavior of two existing S-items when WithFallback / Resolve are invoked as separate operations.

##### S13a × WithFallback — Self-reference lookback across fallback layers

S13a.2 ("self-ref to overridden field works in merge") implicitly assumes single-source merge. With multi-source fallback composition, the lookback algorithm extends as follows:

Within the receiver's definition of `a`, `${?a}` (optional) and `${a}` (required) look back at the value of `a` from the immediately-prior layer in the fallback stack. The lookback chain walks **across fallback layers** (receiver → fallback₁ → fallback₂ → ...), not just within the receiver's own source.

Concrete cases (covered by fixtures dr04–dr06):

1. Receiver `a = ${?a} extra`, fallback `a = base`. After merge + resolve: `a = "base extra"` (optional self-ref pulls from fallback prior).
2. Receiver `a = ${?a} extra`, fallback has no `a` OR no fallback at all. After merge + resolve: `a = " extra"` (optional self-ref to undefined → empty contribution per S13a.4). Empty fallback and absent fallback are observably equivalent per Lightbend.
3. Receiver `a = ${a} extra` (required), fallback `a = base`. After merge + resolve: `a = "base extra"`.
4. Receiver `a = ${a} extra`, fallback has no `a` OR no fallback at all. After merge + resolve: **CycleError** (the substitution looks at the very value it is defining; Lightbend reports this as `ConfigException.UnresolvedSubstitution` with a cycle message). Both sub-cases (fallback present but without `a`, and no fallback layer) MUST produce the same outcome — there is no observable distinction in the merged-tree lookback chain when `a` is absent from all non-receiver layers. dr06 pins this with no fallback; impls without a distinct cycle category MAY surface as `ResolveError`.

##### S10 × AllowUnresolved — Type-check behavior under partial resolution

S10.4 / S10.13 / S10.19 specify concat type errors fire during resolution. Under `AllowUnresolved=true`:

- **Type-incompatible concat with at least one resolved operand of incompatible type**: the type error fires regardless of `AllowUnresolved`. A type error is structurally invalid; deferring it would mask programmer mistakes. Example: `a = "p" [1,2]` raises `TypeError` even with `AllowUnresolved=true` (covered by dr13).
- **Concat with all operands unresolved**: the concat survives as a concat-placeholder. Getter on its path raises `NotResolved` (covered by dr14).
- **Concat with mixed resolved + unresolved operands of compatible type**: the resolved portion is computed; the placeholder retains a reference to unresolved operands. Getter raises `NotResolved`.

Rationale: `AllowUnresolved` is about deferring *missing-value* errors, not *type* errors. The distinction prevents a class of silent miscompilations under partial-resolve workflows.

##### Optional substitution materialisation in concat contexts

Per HOCON.md §Substitutions L626–L645 and §Concatenation L387–L441, undefined `${?foo}` materialises differently depending on surrounding concat context. The materialisation rules are normative (covered by fixtures dr24–dr28):

| Context | Undefined `${?foo}` materialises as | Example | Result |
| --- | --- | --- | --- |
| Standalone field value | Field is **omitted** from parent object | `a = ${?x}` (x undef) | `{}` (no `a` key) |
| String concat | Empty string | `a = ${?x} "tail"` | `a = " tail"` (leading space preserved per HOCON whitespace rules) |
| String concat (multiple optional, all undef) | Empty string; if entire value collapses to empty, field is omitted | `a = ${?x}${?y}` (both undef) | `{}` (no `a` key) |
| Array concat | Empty array (no elements contributed) | `a = ${?x} [1,2]` (x undef) | `a = [1,2]` |
| Object merge | Empty object (no keys contributed) | `a = ${?x} { k = 1 }` (x undef) | `a = { k: 1 }` |
| Type-mixed concat | Type-determined per s10; `${?x}` does NOT bridge incompatible types | `a = "p" ${?x} [1]` | s10 type error |

#### Non-goals (explicit)

The following are out of scope for E12 v1 and are NOT to be inferred from the convention:

- **`FromAnyRef` + public `ConfigValue` type**: requires defining the public surface for non-object Config roots (scalar / list / null). Deferred to a follow-on E-item.
- **Custom resolver chain** (Lightbend `ConfigResolveOptions.appendResolver`): no current cross-impl demand. Future enhancement.
- **Path-expression `parseMap`** (Lightbend `ConfigFactory.parseMap` interpreting keys as path expressions): v1 has `FromMap` (plain keys) only.
- **Other `ConfigParseOptions` fields** (`setSyntax`, `setAllowMissing`, `setIncluder`, `setClassLoader`): each is a separate follow-on.
- **`Config.atPath(p)` / `Config.atKey(k)`**: Lightbend convenience wrappers, not in scope for issue #99.
- **Default-loading-chain replication** (Lightbend `ConfigFactory.load()` with reference.conf / application.conf auto-merge): platform-specific. Out of scope.

| Impl | Status | Encoding | API surface | Notes |
| --- | --- | --- | --- | --- |
| ts.hocon | ✅ | `Partial<ParseOptions>` / `Partial<ResolveOptions>` interfaces | `parseString(s, opts?)`, `Config.withFallback(c)`, `Config.resolve(opts?)`, `Config.resolveWith(s, opts?)`, `Config.isResolved()`, `fromMap(m, origin?)`, `empty(origin?)` | `resolveWith` MAY be follow-on per decision 9; it shipped. Fixtures: `tests/deferred-resolution-fixtures.test.ts` (dr17 skipped in the YAML runner — E11 package include). |
| rs.hocon | ✅ | `ParseOptions::default()` + builder methods; `ResolveOptions::default()` + builders | `hocon::parse_with_options(s, opts)`, `Config::with_fallback(&self, c)`, `Config::resolve(&self, opts)`, `Config::resolve_with(&self, s, opts)`, `Config::is_resolved(&self)`, `hocon::from_map(m, origin)`, `hocon::empty(origin)` | `resolve_with` MAY be follow-on per decision 9. `StructureBuilder` / `SubstitutionResolver` remain `pub(crate)`. Fixtures: `tests/deferred_resolution_fixtures.rs` (dr12 and dr17 skipped — origin-string format, E11 package include). |
| go.hocon | ✅ | Builder pattern: `DefaultParseOptions()` + `WithX()` chainable setters | `hocon.ParseStringWithOptions(s, opts)`, `(*Config).WithFallback(c)`, `(*Config).Resolve(opts)`, `(*Config).ResolveWith(s, opts)`, `(*Config).IsResolved()`, `hocon.FromMap(m, origin)`, `hocon.Empty(origin)` | `ResolveWith` MUST in v1 (issue origin per decision 9). v1.4.0 release closes go.hocon#99. Fixtures: `deferred_resolution_fixture_test.go` (`TestDeferredResolutionFixtures`; dr12 and dr17 skipped — origin-string format, and dr17 is covered by `TestDr17_E11PackageIncludeDeferred`). |
| py.hocon | ✅ | Keyword arguments with Lightbend defaults | `hocon.parse(s, *, resolve_substitutions=True, origin_description=None, …)` / `parse_file(…)`, `Config.with_fallback(c)`, `Config.resolve(*, allow_unresolved=False, use_system_environment=True)`, `Config.resolve_with(source, …)`, `Config.is_resolved()`, `hocon.from_map(m, origin_description=None)`, `hocon.empty(origin_description=None)` | Fixtures: `tests/test_deferred_resolution_fixtures.py` — all 31 scenarios run, dr12 and dr17 included. |

**Fixtures**: 31 scenario YAML files (30 scenario IDs, with dr11 split into dr11a/dr11b) under `testdata/hocon/deferred-resolution/` (`dr01.yaml` – `dr30.yaml`; later ones are in the README index) covering: basic fallback (dr01), FromMap-only (dr02), multi-layer (dr03), self-reference × fallback (dr04–dr06), AllowUnresolved partial (dr07), hermetic resolve (dr08), getter-on-unresolved (dr09), composition barrier (dr10), ResolveWith semantics (dr11a/dr11b), origin preservation (dr12), type-check under AllowUnresolved (dr13/dr14), include + deferred (dr15), FromMap nested coercion (dr16), E11 package include + deferred (dr17, Lightbend-skip), cross-layer cycle (dr18), Resolve idempotency (dr19), transitive substitution (dr20/dr21), hidden substitution (dr22/dr23), optional substitution materialisation (dr24–dr28), empty config edges (dr29), object-merge barrier (dr30), nested key order after withFallback (dr31/dr32, resolution-model §8.3 J4), a resolved Config merged again (dr33–dr35, §8.3).

**Fixture format**: YAML scenarios (NOT `.conf`) — encoded as multi-step build sequences with explicit `parseString` / `fromMap` / `withFallback` / `resolve` ops. See [`testdata/hocon/deferred-resolution/README.md`](../testdata/hocon/deferred-resolution/README.md) and [`docs/fixture-conventions.md` § "Scenario YAML fixtures (E12)"](fixture-conventions.md#scenario-yaml-fixtures-e12) for schema.

**Java generator**: `generate/src/main/java/DeferredResolutionRunner.java` runs each YAML scenario through Lightbend `com.typesafe.config` and emits expected outputs (`.json` / `.error` / `.skip` / `.txt`). dr11b, dr17 and dr32 are marked `lightbendSkip: true` (dr11b: intentional Lightbend divergence per decision 10; dr17: E11 not applicable to Lightbend; dr32: Lightbend's hash order, resolution-model J4); [fixture-conventions.md](fixture-conventions.md#lightbendskip-mechanism) lists the later ones.

**Prior art**: Lightbend Java HOCON (`com.typesafe.config`) is the reference. No non-JVM HOCON parser surveyed (`go-akka/configuration`, `gurkankaymak/hocon`, `mockersf/hocon.rs`) exposes the lifecycle separation; all fuse parse-and-resolve. E12 establishes this convention in the cross-impl o3co stack.

**Tracking issue**: [#37](https://github.com/o3co/xx.hocon/issues/37). **External origin**: [o3co/go.hocon#99](https://github.com/o3co/go.hocon/issues/99) (cgordon).

<a id="e13"></a>

### E13 — Key-position parsing: S8.6 not enforced, path-expression whitespace preserved (aligned with Lightbend)

**Source**: cross-impl convention, aligned with the spec-author reference implementation (Lightbend 1.4.3). HOCON.md §Unquoted strings L270-276 (S8.6) and §Path expressions (path-element parsing) interact ambiguously when applied to field-key position. Lightbend's path parser does NOT enforce S8.6 in key position and DOES preserve literal whitespace adjacent to dots; ts/rs/go previously over-enforced S8.6 on each key segment and stripped leading whitespace from post-dot segments. This E-item documents the Lightbend-aligned reading.

**Reading**: S8.6 is a *value-position lexer rule* — its purpose (disambiguating unquoted runs from JSON numbers) does not apply in field-key position, where the parser is consuming a path expression, not classifying a value. Path-expression parsing tokenizes on `.` and field separators (`=` / `:` / `{`) but otherwise takes characters verbatim, including hyphens at any segment offset and whitespace adjacent to dots.

**o3co convention**: each of the four implementations (ts.hocon / rs.hocon / go.hocon / py.hocon) MUST implement the following behavior in key position, matching Lightbend 1.4.3 empirically (probe matrix at [`generate/src/main/java/ProbeKeyHyphenAndPathWS.java`](../generate/src/main/java/ProbeKeyHyphenAndPathWS.java)):

| Aspect | Behavior |
| --- | --- |
| **Hyphen-start in any path segment** | Accept verbatim. `foo -bar = 1` → `{"foo -bar":1}`; `a.b -bar = 1` → `{"a":{"b -bar":1}}`; `foo.-bar = 1` → `{"foo":{"-bar":1}}`; `-foo bar = 1` → `{"-foo bar":1}`. S8.6's "begin with `-` requires digit" rule does NOT fire on key path elements. |
| **Hyphen-start inside `${…}`** ([#204](https://github.com/o3co/xx.hocon/issues/204)) | The same rule: `${-b}` finds what `-b = 1` sets, and `${a.-}` what `a.- = 1` sets. In the implementations from 1.15.0; before, `-` with no digit after it was a parse error. |
| **Trailing hyphen-only segment** | Accept verbatim. `foo - = 1` → `{"foo -":1}`. |
| **Whitespace adjacent to dot** | Preserve literally as part of the adjacent segment(s). `a b. c = 1` → `{"a b":{" c":1}}` (leading space on `" c"` preserved); `a . b = 1` → `{"a ":{" b":1}}` (both segments preserve their adjacent whitespace); `a .b = 1` → `{"a ":{"b":1}}`; `a b . c = 1` → `{"a b ":{" c":1}}`. |
| **Whitespace inside `${…}`** ([#199](https://github.com/o3co/xx.hocon/issues/199)) | The same rule, so that a key and a reference written the same way meet: `${a. b}` is `a." b"`, `${a . b}` is `"a "." b"`, `${a. .b}` is `a." ".b`. Only what follows the `${` (or `${?`) and what precedes the `}` is dropped: `${ a.b }` is `a.b`, and `${a. }` is an error. In the implementations from 1.15.0; before, they dropped it and read `a.b`. |
| **Leading / trailing / double dot in path** | Reject (`BadPath`). `.foo = 1`, `foo. = 1`, `a b. = 1` all error — whitespace adjacency does NOT relax the empty-segment rule. |
| **Plus-sign in key position** | (Unchanged from prior behavior) reject — `+foo = 1` is rejected by the `+= operator` reservation, distinct from this E-item's scope. |

**Notes on cross-impl consistency**:

- For `key-hyphen-position/kh01–kh08`, this is a pure *loosening*: existing valid inputs continue to parse identically; previously-rejected inputs (hyphen-start key segments) now parse. From a downstream-consumer perspective the change is **backward-compatible** — no input that succeeded before fails now, and no key string changes.
- For path-WS preservation (`path-expr-whitespace/pw01–pw03, pw05, pw07`), some inputs that previously parsed with a stripped-leading-whitespace key now produce a key with the whitespace preserved verbatim. The input continues to succeed (no parse error gained), but the *key string* changes — a narrow behavior change worth calling out in per-impl release notes for users who were relying on the prior trimming.
- `pw04` (`a b.c d = 1`) is a combined-regression guard: it has no whitespace adjacent to a dot, so the path-WS loosening is a no-op for it. Included to verify the loosening does not regress the S10.8-only space-concat-in-segment case.
- `pw06` (`a b. = 1` → BadPath) is a boundary guard: loosening S8.6-in-key and preserving path-WS does NOT cascade into accepting empty path segments. The trailing-dot rule still fires.
- `kh08` (`foo -1bar = 1`) pins the hyphen-then-digit branch: in key position, `-1bar` is NOT number-lexed; it joins as verbatim text. Distinguishes "S8.6 not enforced at all in key" from "S8.6 still applies when the next char is a digit".
- `pw07` (`a b.\tc = 1`) extends the path-WS preservation to HOCON_WS tab (U+0009). HOCON_WS includes tab per the spec; the path-WS rule applies uniformly to space and tab.

**Why an E-item rather than (just) an S-item**: HOCON.md L270-276 (S8.6) is value-position; HOCON.md §Path expressions does not enumerate the whitespace-preservation or hyphen-acceptance rules explicitly. E13 records the project's chosen reading (Lightbend-aligned: S8.6 is value-only, path-WS preserved) and is parallel to E8 (which clarifies S8.6 in value position). The S8.6 matrix row stays ✅ under E8; E13 covers key-position behavior that S8.6 was being over-applied to. There is no compliance-matrix row to flip for E13 since the spec did not enumerate these rules — only the affected per-impl fixture results change. The follow-up notes at [`compliance-matrix.md`](compliance-matrix.md) L176-177 (S8.6-in-key + trailing-dot whitespace from Phase 6 #4) will be retired when each per-impl PR merges this E-item.

**Out of scope**:

- **Value-position S8.6** (the canonical `a = -foo` etc. lexer rule) is unchanged — still governed by E8.
- **`+` reservation** in key position (e.g. `+foo = 1`) is unchanged — still rejected, distinct from this E-item's scope.

| Impl | Status | Test | Notes |
| --- | --- | --- | --- |
| ts.hocon | ✅ | `key-hyphen-position/kh01–kh08.conf` + `path-expr-whitespace/pw01–pw07.conf` via `tests/key-hyphen-position.test.ts` + `tests/path-expr-whitespace.test.ts` | Path-parser loosening: S8.6-style validation removed from key path segments; whitespace in path expressions preserved verbatim. |
| rs.hocon | ✅ | same fixtures via `tests/conformance_key_hyphen_position.rs` + `tests/conformance_path_expr_whitespace.rs` | Same path-parser changes. |
| go.hocon | ✅ | same fixtures via `e13_key_hyphen_position_test.go` + `e13_path_expr_whitespace_test.go` | Same path-parser changes. |
| py.hocon | ✅ | same fixtures via `tests/conformance/test_conformance.py` (kh01–kh08, pw01–pw05, pw07) + `tests/conformance/test_error_fixtures.py` (pw06) | Same path-parser behaviour. |

**Fixtures**:

- `key-hyphen-position/kh01-space-concat-hyphen-tail.conf` — `foo -bar = 1` → `{"foo -bar":1}`
- `key-hyphen-position/kh02-dotted-then-space-hyphen-tail.conf` — `a.b -bar = 1` → `{"a":{"b -bar":1}}`
- `key-hyphen-position/kh03-quoted-then-space-hyphen-tail.conf` — `"foo" -bar = 1` → `{"foo -bar":1}`
- `key-hyphen-position/kh04-space-concat-dot-hyphen-start.conf` — `foo bar.-baz = 1` → `{"foo bar":{"-baz":1}}`
- `key-hyphen-position/kh05-first-token-hyphen-start.conf` — `-foo bar = 1` → `{"-foo bar":1}`
- `key-hyphen-position/kh06-trailing-hyphen-only.conf` — `foo - = 1` → `{"foo -":1}`
- `key-hyphen-position/kh07-dot-hyphen-start-segment.conf` — `foo.-bar = 1` → `{"foo":{"-bar":1}}`
- `key-hyphen-position/kh08-space-concat-hyphen-digit-tail.conf` — `foo -1bar = 1` → `{"foo -1bar":1}` (hyphen-then-digit branch — pins that key position does NOT number-lex even when next char is a digit)
- `key-hyphen-position/kh09-substitution-hyphen-start.conf` — `${-b}`, `${-}`, `${a.-}` and others find the keys written the same way
- `path-expr-whitespace/pw01-space-after-dot.conf` — `a b. c = 1` → `{"a b":{" c":1}}`
- `path-expr-whitespace/pw02-space-both-sides-of-dot.conf` — `a . b = 1` → `{"a ":{" b":1}}`
- `path-expr-whitespace/pw03-space-before-dot.conf` — `a .b = 1` → `{"a ":{"b":1}}`
- `path-expr-whitespace/pw04-space-concat-both-segments.conf` — `a b.c d = 1` → `{"a b":{"c d":1}}` (combined-regression guard — no whitespace adjacent to dot)
- `path-expr-whitespace/pw05-multi-whitespace-both-sides.conf` — `a b . c = 1` → `{"a b ":{" c":1}}`
- `path-expr-whitespace/pw06-trailing-dot-before-separator.conf` — `a b. = 1` → BadPath (`.error` sidecar; boundary guard — loosening does not relax trailing-dot rule)
- `path-expr-whitespace/pw07-tab-after-dot.conf` — `a b.\tc = 1` → `{"a b":{"\tc":1}}` (HOCON_WS tab variant — preservation rule applies uniformly to space and tab)
- `path-expr-whitespace/pw08-substitution-space-next-to-dot.conf` — the same inside `${…}`, next to quoted elements too
- `path-expr-whitespace/pw09-substitution-outer-space-dropped.conf` — whitespace after the `${` and before the `}` is not part of the path
- `path-expr-whitespace/pw10-substitution-whitespace-only-element.conf` — `${a. .b}` has the element `" "`
- `path-expr-whitespace/pw11-substitution-space-finds-nothing.conf` — `${?a .b}` does not find `a.b`
- `path-expr-whitespace/pw12-substitution-trailing-dot-then-space.conf` — `${?a. }` → BadPath (`.error` sidecar)
- `path-expr-whitespace/pw13-substitution-required-space-unresolved.conf` — `${a .b}` with only `a.b` → UnresolvedSubstitution (`.error` sidecar)

**Tracking issue**: [#42](https://github.com/o3co/xx.hocon/issues/42). **Companion to E8** (value-position).

<a id="e14"></a>

### E14 — S13a.13 self-ref detection mechanism: narrower-than-path-equality variants accepted

**Source**: cross-impl convergence + spec amendment of the S13a.13 cluster 3f design (per `agentscope/.claude/superpowers/specs/2026-05-17-s13a-self-ref-lookback-design.md` ★1 decision #1). The original normative decision read:

> Self-ref detection via path-equality is preserved: each impl already correctly identifies self-ref by matching the substitution path against the path being resolved. The existing detection mechanism is correct; the fix is downstream.

Round-2 multi-agent-review of the per-impl cluster 3f PRs found this **too coarse**: path-equality misfires when an external field references a self-ref'd field's value (`a = ${?a}foo; b = ${a}` — when `b = ${a}` triggers resolution of `a`, the `${?a}` inside `a`'s value matches path-equality even though `b`'s lookup is NOT the self-ref site). All 3 impls independently arrived at strictly-narrower mechanisms during the cluster 3f fix work; this E-item records the cross-impl convention that *any* mechanism strictly narrower than path-equality is acceptable, and pins five regression fixtures (sr12–sr16) covering the four resolver bugs that path-equality permitted.

**Reading**: S13a.13 normative behavior (sr01–sr11) is unchanged. What this E-item amends is the *implementation flexibility* clause of decision #1 — impls SHOULD use a self-ref detection mechanism narrower than naive path-equality. The three observed mechanisms (each strictly narrower than path-equality, each correct enough to handle one or more of the bug cases below) are all acceptable variants:

| Impl | Mechanism | Source pointer |
| --- | --- | --- |
| ts.hocon | `resolvingConcats` WeakSet of `ConcatPlaceholder` nodes currently mid-resolution + `resolvingFieldPath` stack | `src/internal/resolver/substitution-resolver.ts` (`resolvingConcats`, `resolvingFieldPath`) |
| rs.hocon | `resolving_field_path: Vec<String>` + `is_owner` guard (current field-path equals subst path) | `src/resolver/substitution_resolver.rs` (`resolving_field_path`, `is_owner`) |
| go.hocon | AST-node pointer identity (`sp == s` between resolving substitution pointer and found substitution pointer) | `internal/resolver/resolver.go` (`sp == s` comparison) |

Each impl's mechanism is **strictly narrower** than path-equality — it correctly excludes the "external lookup of a self-ref'd field" case that path-equality misfired on. The choice between mechanisms is a per-impl architectural fit decision (WeakSet suits a closure-heavy fold; pointer-identity suits a single-root AST; `is_owner` suits a structurally-shared resolver). No mechanism is mandated; the E-item only mandates "narrower than path-equality" plus the regression fixtures below.

**o3co convention**: each impl MUST:

1. Use a self-ref detection mechanism that is strictly narrower than naive path-equality between the `${...}` subst path and the path-being-resolved. The three mechanisms above are reference implementations; novel mechanisms are acceptable if they pass the sr12–sr16 fixture set.
2. Pass sr12 + sr14 + sr15 + sr16 (Lightbend ground truth shown in expected JSON sidecars).
3. Pass sr13 (nested-external-ref + prior — the 2-axis combo of Bug #1 and Bug #2).

**The 4 bugs pinned by sr12–sr16** (cross-impl pre-fix matrix as of E14 introduction):

| Fixture | Input pattern | Expected | ts pre-fix | rs pre-fix | go pre-fix |
| --- | --- | --- | --- | --- | --- |
| sr12 | `foo.a = ${?foo.a}bar; foo.b = ${foo.a}` | `{"foo":{"a":"bar","b":"bar"}}` | ✅ | ❌ stack overflow | ✅ |
| sr13 | `foo.a = "x"; foo.a = ${?foo.a}bar; foo.b = ${foo.a}` | `{"foo":{"a":"xbar","b":"xbar"}}` | ❌ `xbarbar` | ❌ `xbarbar` | ✅ |
| sr14 | `a = "x"; a = ${?a}foo; b = ${a}` | `{"a":"xfoo","b":"xfoo"}` | ❌ `b="x"` (cache poll) | ❌ `b="x"` (cache poll) | ✅ |
| sr15 | `a = ${?a}1; a = ${?a}2` | `{"a":"12"}` | ❌ `a="2"` | ❌ `a="2"` | ❌ `a="2"` |
| sr16 | `b = ${a}; a = ${?a}foo` | `{"a":"foo","b":"foo"}` | ❌ `a="foofoo"` | ❌ `a="foofoo"` | ✅ |

**Notes on cross-impl behavior**:

- **Bug #1 (sr12)** caused a hard stack overflow in rs.hocon (and originally in ts.hocon, fixed as a side-effect of the chained-self-ref work in [ts.hocon#131](https://github.com/o3co/ts.hocon/issues/131) v1.5.2). go.hocon's pointer-identity mechanism is structurally immune. Per-impl fix scope: rs.hocon needs the most invasive change (look-back walker recursion guard); ts.hocon is already green.
- **Bug #2 (sr14)** affects ts and rs identically — the `b = ${a}` lookup resolves `a` against a cached prior-merge value (`"x"`) rather than the final post-concat value (`"xfoo"`). go.hocon's resolver structurally separates the prior-merge cache from the final-resolved cache, so this bug does not appear. Per-impl fix scope: ts/rs need cache-invalidation-on-concat-completion; go.hocon is green.
- **Bug #3 (sr15)** is the only universal failure — all 3 impls return `"2"` instead of `"12"`. The second assignment's `${?a}` does not see the first assignment's resolved `"1"`. This is likely a `prior_values` map population issue independent of the detection mechanism, so the cross-impl fix is expected to share a root cause and may be tractable as a single 3-PR cluster.
- **Bug #4 (sr16)** affects ts and rs identically — when `b = ${a}` resolves first (declaration order swap), `a` ends up over-expanded to `"foofoo"`. go.hocon's pointer-identity prevents the double-fold. Per-impl fix scope: same as Bug #2 (cache invalidation timing); go.hocon is green.

**Why an E-item rather than amending the spec inline**: The S13a.13 design spec at `.claude/superpowers/specs/2026-05-17-s13a-self-ref-lookback-design.md` is an internal-only artifact (not a normative spec exported to consumers); its decision #1 wording is preserved with an amendment-note appended. The cross-impl consumer-facing convention is recorded here as E14, parallel to how E8 records the value-position S8.6 reading. The S13a.13 spec-checklist.md row stays at its current state (it represents the canonical "no prior + self-ref → undefined" rule, which is unchanged); E14 adds the orthogonal detection-mechanism-flexibility convention plus the new fixture set.

**Out of scope**:

- **The "no prior + self-ref → UNDEFINED" core rule** of decision #2 is unchanged. E14 only amends decision #1 (the detection mechanism flexibility).
- **The sr01–sr11 fixture set** is unchanged; no behavior change to those cases.
- **Caching of short-circuited substitution results** (decision-track open question #2 in the original spec) is unchanged.

| Impl | Status | Test | Notes |
| --- | --- | --- | --- |
| ts.hocon | ✅ | sr12 ✅ / sr13 ✅ / sr14 ✅ / sr15 ✅ / sr16 ✅ ([ts.hocon#136](https://github.com/o3co/ts.hocon/pull/136)) | Fixed: `shouldFoldNested` gate removed, `resolveResObj` cache invalidation + escaped key (`stringSegmentsToKey`), `SubstPlaceholder.knownAbsent` sentinel + `foldOrSkipPrior` fold-to-sentinel. 20 unit tests added for `foldOptionalSelfRefAbsent` branches. |
| rs.hocon | ✅ | sr12 ✅ / sr13 ✅ / sr14 ✅ / sr15 ✅ / sr16 ✅ ([rs.hocon#124](https://github.com/o3co/rs.hocon/pull/124)) | Fixed: cycle handler + is_self_ref branch self-ref-loop guard (sr12); `resolve_res_obj` cache lifecycle + escaped key (sr14/16); `SubstPlaceholder.known_absent` sentinel + `#[non_exhaustive]` (sr15); `should_fold_nested` combined gate (Obj-Obj-subset OR Obj-non-Obj); resolver leaf-prior preferred over outer-nav for multi-segment self-refs (Round-3 regression fix). 10 unit tests for `fold_optional_self_ref_absent` branches. |
| go.hocon | ✅ | sr12 ✅ / sr13 ✅ / sr14 ✅ / sr15 ✅ / sr16 ✅ ([go.hocon#126](https://github.com/o3co/go.hocon/pull/126)) | Fixed: `knownAbsent` sentinel in `foldselfref.go` (sr15) + `findPrior(...)` consolidation for nested re-entrant path (sr13 regression from sr15); `containsKnownAbsentSentinel` / `rehydrateSentinel` extended to ArrayVal/ObjectVal containers with single-element rehydration (NOT splice-flatten — matches Lightbend immediate-resolve behavior). 45 unit tests for sentinel helpers + branch coverage. |
| py.hocon | ✅ | sr12 ✅ / sr13 ✅ / sr14 ✅ / sr15 ✅ / sr16 ✅ (`tests/conformance/test_conformance.py`) | The resolver is a port of ts.hocon's (`src/hocon/_internal/resolver/substitution_resolver.py`, `fold_self_ref.py` with the `known_absent` sentinel), so it carries the post-fix mechanism. |

**Fixtures**:

- `self-ref-lookback/sr12-nested-external-ref-no-prior.conf` — Bug #1 minimal
- `self-ref-lookback/sr13-nested-external-ref-with-prior.conf` — Bug #1 + prior combo (2-axis)
- `self-ref-lookback/sr14-cache-prior-external.conf` — Bug #2
- `self-ref-lookback/sr15-double-self-ref.conf` — Bug #3 (universal failure)
- `self-ref-lookback/sr16-external-before-self-ref.conf` — Bug #4 (order-dependent)

**Tracking issue**: [#27](https://github.com/o3co/xx.hocon/issues/27). **Companion to S13a.13** (decision #1 amendment); sr01–sr11 in the same fixture directory cover the unchanged S13a.13 normative cases.

See also [E23](#e23): the order fields are resolved in, and how a substitution cycle is broken (look-back first, then the innermost optional).

### E15 — Numeric VALUE JSON rendering: per-impl natural form accepted; differential harness compares semantically

**Source**: [#53](https://github.com/o3co/xx.hocon/issues/53) (follow-up to [#50](https://github.com/o3co/xx.hocon/issues/50)). After #50 closed the **leading-zero** invalid-JSON divergence (the only validity bug in the class), an empirical battery across all four engines revealed that numeric-VALUE JSON rendering still diverges in three orthogonal *cosmetic* dimensions — none of which affect the semantic value (`Number(...)` is identical across all four):

| input | go.hocon / ts.hocon (lexeme-preserve + #50 leading-zero canonicalization) | rs.hocon (`serde_json` + `ryu`) | Lightbend oracle (GSON `value.unwrapped().toString()`) |
| --- | --- | --- | --- |
| `1.0` | `1.0` | `1.0` | `1` *(integer-collapse)* |
| `1e3` | `1e3` | `1000.0` | `1000` |
| `100.00` | `100.00` | `100.0` | `100` |
| `-0.0` | `-0.0` | `-0.0` | `0` *(sign drop)* |
| `-0` | `-0` | `0` | `0` |
| `1e-300` | `1e-300` | `1e-300` | `1.0E-300` *(capital `E`, explicit `.0`, no `+`)* |
| `1.7976931348623157e+308` | (same) | (same with `e+`) | `1.7976931348623157E308` |

The three dimensions are: (a) **integer-collapse** of integral doubles (`1.0` → `1`); (b) **negative-zero** handling (`-0`, `-0.0` → `0`); (c) **scientific-notation format** (lowercase `e` vs Lightbend's `E`, optional `+` sign, presence of `.0`). Each is a stylistic choice each runtime's formatter makes (Go `strconv.FormatFloat('g', -1, 64)`, JS `Number.prototype.toString`, Rust `serde_json` + `ryu`, Java `Double.toString`). The differences are **technically fixable** in any impl with a few lines of custom format code, but the cost-vs-value math is poor: the affected outputs are produced *exclusively* by the cross-impl differential adapters (`_renderJSONForTest` / `RenderJSONForTest` / `examples/hocon-json` — explicitly test-only, name-encoded as not stable public API), and every divergence above produces valid JSON whose `Number(...)` parse yields the same f64 in all four engines.

**o3co convention**: each implementation MAY render numeric VALUE scalars in its language's natural shortest-round-trip canonical form. No byte-level alignment is required across the four engines for the cosmetic dimensions listed above. The **semantic value must round-trip identically** (`Number(rendered_a) === Number(rendered_b)` for any pair of engine outputs of the same source HOCON), and **the output must be valid JSON** (this is the line #50 fixed for the leading-zero class; this E-item does not relax it).

**Differential harness contract** (forward-looking — for `feat/differential-harness` when it merges): the harness MUST compare numeric leaf values **semantically**, not by byte-equality, so the per-impl format choices above do not produce false-positive divergence reports. Concretely: a leaf whose Lightbend oracle value is a JSON number (per `value.valueType() == NUMBER`) is compared by parsing both adapter outputs as f64 and asserting bit-equality of the parsed value (or both `NaN`); strings, booleans, nulls, arrays, and objects continue to compare by canonical-JSON byte-equality. The harness assertions in `xx.hocon/generate` (and any fuzz machinery in `feat/differential-fuzz`) carry this normalizer.

**Why an E-item rather than a per-impl fix**:

- All outputs are **semantically equivalent valid JSON** — no correctness bug, no parse failure, no value loss. The differences are textual style only.
- The render path is **test-only adapter API** (`_renderJSONForTest` and friends are explicitly named to encode "not stable public API"). The `Config` getters (`GetString` / `GetInt64` / etc.) and string-coercion (`"x"${num}`) are governed by S10.11 and are unaffected — `GetString("023")` returns `"023"` (lexeme) in all impls; this E-item is strictly about the JSON serializer used by the differential harness.
- Forcing byte convergence on all three dimensions would require either replicating Java's `Double.toString` format in Go/Rust/JS (high engineering for low value) or moving Lightbend off GSON's default in the oracle (changes the oracle's stable behavior for a non-correctness reason). Neither serves real users.
- The "Lightbend authority" rule is read here as **semantic-level** (the same f64 value, the same JSON number type), not **byte-level format trivia** (the choice of `e` vs `E`).

**Out of scope**:

- The #50 leading-zero canonicalization (`023` → `23`, etc.) is a **validity fix** (the pre-fix output `{"b":023}` was invalid JSON, not just stylistically divergent). It is unchanged by this E-item and remains required of all impls.
- This E-item does **not** affect any impl's `getString` / `getInt` / `unmarshal` / string-coercion behavior. S10.11 lexeme preservation in those paths is unchanged.
- This E-item does **not** sanction divergence on the **classification** of a lexeme as number vs. string (e.g. `a = 023` must be classified as a number in all impls — that is part of E8 / S8.6). It governs only the **rendering** of an already-classified numeric scalar to JSON.

| Impl | Status | Notes |
| --- | --- | --- |
| ts.hocon | ✅ | `renderHoconAsJSON` (`src/config.ts`): leading-zero canonicalized (#50); other forms emitted from lexeme via `JSON_NUMBER_RE` validity gate. |
| rs.hocon | ✅ | `examples/hocon-json.rs`: `serde_json` (`ryu`) shortest round-trip; preserves int/float distinction (`1.0` → `1.0`). |
| go.hocon | ✅ | `writeValJSON` (`config.go`): leading-zero canonicalized (#50); other forms emitted from lexeme; `ParseFloat`-validity gate. |
| py.hocon | ✅ | `_render_hocon_as_json` (`src/hocon/config.py`): leading-zero canonicalized (#50) by `_normalize_leading_zero_number`; other forms emitted from lexeme via a `_JSON_NUMBER_RE` validity gate (the ts.hocon scheme). |

**Fixtures**: `leading-zero-value/lzv01-int-float-negative.conf` (the #50 fixture) pins the **validity-required** subset of numeric rendering (leading-zero canonicalization, agreed byte-for-byte across all four engines). No additional fixtures are added for the cosmetic divergences above — by construction the four engines disagree on byte-form here, so a byte-pinned expected JSON would arbitrarily privilege one engine. The differential harness's semantic-equivalence normalizer is the assertion mechanism for the cosmetic subset.

**Tracking issue**: [#53](https://github.com/o3co/xx.hocon/issues/53).

<a id="e16"></a>
### E16 — Superseded delayed-merge stack entries resolve only when the winning value can merge with them

**Source**: [#67](https://github.com/o3co/xx.hocon/issues/67). Two harvested fixtures exercise the same machinery from opposite sides. With the 1.4.6 oracle the reference implementation and the four siblings split in **opposite directions on each**; with 1.4.9 they agree on the second:

| Fixture | Winning value for the path | Lightbend 1.4.6 | Lightbend 1.4.9 | go / rs / ts / py |
| --- | --- | --- | --- | --- |
| `harvested/mikai233-hocon-rs/object6.conf` | `a = {}` — an **object** | `b = [1, 2, "hello"]` | `b = [1, 2, "hello"]` | `b = [1, 2, {}]` |
| `harvested/pushcorn-hocon-parser/delayed-merge/test.conf` | `sub = [ ${will.be.overwritten} ]` — an **array** | `UnresolvedSubstitution: ${sub} was part of a cycle` | `sub = [10]`, `merged_array = [10, 5, 6]` | `sub = [10]`, `merged_array = [10, 5, 6]` |

**Update 2026-11-28 ([#121](https://github.com/o3co/xx.hocon/issues/121), oracle 1.4.6 → 1.4.9):** Lightbend 1.4.7 and later stop walking a merge stack once the merged value can no longer take fallbacks (lightbend/config#839). They also skip a lower object entry once every one of its keys is shadowed by the entries above. 1.4.7 got there by pruning shadowed keys one at a time; 1.4.8 (lightbend/config#846) stopped pruning partly shadowed objects but kept the whole-object skip (`ConfigDelayedMerge.resolveSubstitutions`). Measured on 1.4.9. The dead-stack case now resolves exactly as the convention below requires. **The dead-stack divergence is withdrawn.** The convention is unchanged. Its dead-stack half now matches the reference. Its live-stack half matches the reference for the fixtures' key names, but Lightbend resolves fields in HashMap order and its answer changes with them (see Status). The four siblings remain wrong on the live-stack half.

Described as a *mechanism*, the 1.4.6 split was symmetric: Lightbend engaged the superseded entries of a path's merge stack in both cases (resolving through them in the first, erroring on them in the second), and the siblings shortcut past them in both. 1.4.7+ shortcuts the dead stack too. The triage nevertheless lands **differently on the two cases**, because a consistent mechanism does not make both of its outcomes derivable. What decides reachability is the winning value's type:

- **Object winner → the stack below is live.** HOCON merge is defined between objects, so `a = {}` cannot be known to replace `a = ${b}` until `${b}` has been resolved and found to be a non-object. Resolving it engages `b += ${a}`, which forms the a↔b cycle, and HOCON.md §Self-Referential Substitutions then requires that "when this would create a cycle, when possible the cycle **must** be broken by looking backward only" — reaching `a = ${a}` and below it `a = hello`. Hence `b = [1, 2, "hello"]`, after which the resolved array does not merge with `{}` and `a = {}` stands. Every step follows spec text: **Lightbend is right (for these key names), the four siblings are wrong.**
- **Array or scalar winner → the stack below is dead.** Arrays and scalars replace rather than merge, so `sub = [ ${will.be.overwritten} ]` discards the earlier `sub = [ ${sub} ]` and `sub = [ ${sub}, 4 ]` outright. Those entries are unreachable, the self-references inside them are unreachable, and no cycle exists to detect. `sub = [10]` is derivable; Lightbend's error is not, and is best explained as its resolver evaluating stack entries before discovering they are discarded. Here **the four siblings are right and Lightbend 1.4.6 was wrong**; Lightbend 1.4.7+ agrees (measured on 1.4.9).

**o3co convention**: a superseded entry of a path's merge stack participates in substitution resolution — and therefore in cycle detection — **if and only if the winning value for that path can merge with it**: the winning value is an object, or a not-yet-resolved substitution that may still resolve to one. When the winning value is an array or a scalar, the entries below it are discarded without being resolved, and substitutions occurring only inside discarded entries never participate in cycle detection.

Two consequences each implementation must satisfy:

1. **Live stack**: a cycle reached through it MUST be broken by lookback, not reported as an error. The false-positive `circular reference` / `circular substitution` that all four impls raise on `a = hello; a = ${b}; b = ${a}; a = {}` (probe P2 in #67) violates the spec MUST quoted above and is a bug on its own terms — it is not part of the divergence this E-item sanctions.
2. **Dead stack**: no error may be raised on account of substitutions appearing only in discarded entries.

**Which entries below an object winner are evaluated (decided in the #67 window; Lightbend 1.4.10; [resolution-model.md](resolution-model.md) §3.2 W1/W2, §5.5):** every entry below an object winner is evaluated, top down, until the merged value can no longer take fallbacks. The one exception: an object entry whose every key is already held by a value that ignores fallbacks is skipped without being evaluated.

- A partly shadowed entry, a matching key that still merges, a non-object middle entry, and a concatenation below the object are all evaluated. An error in any of them is an error of the config.
- A substituted object does not carry the ignoresFallbacks of its source key, so the receiver's earlier entries stay live under it (§5.5).
- The suite reads 051 and 067 as never evaluated. They are errors here, as in Lightbend 1.4.10.

| input | result (Lightbend 1.4.10 and o3co) | rule |
| --- | --- | --- |
| `p = {a: ${y}}` / `p = ${x}` / `x = {a: 42}` (y undefined) | `p = {a: 42}` | fully shadowed lower object entry skipped (W2; zig-hocon 031, #126) |
| `p = {a: ${y}, b: 1}` / `p = ${x}` / `x = {a: 42}` | error | a partly shadowed entry is evaluated, so the hidden `${y}` is reached |
| `p = {a: {old: 1}}` / `p = ${x}` / `x = {a: {new: 2}}` | `p.a = {new: 2, old: 1}` | a matching key whose value still merges (S7.5) does not shadow it |
| `p = {a: 1}` / `p = [${z}]` / `p = {b: 2}` (z undefined) | error | a non-object middle entry is evaluated (S7.6) |
| `x = s` / `c = [1] ${x}` / `c = { a = 1 }` (zig 051) | `WrongType` | the concatenation below the object winner is evaluated; text after a list is an error (E5, lightbend/config#862) |
| `a = ${r}x` / `r = { y = 1 }` / `a = { helper = 0 }` (zig 067) | `WrongType` | the same for a text concatenation after a substituted object |
| `r = null` / `r = { y = 1 }` / `a = { x = ${missing} }` / `a = ${r}` (zig duplicate-keys 015) | error | `${r}` is an object that no longer ignores fallbacks, so `a`'s earlier entry is evaluated (resolution-model §5.5; 1.4.9 skipped it) |


The control probe P1 (`a = ${b}; b = {x: 1}; a = {y: 2}` → `{x:1, y:2}`) already passes in all five engines and is what establishes that a later object genuinely may need to merge through a substitution; it is the premise the live-stack half rests on.

**Relationship to the "Lightbend as interpretation authority" posture**: with the 1.4.6 oracle, this E-item produced the first entry in [`differential/known-divergences.json`](../differential/known-divergences.json) (`h3-dead-stack-array-winner`). The entry was deliberately narrow. The authority rule is read as *Lightbend decides what the spec means where the spec is open*. It does not extend to behaviour contradicting a rule the spec states outright: that arrays replace rather than merge is not an open question. Aligning to 1.4.6 on the dead-stack case would have meant all four libraries rejecting configurations that contain no cycle under any reading. The entry was withdrawn with the 1.4.9 oracle. Its minimal input in fact never diverged, because a resolved `[ 10 ]` drops the entries below it at parse time.

**Status** — fixed in all four implementations in v1.15.0, whose resolver follows [resolution-model.md](resolution-model.md) ([#67](https://github.com/o3co/xx.hocon/issues/67) / [#125](https://github.com/o3co/xx.hocon/issues/125)). Lightbend resolves fields in HashMap order, so its own object6 / P2 answers depend on key names; the order is decided by [E23](#e23). Dead-stack half: no divergence since the 1.4.9 oracle. Up to v1.14.x all four gave `b = [1, 2, {}]` for object6 and a false cycle error for P2. The object6 and P2 cells were measured on the published v1.15.0 packages; the delayed-merge cells come from the harvested-corpus tests.

| Impl | object6 (live stack) | P2 (lookback cycle-break) | delayed-merge (dead stack) |
| --- | --- | --- | --- |
| go.hocon | ✅ `b = [1, 2, hello]` | ✅ `a = {}`, `b = hello` | ✅ `sub = [10]` |
| ts.hocon | ✅ `b = [1, 2, hello]` | ✅ `a = {}`, `b = hello` | ✅ `sub = [10]` |
| rs.hocon | ✅ `b = [1, 2, hello]` | ✅ `a = {}`, `b = hello` | ✅ `sub = [10]` |
| py.hocon | ✅ `b = [1, 2, hello]` | ✅ `a = {}`, `b = hello` | ✅ `sub = [10]` |

**Fixtures**:

- `testdata/harvested/mikai233-hocon-rs/object6.conf` — live-stack case. `object6-expected.json` encodes the required answer, and all four implementations give it since v1.15.0.
- `testdata/harvested/pushcorn-hocon-parser/delayed-merge/test.conf` — dead-stack case. Since the 1.4.9 oracle, its expected output is `test-expected.json` (`sub = [10]`), which the four impls already produce. The 1.4.6 `.error` sidecar and its `test.divergence.md` are removed.
- Differential seed corpus group H (`generate/src/main/java/CorpusGenerator.java`): `h1-live-stack-lookback-cycle-break` (P2) and `h2-live-stack-object-winner` (object6) are action items and are **not** suppressed; `h3-dead-stack-array-winner` stays as a trivial dead-stack control. All five engines agree on it, and it needs no suppression. Its winner `[ 10 ]` is already resolved, so it never builds a delayed merge. A discriminating case needs an unresolved winner (`sub = [ ${sub} ]` / `sub = [ ${x} ]` / `x = 10` errors on 1.4.6 and resolves on 1.4.9); that is a follow-up.

**Out of scope**:

- The forward-looking final-value rule itself is unchanged. This E-item governs only which superseded entries are reachable, not how the winning value is chosen.
- Self-reference lookback within a single field (S13a.13 / E14, fixtures sr01–sr16) is unchanged; E16 concerns lookback reached *across* fields through a live merge stack.
- Comment or formatting preservation, and the `+=` desugaring itself (`b += x` ≡ `b = ${?b} [x]`), are untouched.

**Tracking issue**: [#67](https://github.com/o3co/xx.hocon/issues/67).

### E17 — Env-var fallback also consults the prefixed base; Lightbend consults only the unprefixed one

**Source**: [#55](https://github.com/o3co/xx.hocon/issues/55), deferred out of the [#22](https://github.com/o3co/xx.hocon/issues/22) cluster (Decision 6) to keep E6's cross-source wording from over-claiming parity on env-base ordering.

When a substitution originates in an included file it is relativized, so `${a.b}` inside a file mounted at `foo` carries `prefixLen = 1` and has two possible env-var names: the **full** base `foo.a.b` and the **bare** base `a.b`. Lightbend consults only the bare one (`ResolveSource.java::lookupSubst`); all four o3co implementations consult both.

**Measured** at v1.12.0 via the differential adapters (registry builds), with `foo { include "child.conf" }` and `child.conf` = `v = ${a.b}` / `v = ${a.b[]}`, setting the full and bare env names independently:

| form | go.hocon | rs.hocon | ts.hocon | py.hocon | Lightbend 1.4.6 |
| --- | --- | --- | --- | --- | --- |
| scalar `${a.b}` | `[bare, full]` → **fixed to `[full, bare]`** | `[full, bare]` | `[full, bare]` | `[full, bare]` | bare only |
| list `${a.b[]}` | `[full, bare]` | `[full, bare]` | `[full, bare]` | `[full, bare]` | bare only |

With only the full name set, all four resolve it; Lightbend would leave the substitution unresolved. The Lightbend column is the source reading cited in #55 (`ResolveSource.java`), not re-measured here — the other four columns are measured.

Two axes, decided differently:

1. **Consulting the prefixed base at all** — accepted as an o3co divergence. POSIX env-var names match `[A-Za-z_][A-Za-z0-9_]*`, so a name like `foo.a.b` cannot be set from a shell and the prefixed candidate always misses when the environment comes from one. The divergence is reachable only through a programmatic `setenv` with a dotted name or an API-injected environment (`ParseOptions.env` in ts/rs). Removing the lookup would be a behaviour change with no shell-reachable beneficiary, so the lookup stays and is documented here.
2. **The order within the pair** — *not* accepted. go.hocon alone put bare first for the scalar form, disagreeing both with its own list form and with the other three. That is an internal asymmetry rather than an interpretation, and it is fixed rather than recorded (see status below).

**o3co convention**: when `prefixLen > 0` and config lookup misses in both the prefixed and original-path scopes (S14c.2), an implementation MAY consult env-var names built from either base. When it consults both, the order MUST be **full base first, then bare base**, uniformly for the scalar `${X}` and list `${X[]}` forms. Config exhaustion still runs before any env-var lookup — E17 governs only the ordering *within* the env-var stage and does not relax E6.

| Impl | Status | Notes |
| --- | --- | --- |
| ts.hocon | ✅ | `substitution-resolver.ts` — full then bare, both forms. |
| rs.hocon | ✅ | `substitution_resolver.rs` — full then bare, both forms. |
| py.hocon | ✅ | Symmetric with ts/rs. Not covered by #55's original table, which predates py.hocon. |
| go.hocon | ✅ | List form was already full-first. Scalar form moved from bare-first to full-first in [go.hocon#188](https://github.com/o3co/go.hocon/pull/188); the bare-base env lookup now sits after the full-base one instead of inside the S14c.2 original-path block. |

**Fixtures**: none. Pinning this needs an env-injection mechanism the fixture corpus does not have — the generator and the conformance runners resolve against the ambient process environment, and a fixture that depends on dotted env names being set would not reproduce. If the differential harness gains per-case env injection, `ev`-style cases for both bases become possible; until then the matrix above is the record.

**Out of scope**: precedence of config-defined values over env vars (that is E6 / #22, closed) and S13c.5 (a list-suffix substitution must not fall back to the bare *scalar* env var), both unchanged.

**Tracking issue**: [#55](https://github.com/o3co/xx.hocon/issues/55).

### E18 — HOCON emitter (`RenderHOCON` / equivalent): round-trip contract and quoting rules

**Source**: [#74](https://github.com/o3co/xx.hocon/issues/74) (HOCON emitter + reverse conversion). The Lightbend spec defines no emitter, so the whole surface is an o3co convention — first implemented in go.hocon (`Config.RenderHOCON()`, v1.11.0, consumed by hocon2 v0.7.0's `*2hocon` CLIs), then ported to ts/py/rs for parity.

**The correctness contract is the round trip, not the byte format**: for a resolved, data-only config, `parse(render(tree))` MUST yield a value tree identical to `tree`. Byte-for-byte output is deliberately unpinned so implementations can improve formatting without breaking parity; the shared corpus below compares trees, never text.

Decisions (all four implementations MUST agree):

1. **Input domain**: a resolved config holding only data (objects / arrays / string / number / boolean / null) — exactly what `FromMap` and the format adapters produce. An unresolved placeholder is an **error**; substitutions have no textual round trip through a value tree. Source comments are not represented.
2. **Layout**: the root object's fields are emitted without enclosing braces; nested objects as `key { … }` (never dotted paths); arrays newline-separated inside `[ … ]`; two-space indent. Empty containers render `{}` / `[]`.
3. **Keys**: bare iff the key matches `^[A-Za-z0-9_-]+$` AND is not the word `include`; otherwise the JSON-quoted form. (Dots must quote — a bare dot would nest; bare `include` at the start of a key is reserved by every conformant parser, Lightbend included, so it must quote to round-trip.)
4. **Strings**: bare iff the value matches `^[A-Za-z][A-Za-z0-9_-]*$` AND is not a boolean/null keyword (`true/false/null/yes/no/on/off`, case-insensitive); everything else is quoted so it re-parses as a string — `"8080"` stays a string, `${…}` look-alikes stay literal (S13.5). Numbers, booleans and null emit raw.
5. **Triple-quoting**: a string containing LF is triple-quoted only when that is unambiguous — no C0 control other than LF and TAB anywhere (so no CR), no embedded `"""`, and no trailing `"`; otherwise it falls back to the escaped double-quoted form. That form escapes `\"` and `\\`, writes the C0 controls with short forms where JSON has one (`\b \f \n \r \t`) and every other U+0000–U+001F as `\u00xx` (lowercase hex, as Lightbend's `renderJsonString` does), and leaves all other characters verbatim, DEL and C1 included. The escaping is a **correctness** rule: S1.2.4 makes a raw C0 control inside a double-quoted (non-triple) string a parse error, so a verbatim one would not re-parse ([#130](https://github.com/o3co/xx.hocon/issues/130)). A key that cannot be bare (decision 3) always takes this escaped form and is **never** triple-quoted, even when it contains LF: the rs, ts and py parsers before 1.15.0 reject a triple-quoted key ([#207](https://github.com/o3co/xx.hocon/issues/207)), so they could not read it back (rt11 pins LF keys). Every parser now preserves CR verbatim inside triple quotes per S9.2 (go normalised CRLF to LF until 2026-08-19, matching neither Lightbend nor its siblings — fixture tq04 pins the verbatim behaviour), so the no-CR guard is a readability choice, not a losslessness requirement: an invisible raw CR inside triple quotes is ambiguous to human readers and editors. The wider guard against every C0 control other than LF and TAB is the same readability choice. Raw controls inside triple quotes are **valid** HOCON (S9.1 keeps them verbatim; Lightbend 1.4.9 accepts NUL, U+0001 and U+001F there), so a parser MUST NOT reject them; the emitter simply does not produce them. Note the leading-newline case round-trips **only because of the S9.2 fix** (the pre-2026-08-18 ts/py/rs lexers stripped it).
6. **API naming**: go `RenderHOCON()`, ts `renderHocon()`, py `render_hocon()`, rs `render_hocon()`.

**Round-trip corpus**: [`testdata/emitter-roundtrip/`](../testdata/emitter-roundtrip/) (rt01–rt11) holds JSON value trees; each implementation's runner loads a tree via its `FromMap` equivalent, renders, re-parses, and compares canonical trees. Numbers in the corpus stay within 2^53 so every host parses the JSON identically; integer-bound behaviour is per-impl-tested instead. The corpus deliberately includes the sharp edges: leading-newline / trailing-quote / embedded-`"""` / CR strings (decision 5), keyword and numeric strings (decision 4), quoted-key shapes incl. the empty key (decision 3), substitution look-alikes, and C0 controls in values and keys, single- and multi-line, incl. a key that needs quoting only because of a control character and keys containing LF (rt11, decisions 3 and 5).

| Impl | Status | Notes |
| --- | --- | --- |
| go.hocon | ✅ | `Config.RenderHOCON()` since v1.11.0; corpus runner in go#195; include-key quoting + the S9.2 CRLF lexer fix in go#196. Decision 5's C0 escaping ([#130](https://github.com/o3co/xx.hocon/issues/130)) since v1.15.0 ([go.hocon#217](https://github.com/o3co/go.hocon/pull/217)). |
| ts.hocon | ✅ | `Config.renderHocon()` (ts#192), corpus rt01–rt11 green. Decision 5's C0 escaping ([#130](https://github.com/o3co/xx.hocon/issues/130)) since v1.15.0 ([ts.hocon#237](https://github.com/o3co/ts.hocon/pull/237)). |
| py.hocon | ✅ | `Config.render_hocon()` (py#42), corpus rt01–rt11 green. Decision 5's C0 escaping ([#130](https://github.com/o3co/xx.hocon/issues/130)) since v1.15.0 ([py.hocon#61](https://github.com/o3co/py.hocon/pull/61)). |
| rs.hocon | ✅ | `Config::render_hocon()` (rs#177), corpus rt01–rt11 green; unresolved errors keep the `is_not_resolved()` prefix convention. Decision 5's C0 escaping ([#130](https://github.com/o3co/xx.hocon/issues/130)) since v1.15.0 ([rs.hocon#198](https://github.com/o3co/rs.hocon/pull/198)). |

### E19 — Overflowing float literals are a parse error (deliberate divergence from Lightbend)

**Source**: [#97](https://github.com/o3co/xx.hocon/issues/97) (posture decision B), measured 2026-08-20 on the v1.13.0 releases + Lightbend 1.4.6.

**Rule**: a numeric literal whose magnitude overflows the double range (`1e999`, `-1e999`, `2.5e999`) is a **parse error** in all four implementations, reported at the literal's position with the go-shaped message `invalid float "<lexeme>"`. Underflow (`1e-400`) reads as `0` — that half matches Lightbend and is not a divergence. A quoted `"1e999"` stays a string, and `Infinity` / `NaN` remain ordinary unquoted strings (HOCON has no such literals).

The rule is keyed on the lexeme's **value**, not its spelling: an integer-form literal beyond the double range (409 digits) errors identically. This is deliberate even for py, whose unbounded `int` could represent such a lexeme exactly (Copilot review on py#45 surfaced the trade-off) — ts and rs cannot hold the value, go rejects it far earlier (int64), and accepting it would make py the lone engine with a numeric answer. Lightbend does not reach Infinity here: an integer-form run that overflows `long` falls back to unquoted text, so the 409-digit literal is a **string** in Lightbend (measured on 1.4.6, 2026-10-16; an earlier version of this note said Lightbend fell back to `parseDouble`, which is wrong). For integer-form literals E19 is therefore a divergence from Lightbend's string answer as well as from Infinity. The band *below* the double range, where the four value models genuinely differ (see **Out of scope** below for the current per-impl answers), is [#99](https://github.com/o3co/xx.hocon/issues/99), not E19.

**Why we diverge**: Lightbend admits the literal as a NUMBER holding `Infinity`, but the value cannot survive any exit from the model:

- Lightbend's own `render()` emits `"Infinity"`, which re-parses as a **STRING** — the authority silently changes the value's type on its own round trip (measured on 1.4.6).
- The E18 emitter contract (`parse(render(tree))` ≡ `tree`) is unsatisfiable for it, for every implementation.
- Canonical JSON cannot carry it: rs's serde path silently degraded it to `null` (the renderer gap that surfaced this issue); GSON refuses to serialize a non-finite double outright.

Erroring at the parse is the honest answer (the same principle as F0.6 on the adapter side), and go has always done so via `strconv.ParseFloat`'s range error with no measured fallout.

**Measured before the fix** (core, `a = 1e999`): Lightbend `Infinity` (NUMBER) / go parse error / ts `Infinity` / py `inf` / rs `inf`, degrading to `null` in canonical JSON.

| Impl | Status | Notes |
| --- | --- | --- |
| go.hocon | ✅ | Always errored (`internal/parser/parser.go` TokenFloat validation); pinned by `internal/parser/error_paths_test.go` `TestParseSingleValue_InvalidFloat`. |
| ts.hocon | ✅ | ts#194 — `scalarValueType` finiteness check; `tests/e19-float-overflow.test.ts`. |
| py.hocon | ✅ | py#45 — `_scalar_value_type` finiteness check; `tests/test_e19_float_overflow.py`. |
| rs.hocon | ✅ | rs#182 — `parse_scalar_value` finiteness check; `tests/e19_float_overflow_test.rs`. Both serde deserializers additionally refuse a non-finite `f64` loudly (defense in depth for programmatically constructed scalars, which the parser cannot reach). |

**Fixtures**: none in the shared corpus — structurally impossible, not an omission. The generator derives sidecars from Lightbend, and Lightbend parses both forms successfully, so an `ERROR_CONFS` entry would trip the UNEXPECTED-SUCCESS safety net. Beyond that, the two forms fail for different reasons: for the float form (`1e999`) a success sidecar cannot be written either (Lightbend's value is Infinity and GSON refuses non-finite doubles); for the integer form (409 digits) a success sidecar could be written (Lightbend returns a string, which serialises normally) but it would pin Lightbend's string, the opposite of the required o3co parse error. The per-impl tests above are the pins. The JSON5 **adapter** edges are separately pinnable — all four adapters agree (`1e-400` → `0`, `1e999` → error per F0.6, aligned since rs.hocon#180) — and can now get `fi` fixtures: the differential harness pins all four adapters to 1.14.0 (#114), which includes the rs 1.13.1 adapter-parity fix.

**Out of scope**: integer-form literals beyond int64 (`9223372036854775808`) — go rejects them (`invalid int`, from its TokenInt/int64 validation), rs reads a double, and ts / py keep the integer; Lightbend reads them as a **string** (its integer-form run goes through `Long.parseLong` only, measured on 1.4.6 — this corrects an earlier "falls back to a double"). A distinct divergence with its own trade-offs (silent precision loss vs. rejecting Lightbend-valid input), tracked separately at [#99](https://github.com/o3co/xx.hocon/issues/99).

### E20 — Unit arithmetic is exact decimal (duration: deliberate divergence from Lightbend; bytes: Lightbend parity)

**Source**: [#102](https://github.com/o3co/xx.hocon/issues/102) (typed integrations read unit values). py.hocon#46's Copilot review found that `1.001s` read as `1000.9999999999999` ms, so an int-typed field refused it. A cross-impl check showed that all four engines, and Lightbend itself, compute fractional durations in binary floating point. The user decided on 2026-10-15 to compute them exactly.

**Rule**: the numeric part of a unit value is read from its source text as an **exact decimal**, and the multiplication by the unit is exact. This covers a string with a unit (S18.2), a string with no unit (S18.4), and a number value (S18.1); for a number value, the "source text" is the literal as written, as Lightbend reads it.

- **Duration (S19)**: the result is the exact product. `1.001s` is `1001` ms (`1001000000` ns) and `2.3h` is `8280000` ms. An implementation with an integer-nanosecond type (go `time.Duration`, rs `std::time::Duration`) truncates toward zero only at the nanosecond after the exact product. An implementation that returns a float in a requested output unit (ts, py) rounds once, at the end, to the nearest double.
- **Byte size (S21)**: exact product, then truncate toward zero (Lightbend `BigDecimal.toBigInteger`), then convert to the requested output unit, rounding once. `1.0009kB` is `1000` bytes, not the `1001` that rounding (half-up or half-even) gives. `1.001kB` is `1001`, not the `1000` that a float-then-truncate path gives (`1.001 * 1000` is `1000.9999999999999` in binary64).
- **Period (S20)** is integer-only and unaffected.
- Integer-form values are already exact where the unit factor is an integer (go, rs, py). Where it is not, they take the exact path too: ts multiplies by float factors for sub-millisecond units and divides by the output unit, so `9us` reads as `0.009000000000000001` ms today.
- Results below one nanosecond depend on the representation: go and rs truncate at the nanosecond (`1.5ns` is 1 ns), while ts and py keep a fraction in the output unit (`1.5e-6` ms). py's `timedelta` target rounds again, half-even to the microsecond. No fixture pins this.
- Every unit is covered, including the ones beyond 2^63 bytes (`ZB`, `YB`, `Zi`, `Yi`, and the single letters `Z` / `z` / `Y` / `y`): they must take the exact path too, or overflow.

**Why we diverge (duration only)**: Lightbend 1.4.6 `SimpleConfig.parseDuration` takes the non-integer path `(long)(Double.parseDouble(numberString) * units.toNanos(1))`, which gives `1000999999` ns for `1.001s`. That is the binary representation of 1.001, not the value the config author wrote. Lightbend's own `parseBytes` multiplies with `BigDecimal` for exactly this reason. E20 applies the same exactness to durations. The divergence only appears in values with a fractional part, and it is the floating-point rounding error of the product. That is about a nanosecond below 2^53 ns (about 104 days), and it grows with magnitude, to roughly a microsecond near the `long` ceiling (`99999.999999999d` is 640 ns off). No implementation may rely on a bound.

**Exponent forms (S18.2 / S18.4 / S18.1)** (added 2026-10-16): the number part of a unit value is a full number, exponent included. Lightbend reads it with `Double.parseDouble` (durations) or `BigDecimal` (byte sizes), so `"1e+5ms"` is 100000 ms, `"1.5e2s"` is 150 s, `"1E3"` is 1000 ms, `t = 1e3` is 1000 ms, `"1e-3s"` is 1 ms, `"1e3kB"` is 1000000 bytes, and `"2E2KiB"` is 204800. E20's exact arithmetic applies unchanged: the mantissa digits and the exponent give an exact decimal. An implementation must not materialise a huge power of ten to compute it: an exponent that puts the value past the representation is E21 overflow (durations) or out of range (byte sizes, S21.4). A tiny value may short-circuit to 0 only where the exact result is guaranteed to come out as 0 in that implementation's representation: after truncation for integer representations (go / rs nanoseconds, byte sizes everywhere), or after the single rounding to a double for float output (ts / py). `"1e-3ns"` is 0 in go / rs but 1e-9 ms in ts / py, and a value just below the smallest positive double can still round to it, so the short-circuit bound has to be taken below the representation's own rounding threshold, not at the smallest unit. Invalid numbers stay errors (`"1e3.5ms"`, unit `e` in `"1e3e"`). Periods stay integer-only (`"1e2d"` is an error, as in Lightbend). One JVM quirk is not adopted: `Double.parseDouble` accepts a trailing `d` / `f` type suffix, which makes Lightbend's `getBytes("1e2d")` read 100 bytes; that suffix is not a unit and stays an error. Before this, all four implementations rejected exponent forms in unit values (measured 2026-10-16); with it, the marker caveat about exponent-form NUMBER literals no longer applies (the getter now reads `1e3` and `0.0000001` too). Fixtures: ud14–ud20, ub09–ub13.

**Number values (S18.1)**: Lightbend's single-value `getDuration` turns a NUMBER back into its text and parses it like a string, so `t = 1.001` takes the same float path as ud11 (1000999 ns; E20: 1001000 ns). Only the list getter `getDurationList` takes `longValue()` milliseconds (`[1.001]` is `[1000000]` ns). For byte sizes, `getBytes` on a NUMBER takes `longValue()`, which truncates toward zero, the same answer as E20 (parity). Measured on 1.4.6 with OpenJDK 21 on 2026-10-15.

**Lightbend values**: derived from the 1.4.6 source (the same formulas the existing ud05 / ub03 notes cite). The number-value path above and E21's overflow cases were measured on 1.4.6 (2026-10-15); a `generate/` probe should pin them before any sidecar relies on them.

| Impl | Duration | Bytes | Notes |
| --- | --- | --- | --- |
| go.hocon | ✅ | ✅ | [go.hocon#200](https://github.com/o3co/go.hocon/pull/200): one helper `truncProduct` (`math/big.Rat`) for fractional durations and bytes, including the Z/Y units. `e20_exact_unit_arithmetic_test.go`, `spec_s18_units_default_test.go` (ud09–ud11, ub07–ub08). |
| ts.hocon | ✅ | ✅ | [ts.hocon#203](https://github.com/o3co/ts.hocon/pull/203): exact BigInt path, rounded once in the output unit (`src/internal/exact-ratio.ts`). Integer sub-ms units are exact too (`9us` is 0.009 ms). `tests/e20-exact-unit-arithmetic.test.ts`, `tests/s18-units-default.test.ts`. |
| py.hocon | ✅ | ✅ | Duration: [py.hocon#46](https://github.com/o3co/py.hocon/pull/46). Bytes: [py.hocon#47](https://github.com/o3co/py.hocon/pull/47), exact product, truncated, then one rounding in the output unit (`B` returns `int`). `tests/test_units_default.py`. |
| rs.hocon | ✅ | ✅ | [rs.hocon#186](https://github.com/o3co/rs.hocon/pull/186): `units::decimal`. Unquoted NUMBER bytes go through the same reader (`b = 1.5` is 1). `tests/units_default_test.rs`. |

**Fixtures**: `testdata/hocon/units-default/ud09` (`1.001s`), `ud10` (`2.3h`), `ud11` (`1.001`, no unit), `ub07` (`1.0009kB`, truncation, not rounding), `ub08` (`1.001kB`, exactness before truncation). These cells include the exponent-form extension below (2026-10-16): all four rejected exponent forms when it was added, and [go.hocon#209](https://github.com/o3co/go.hocon/pull/209), [ts.hocon#215](https://github.com/o3co/ts.hocon/pull/215), [py.hocon#53](https://github.com/o3co/py.hocon/pull/53) and [rs.hocon#190](https://github.com/o3co/rs.hocon/pull/190) closed it in the v1.14.0 window (ud14–ud20 / ub09–ub13, plus `"1e-3e"` read with the exa unit). One representation difference remains by design: `"1E"` (2^60 bytes) is an overflow in ts / py, whose byte sizes stop at 2^53 − 1, and 1152921504606846976 in go / rs, as in Lightbend. Before the per-impl PRs, every implementation failed at least one: go / rs duration failed ud09–ud11, ts duration ud09 / ud10, go / rs bytes ub08, ts / py bytes ub07. All four now pass all five. They follow the units-default convention: the expected value is stated in the file and asserted by each impl's units-default test. There is no Lightbend sidecar, because ud09 / ud10 are deliberate divergences.

### E21 — A duration the implementation cannot represent is an error (deliberate divergence from Lightbend)

**Source**: [#102](https://github.com/o3co/xx.hocon/issues/102). Found during the go E20 work ([go.hocon#200](https://github.com/o3co/go.hocon/pull/200)): go's integer path computed `time.Duration(n) * mult`, so `"200000d"` silently wrapped to a negative duration and `"9223372036854775807"` (ms) came out as `-1ms`. Meanwhile `"106752.0d"` errored after E20, so adding `.0` changed the answer. The user decided on 2026-10-15 that this is an error.

**Rule**: when a duration's value (computed per E20) does not fit the implementation's duration representation, the read is an **error**. It is never wrapped, saturated, or returned as a non-finite number.

- go (`time.Duration`, int64 ns, about ±292 years) errors past ±2^63 ns. The boundary itself is accepted: `"9223372036854775807ns"` fits.
- rs (`std::time::Duration`, u64 seconds plus nanos) errors past the whole `Duration` range (u64 seconds + 999,999,999 ns, about 5.8e11 years). Before rs.hocon#186 its string path stopped at u64 ns while its NUMBER fallback went through `Duration::from_millis`, so quoted and unquoted forms got different ranges. E21 requires one range per implementation, whichever form the value takes.
- A float representation (ts, py float output) errors when the result is not finite.
- A target type with its own range (py `timedelta`) errors past that range.
- Integer and fractional forms, quoted and unquoted forms, behave alike: `"106752d"` and `"106752.0d"` give the same answer.
- Byte sizes already error on overflow in all four (S21.4 guard). E21 brings durations into line.

**Why we diverge**: Lightbend saturates when the number fits in a `long` but the product does not (`"200000d"` and `"9223372036854775807"` ms both give `Long.MAX_VALUE` ns, because `TimeUnit.toNanos` clamps), and on the fractional path (the `(long)` cast of the double product clamps: `"1<400 zeros>.5d"` gives `Long.MAX_VALUE` ns). Negative overflow clamps the same way to `Long.MIN_VALUE` (`"-200000d"`, `"-9223372036854775807"` ms and `"-1<400 zeros>.5d"` all give -9223372036854775808 ns). An integer lexeme that does not fit in a `long` already errors in Lightbend (`parseLong`), so that case is parity. All measured on 1.4.6. A saturated or wrapped duration is a value the author did not write, which is the failure E19 refuses for literals. Erroring is the honest answer and matches byte sizes.

**Ranges differ by representation**, so `"200000d"` (about 547 years, 1.728e19 ns) is an error in go and a value in rs (it fits u64 ns), ts and py. That is intended: each implementation refuses only what it cannot represent.

| Impl | Status | Notes |
| --- | --- | --- |
| go.hocon | ✅ | [go.hocon#201](https://github.com/o3co/go.hocon/pull/201): the integer path is bounded by ±2^63 ns (`"9223372036854775807ns"` accepted, one more is an error); quoted and unquoted forms alike. One duration reader since [go.hocon#202](https://github.com/o3co/go.hocon/pull/202). `e21_duration_overflow_test.go`. |
| ts.hocon | ✅ | [ts.hocon#203](https://github.com/o3co/ts.hocon/pull/203): a non-finite result is `'overflow'` (`ConfigError`, also from the Zod marker). `tests/s18-units-default.test.ts` (ud12 / ud13). |
| py.hocon | ✅ | [py.hocon#48](https://github.com/o3co/py.hocon/pull/48): a non-finite result is an overflow error for float output, `timedelta`, and the `Duration` marker. `tests/test_units_default.py`. |
| rs.hocon | ✅ | [rs.hocon#186](https://github.com/o3co/rs.hocon/pull/186): one range, the whole of `std::time::Duration` (u64 seconds + 999,999,999 ns), for quoted and unquoted forms alike. The 2^64-second panic was fixed in [rs.hocon#183](https://github.com/o3co/rs.hocon/pull/183). `tests/units_default_test.rs`. |

**Fixtures**: `testdata/hocon/units-default/ud12` (`10^400` days, integer form; error in every implementation and in Lightbend) and `ud13` (`"1<400 zeros>.5d"`, fractional form; error in every implementation, `Long.MAX_VALUE` ns in Lightbend). Before the per-impl PRs, ts and py failed both; go and rs passed both, and their ❌ cells were pinned by their own tests (go ±2^63 ns and `"200000d"`; rs one range for quoted and unquoted forms). All four now pass both.

### E22 — Typed-integration unit helpers can require the unit to be written

**Source**: [ts.hocon#233](https://github.com/o3co/ts.hocon/issues/233) (from o3co/auth.provider). A bare number in a unit value reads in the default unit (S18.1 / S18.4 / S20: milliseconds, bytes, days). Suppose a key is migrated from `ttl-seconds = 30` to `ttl = 30s`, and an operator renames the key but keeps the number. `ttl = 30` then becomes 30 ms, a silent change by a factor of 1000 in a setting that may guard security (a token lifetime, a lockout wait). The getters' meaning is right for the getters. A schema that wants the unit to be part of its contract needs a way to say so.

**Rule**: each implementation's typed-integration helpers for durations, byte sizes and periods (the ones aligned in [#102](https://github.com/o3co/xx.hocon/issues/102)) offer an opt-in **require-unit** option. With it set, a value that reads but names no unit is an error at the key.

- **Names no unit**:
  - a NUMBER value (`ttl = 30`);
  - a STRING whose unit text is empty under the implementation's own unit split, the E20 one, where the unit is the text after the number: `"30"` (an environment variable gives this), `" 30 "`, `"1e3"`. For a period it is the text after the sign-and-digit run: `"14"`.
- **Names a unit**: `30s`, `"30 s"`, `"1e3ms"`, `64KiB`, `"0.5G"`, `2w`, `"2 w"`.
- **Order**: the value is read first. A value that does not read keeps its own error (invalid / negative / overflow), so `"30S"` is invalid, not missing-unit.
- **Message**: the error names the problem, never the value (`duration must name its unit`), as for the other unit errors under [#119](https://github.com/o3co/xx.hocon/issues/119).
- **Defaults**: the option is off by default. The getters and the helpers without the option are unchanged, and no config reads differently unless a schema sets the option.

This is an API convention, not a reading of the spec. HOCON has no notion of a schema requiring a unit. Each implementation spells the option in its own idiom:

| Impl | Option | Status | Notes |
| --- | --- | --- | --- |
| ts.hocon | `hocon.duration(unit, { requireUnit: true })`, `hocon.bytes(unit, { requireUnit: true })`, `hocon.period({ requireUnit: true })` | ✅ | [ts.hocon#234](https://github.com/o3co/ts.hocon/pull/234), v1.14.3. `params.problem` is `missing-unit`. `tests/zod-unit-markers.test.ts`. |
| go.hocon | struct tag flag `hocon:"ttl,requireunit"` on a `time.Duration` / `hocon.ByteSize` / `hocon.Period` field (an error on any other field type) | ✅ | [go.hocon#213](https://github.com/o3co/go.hocon/pull/213), v1.14.2. `unmarshal_require_unit_test.go`. |
| rs.hocon | `#[serde(with = "hocon::serde::duration::require_unit")]` (and under `bytes`, `period`, each with `::option`) | ✅ | [rs.hocon#196](https://github.com/o3co/rs.hocon/pull/196), v1.14.2. The same answer on serde's buffered paths (flatten, untagged / internally tagged enums). `tests/serde_unit_helpers_test.rs`. |
| py.hocon | `hocon.Duration(unit, require_unit=True)`, `hocon.Bytes(unit, require_unit=True)`, and the new period marker `hocon.PeriodUnit(require_unit=True)` | ✅ | [py.hocon#59](https://github.com/o3co/py.hocon/pull/59), v1.14.2. Dataclass and Pydantic paths. `tests/test_decode_unit_markers.py`. |

<a id="e23"></a>
### E23 — Substitution cycles are resolved in document order, independent of key names (deliberate divergence from Lightbend)

**Source**: the o3co resolver redesign for [#67](https://github.com/o3co/xx.hocon/issues/67) / [#125](https://github.com/o3co/xx.hocon/issues/125) / [#127](https://github.com/o3co/xx.hocon/issues/127) / [#128](https://github.com/o3co/xx.hocon/issues/128). The failing cases were found by the zig-hocon conformance suite (filed under [#122](https://github.com/o3co/xx.hocon/issues/122)). The direction (document order plus explicit cycle rules) was decided by the maintainer on 2026-11-28.

#### The problem, in one example

Two fields refer to each other, and one of the two links is optional:

```hocon
d = yes${?c}
c = ${d}
```

HOCON.md says that when substitutions form a cycle, "when possible the cycle must be broken" (L659-661), and that an optional substitution that is part of a cycle counts as missing (L714-716). Dropping the optional `${?c}` breaks the cycle, which gives `d = "yes"` and `c = "yes"`. Dropping the required `${d}` instead is not allowed.

Lightbend 1.4.9 gets this answer only for some key names:

| input | Lightbend 1.4.9 |
| --- | --- |
| `d = yes${?c}` / `c = ${d}` | `{"c":"yes","d":"yes"}` |
| `c = ${d}` / `d = yes${?c}` (same keys, lines swapped) | `{"c":"yes","d":"yes"}` |
| `c = yes${?d}` / `d = ${c}` (keys renamed) | `UnresolvedSubstitution: ${c} was part of a cycle` |

Two implementation details cause this:
- Lightbend resolves the fields of an object in the iteration order of a Java `HashMap` (`ConfigParser.java:233`, `SimpleConfigObject.java:309`). That order comes from the hash of the key names. Only when two keys' hashes collide does it fall back to the order they were inserted (`Aa` / `BB` collide, and then the one written first wins).
- When it meets a cycle, it stops at the **innermost** substitution being resolved (`ConfigReference.java:96-105`). If that one is required, the config fails, even when an optional substitution sits on the same cycle one step further out.

So renaming a key can turn a valid config into an error. The four o3co implementations do not agree with each other either. go and rs give `"yesyes"` on the first and third inputs and an error on the second. ts and py raise an error on all three.

#### Terms

- **Assignment**: one `key = value` (or `key += value`, which is `key = ${?key} [value]`) in the document. A key assigned several times has several assignments, and the later ones win or merge as usual. Together they form the field's **history**.
- **Document order**:
  - Fields are resolved in the order their keys **first appear** in the document. A key that is assigned again later keeps its first position, as in an insertion-ordered map.
  - Resolution is depth-first. An object's own fields are resolved at the object's position, in the same order within it, before the object's later siblings.
  - Within one value, substitutions are resolved left to right: array elements in order, the pieces of a concatenation in order. With `start = [${a}, ${b}]` / `a = [${?b}]` / `b = [${?a}]`, `${a}` goes first, so `a = [[]]` and `b = []`.
  - A file brought in by `include` takes its place at the `include`.
  - Config combined with `withFallback` puts the receiver's keys first, then the keys that only the fallback has.
- **A field being resolved**: a field whose value the resolver has started computing and not yet finished.
- **Re-enter**: a substitution re-enters a field being resolved when finding its target needs a value that is itself still being evaluated. That is the case when the target is that field, an ancestor of it, or a path that can only be reached by evaluating that unfinished value (for example, a concatenation the field is part of). The field's other assignments are separate values. Reaching a path through an assignment that is not being evaluated is not a re-entry, even while another part of the same field is being resolved.
  - `r = ${v}` while `v.x` is being resolved re-enters it.
  - `r = ${v.y}` while only `v.x` is being resolved does not, because `v.y` is an independent sibling (S13a.14).
  - `b = ${a.y}` while `a = ${?b} {y = 1}` is being resolved does, because `a.y` exists only once `a`'s concatenation has been evaluated.
  - `server = ${defaults}` / `server { port = 8080, url = "http://"${server.host}":"${server.port} }`: while `server.url` is resolved, `${server.host}` is reached through the earlier assignment `${defaults}`, which is not being evaluated. This is not a re-entry, and `url = "http://localhost:8080"`.
  - Written as one concatenation, `server = ${defaults} { port = 8080, url = "http://"${server.host}… }`, it is a re-entry: `server.host` exists only once that concatenation, which is being evaluated, is finished. No optional substitution is on the cycle, so this is an error, as in Lightbend.

#### o3co convention

**Rule 0 — look back through a field's history first.**
- Take a field with several assignments, while one of them is being resolved, and that one is a substitution, or a concatenation with a substitution as one of its own pieces. A substitution only inside an object or array piece does not count: `a = {x = 1} {y = ${a.x}}` is an object merge, and `${a.x}` looks forward to `1` (S13a.11). **Every lookup made during that time** is made in a view in which the field stands for its earlier assignments only. That covers the field itself, an ancestor of it (whose value then contains the earlier assignments), and anything reached through other fields.
- A field reached in that view is resolved afresh there, even if it is also being resolved outside the view.
- This is the spec's look-back (L659-661, L849-853; [E16](#e16) consequence 1). Lightbend builds the same view, but differs on a field reached inside it that is already being resolved outside it (see *Why we diverge*).
- Example: `a = ${p}` / `p = 1` / `p = ${a}x` gives `a = 1` and `p = "1x"`. Resolving `a` reaches `p`, whose last assignment `${a}x` is a concatenation. While it is resolved, `p` stands for `1`, so `${a}` resolves `a` afresh in that view: `a = ${p} = 1`, and `p = "1x"`. The outer `a` then takes that same result (rule 2).
- A field with a single assignment never creates a view.
- If a field with no earlier assignment is reached again while it is being resolved, it has nothing to look back at. The lookup first treats it as absent, as for any undefined path. It tries the original path of an included substitution (S14c.2) and then the environment (S26). Only if neither finds a value is it a cycle, handled by rule 1. This matches Lightbend, which treats such a field as absent. The result differs from a plain cycle only when an environment variable or original path supplies the value.
- There is one exception, for a field with several assignments.
  - While its **bottom** assignment is resolved, a substitution of the field's own path finds nothing earlier. It is then undefined (S13a.3 / S13a.4), and like any undefined path it falls back to the environment (S26).
  - Example: `X = ${X}` / `X = {x: 1}` with `X=seed` in the environment reads the environment and gives `X = {x: 1}`, as Lightbend does.
  - A field with a **single** assignment has no view, so the exception does not apply. Its own `a = ${a}` is a cycle under rule 1, so it is an error (S13a.3), even with `a` set in the environment, as in Lightbend. `a = ${?a}` is missing (S13a.4).

**Rule 1 — otherwise, break the cycle at the innermost optional substitution on it.**
- A cycle exists when a substitution re-enters a field being resolved (in the same view), and rule 0 cannot answer it.
- List the substitutions on the cycle, in this order:
  1. the one that closed it (the one that reached the re-entered field again);
  2. the one it was reached from;
  3. and so on, back to the one that first left the re-entered field.

  The **first optional one in that list** (`${?…}`), the one nearest the point where the cycle closed, is treated as missing, exactly as if its path were undefined. It may be the closing substitution itself. Resolution continues from there.
  - Example (row 023): the list is [`y`'s `${?b}` (closing), T1's `${y}`]. The first optional is `${?b}`, so `y = [1]` and `b.c = [[1], 2]`.
  - Taking the *outermost* optional instead would give a different result on row 057, where the suite expects the closing `${?b}` to be the one dropped.
- Self-references answered by rule 0 are never chosen, because dropping one would drop the field's history. Such a self-reference refers to its own field, an ancestor, or a path inside the field, and is resolved in the view rule 0 made for the very assignment it is written in.
- **A self re-entry is the exception.** An optional substitution that re-enters itself, with no other substitution between, is the only one on its cycle. It is missing, as `a = ${?a}` is, even when rule 0 answered it. Rule 0 answers a substitution by its field's earlier assignments, so it meets itself again only through a field merged while resolving: there the look-back is by path, and it never makes the substitution fresh (resolution-model §6.3, §11 J3 and J8). The exclusion above applies to the substitutions of a longer cycle.
- If no optional substitution is on the cycle, the config is an error ("part of a cycle").

**Rule 2 — every substitution, and every concatenation containing one, is resolved once.**
- Each `${…}` in the document, and each concatenation that contains one, has one result: the first one that is completed, in whichever view. Every other place that needs it uses this result.
  - Example: `b = ${?a}foo` / `a = ${b}` / `a = ${?U}` gives `a = b = "foo"`, not `"foofoo"`.
- A substitution dropped by rule 1 has the result "missing", and that result is remembered, but only when the cycle closed by reaching a substitution that was still being resolved. When it closed by reaching a field with nothing to look back at, the drop is not remembered: the substitution is looked up again wherever it is needed.
- A substitution that is merely undefined is **not** remembered as missing. That includes one that finds nothing to look back at inside a view. It is looked up again wherever it is needed, and Lightbend does the same: it never memoizes an undefined result.
- That includes a resolution of the same substitution that is still in progress further out: when it finishes, it takes the first completed result.
- Work that rule 1 abandoned on the way is discarded and resolved again when it is next needed. That is every substitution after the dropped one, up to and including the one that closed the cycle.
- This is the spec's "memoized by instance, not by path" (HOCON.md L883-890), extended to rule 0's views.

The three rules never look at key names: the same document gives the same result whatever its fields are called.

One consequence can surprise readers: an alias can end up different from its target. In row 024 below, `c = ${e}` but `c = []` while `e = [[]]`. `c` was resolved inside a view in which `e` still stood for its earlier assignment, and rule 2 keeps that result.

#### Why we diverge from Lightbend

The spec deliberately leaves the order in which fields are resolved undefined. Where the result depends on it, HOCON.md allows "either result or an error" (L866-881), and calls a fixed order "too constraining". Lightbend's authority, as this project reads it, covers how the spec is interpreted where the text is open. Its behaviour here differs from the convention in four ways, and none of them is an interpretation of the spec:
- **Order.** Lightbend's order is the hash of the key names. A result that changes when a key is renamed is not a reading of anything. Copying it would mean copying Java's string hash function. Document order is what a reader of the file sees.
- **Where a cycle is broken.** Lightbend stops at the innermost substitution even when it is required, and fails although an optional one on the same cycle could break it. The spec says the cycle must be broken "when possible" (L659-661). Rule 1 does that. Even when the keys happen to sort in file order, Lightbend errors on rows 039, 045, 046, 024 and 065, and the convention resolves them. The same happens with `a = ${?b} {y = 1}` / `b = ${a.y}`: Lightbend fails on the required `${a.y}`, while rule 1 drops `${?b}`, giving `a = {y: 1}` and `b = 1`.
- **Re-entering a field from inside a look-back.** Lightbend builds rule 0's view, but its cycle markers belong to the substitution, not to the view. A field reached inside the view that is already being resolved outside it is therefore reported as a cycle. In file order this makes rows 037, 048 and 023 fail, as well as P2 and the first extra row with `b` written first. Neither of the first two has an optional substitution at all. Rule 0 resolves such a field afresh in the view instead.
- **Remembering a break.** Lightbend does not keep a dropped optional's "missing" result, so the same substitution can be resolved again with a different outcome (row 063, renamed: Lightbend gives `c = []`, the convention no `c`). Rule 2 keeps it, as the spec's memoization requires. Only a break is remembered; an undefined lookup is not, as in Lightbend.

On every row below, the convention's result is one the suite expects or explicitly allows. That is a compatibility check, not the reason for the rules.

#### What it decides

The rows are from the zig-hocon conformance suite (commit `3e4ddc6`). The o3co results were traced by hand from the rules above, and are confirmed when the implementations add the rows as fixtures. "Renamed" means the keys renamed so that Lightbend's hash order equals file order.

| row (suite) | input | Lightbend 1.4.9 and 1.4.10 as named / renamed | o3co | suite |
| --- | --- | --- | --- | --- |
| `self-referential-examples/045` | `d = yes${?c}` / `c = ${d}` | `d = c = "yes"` / error | `d = c = "yes"` (rule 1) | expect |
| `self-referential-examples/039` | `v { x = ${?r} }` / `r = ${v}` | `v = r = {}` / error | `v = r = {}` (rule 1) | expect |
| `self-referential-examples/046` | `e += ${?c}` / `c = ${e}` | `e = c = []` / error | `e = c = []` (rule 1) | expect |
| `plus-equals-field-separator/022` | `b.c += ${y}` / `b.c += 2` / `y = [1, ${?b}]` | `y = [1]`, `b.c = [[1], 2]` / same | the same (rules 0–2) | expect |
| `plus-equals-field-separator/023` | 022 with `y` first | as 022 / error | as 022 | expect |
| `plus-equals-field-separator/026` / `027` | `a += ${?b}` / `b += ${?a}` (and the lines swapped) | `a = [[]]`, `b = []` in both files | the first field `[[]]`, the second `[]` | expect |
| `self-referential-examples/057` | `b = [${?a}]` / `a = [${?b}]` | `a = [[]]`, `b = []` | `b = [[]]`, `a = []` | expect |
| `self-referential-examples/063` | `d = [${?c}]` / `c = ${?d}` | `c = d = []` / same | `d = []`, no `c` (rule 2) | expect |
| `self-referential-examples/064` | `c = ${?d}` / `d = [${?c}]` | `c = d = []` / same | `c = d = []` (`c` is first) | also_valid |
| `self-referential-examples/037` | `a = ${p}` / `p = 1` / `p = ${a}x` | `a = 1`, `p = "1x"` / error | `a = 1`, `p = "1x"` (rules 0, 2) | expect |
| `self-referential-examples/048` | `a = [${p}]` / `p = 1` / `p = ${a}` | `a = p = [1]` / error | `a = p = [1]` (rules 0, 2) | expect |
| `plus-equals-field-separator/024` | `e += ${?c}` / `e += ${?c}` / `c = ${e}` | `e = c = []` / error | `e = [[]]`, `c = []` (rules 0–2) | expect |
| `plus-equals-field-separator/025` | 024 with `c` first | `e = c = []` / same | `e = [[]]`, `c = []` | expect |
| `self-referential-examples/065` | `e = x${?c}` / `e = ${e}y${?c}` / `c = ${e}` | `e = c = "xy"` / error | `e = "xyx"`, `c = "x"` (rules 0–2) | expect |
| `self-referential-examples/066` | 065 with `c` first | `e = c = "xy"` / same | `e = "xyx"`, `c = "x"` | expect |
| #67 probe P2 | `a = hello` / `a = ${b}` / `b = ${a}` / `a = {}` | `a = {}`, `b = "hello"`; with `b` first and renamed: error | `a = {}`, `b = "hello"` in either line order (rules 0, 2) | Lightbend as named |
| — | `a = 1` / `a = ${b}` / `b = [${?a}]` | `a = b = [1]` in either line order; with `b` first and renamed: error | `a = b = [1]` in either line order (rules 0, 2) | — |
| — | `b.c = 1` / `b.c = ${y}` / `y = ${b}` | `b = {c: {c: 1}}`, `y = {c: 1}` | the same (rule 0 covers the ancestor `b`) | — |
| — (HOCON.md L870-873) | `a : 1` / `b : 2` / `a : ${b}` / `b : ${a}` | `a = b = 1`, also with the first two lines swapped | `a = b = 1`; with `b : 2` written first, `a = b = 2` | the spec allows either |
| — | `v { x = ${?r}, y = 1 }` / `r = ${v.y}` | `r = 1`, `v = {x: 1, y: 1}` | the same (no cycle) | — |
| — | `a = ${a}` (a single assignment) with `a=seed` in the environment | `UnresolvedSubstitution … part of a cycle` | error (rule 1: no view, no optional; the environment is not read) | — |
| — | `X = ${X}` / `X = {x: 1}` with `X=seed` in the environment | `X = {x: 1}` | the same (the bottom assignment reads the environment) | — |
| — | `defaults { host = localhost, port = 80 }` / `server = ${defaults}` / `server { port = 8080, url = "http://"${server.host}":"${server.port} }` | `server.url = "http://localhost:8080"`; with the two `server` lines swapped, `${defaults}` wins: `port = 80`, `url = "http://localhost:80"` | the same (no re-entry) | — |
| — | the same as one concatenation: `server = ${defaults} { port = 8080, url = "http://"${server.host}":"${server.port} }` | error | error (re-entry, no optional) | — |
| `self-referential-examples/030` | `x { n = 1 }` / `top = ${x} { n = 2, seen = ${top.n} }` | error (`${top.n}` part of a cycle) | error (re-entry with no optional on the cycle, as in Lightbend) | expect `2` (the suite reads `${top.n}` as looking forward) |
| — | `server = ${defaults} { port = 8080 }` / `url = "http://"${server.host}":"${server.port}` | `url = "http://localhost:8080"` | the same | — |

#### Rule 1's scope against Lightbend (approved 2026-11-29)

*Why we diverge* cites rows where Lightbend's answer depends on key names. Rule 1 also turns into values documents where Lightbend errors for **every** key name. This note records that scope, the way [resolution-model.md](resolution-model.md) §11 J10 records its own.

**Scope, measured** on the sibling gate (11,075 documents; Lightbend 1.4.10 with 52 key-renamed variants per document). The comparison is between the reference model with rule 1 ([resolution-model.md](resolution-model.md) §6.3) and the same model with Lightbend's innermost-reference rule, which the model used before rule 1:
- Rule 1 changes 491 strict and 440 allowUnresolved outcomes.
- It turns **381 strict errors into values** (418 under allowUnresolved).
- In **136 of the 381** every Lightbend answer is an error, so Lightbend never loads the document; 123 of them have a single answer. Under allowUnresolved: 132 (126).
- In 233 strict (274 allowUnresolved) the new value is one of Lightbend's answers; in 12 (12) neither.
- 108 strict errors change category (CycleError to ResolveError 87, to TypeError 18; ResolveError to CycleError 3), and 1 value becomes a CycleError. Under allowUnresolved, 17 errors change category and 4 values become CycleErrors.
- 153 strict (146 allowUnresolved) documents move from one of Lightbend's answers to an answer Lightbend never gives. In 143 strict (137) every Lightbend answer is an error: 120 (132) of the errors that become values, and 23 (5) error-category changes. The other 10 strict and 9 allowUnresolved are documents where one of Lightbend's answers is a value, and rule 1 gives another value.
  - 9 of the 10 are one shape: `base = {k = {v = 1}}` / `p = ${o}` / `o = ${base}` / `o { k { w = ${?r} } }` / `r = ${p.k}`, in several line orders (sibling i2-restricted-overlay_00005). Rule 1 drops `${?r}`, the optional on the cycle `o.k.w`, `r`, `p.k`, so `w` is absent. Lightbend gives a cycle error, or, for key names that resolve `r` first, `w = {v: 1}`.
  - The 10th is i1-lazy-merge_00118 (`b = {y = ${?a.x}}` / `a = ${b} {x = 1}`, written twice). Rule 1 gives `a = {x: 1}`, while Lightbend gives a cycle error or `a = {x: 1, y: 1}`.
- The concatenation-join set (8,000 documents; no Lightbend data) changes no outcome.

The scope approved on 2026-11-29 was measured on main 14eec40, before the C2 root-cause round's fixes and the J1 / J5 decisions of that day, with a variant built from this section's text: 780 strict errors became values, 515 of them where every Lightbend answer is an error. The fixes and decisions since moved many of those documents already, so the numbers above are smaller.

One minimal example of the 136 (sibling E2_03219):

```hocon
b = ${?a}
b = {x = 1}
a = ${b}
a = ${b}
```

Lightbend errors (`UnresolvedSubstitution`) for all 52 renamings; rule 1 gives `a = b = {x: 1}`. Without the duplicated last line Lightbend is name-dependent (15 of 40 renamings error, the others give `{x: 1}`).

**All 515 measured on 14eec40 are adversarial shapes** (mutations of the gate's seeds):

| family | C | i10-deep-path | B | i1-lazy-merge | i2-restricted-overlay | E2 | i6-overlay-keys | A |
|---|---|---|---|---|---|---|---|---|
| documents | 374 | 103 | 16 | 8 | 8 | 3 | 2 | 1 |

- 487 of the 515 contain `+=` self-appends, and 140 repeat a line verbatim. The typical shape is a cross-path optional cycle through `+=`, e.g. `b.x = ${?a.x}` / `c.x = ${b.x.y}` / `b.x.y += ${?c.x.y}` / `c = ${?b.x.y}`.
- The realistic-looking cores (E2, i1-lazy-merge: 11 documents) are name-dependent in Lightbend once the mutation's duplicated line is removed.
- **No realistic shape was found** where Lightbend errors for every key name and rule 1 gives a value.

**Alternatives considered.** Rule 1 only where Lightbend itself is name-dependent changes 340 strict outcomes with no stable change, but it needs Lightbend as an oracle, so it cannot be written as a rule. Its closest model-only form (rule 1 only where some top-level key order makes the interim rule give the same answer) needs resolving under every key order and keeps few of the gains (strict stable +3 −18; #161 24 of 564 reaching Lightbend, against 331 for rule 1).

**Approved by the user at this scope on 2026-11-29** (#67 window): rule 1 stays as written, and these documents load (resolution-model §6.3).

#### Status

Implemented in all four implementations since v1.15.0: [go.hocon#258](https://github.com/o3co/go.hocon/pull/258), [rs.hocon#233](https://github.com/o3co/rs.hocon/pull/233), [ts.hocon#249](https://github.com/o3co/ts.hocon/pull/249) with [ts.hocon#282](https://github.com/o3co/ts.hocon/pull/282), and [py.hocon#67](https://github.com/o3co/py.hocon/pull/67). They follow [`resolution-model.md`](resolution-model.md) (#139), which implements this convention on top of Lightbend's mechanisms; rule 1 is its §6.3. The reference model (`generate/reference-model/`) implements the same text and writes the expected values of the fixtures whose answer is this convention's, not Lightbend's (`testdata/hocon/resolution-model/`).

#### Out of scope

- Which assignments of a field are resolved at all is [E16](#e16)'s question. That includes its open note on fully shadowed assignments.
- How an implementation detects a self-reference ([E14](#e14)) is unchanged. Rule 0 describes what the answer is, not how it is found.

**Tracking issue**: [#67](https://github.com/o3co/xx.hocon/issues/67).

<a id="e24"></a>
### E24 — A resolve that keeps working after a cycle break is stopped by a resolution limit (deliberate divergence from Lightbend)

**Source**: o3co/py.hocon#67 (round 2), the 1.14.x crash guards (py.hocon#68, go.hocon#218, rs.hocon#199, ts.hocon#241), and the reference-model probes of the #67 window.

**Rule**: [resolution-model §10.3](resolution-model.md) is normative. In short:
- A cycle break (an optional substitution that catches a re-entry, other than a substitution meeting only itself) opens a region. The region lasts until the outermost substitution being resolved finishes.
- Inside regions, a resolve may start at most 100,000 lookups and build at most 10,000 × V weight units, where V is the number of values in the document.
- Past either limit, the resolve fails with the ResolutionLimit error, "resolution limit exceeded after a cycle break". It never truncates a value and never crashes.
- §10.3 defines the units (one lookup, the weight of a value, V) and how the error maps into each implementation.

**Why we diverge**: Lightbend 1.4.10 has no bound. A dense web of optional cycles makes it run for minutes (dense5: still running after 5 minutes), and a ring of optional references whose value doubles on every lap makes it run out of memory. The limits accept every document without a cycle break, `x = ${?x}`, and `${?ENV}` overrides. They reject some deliberately tangled optional-cycle webs that Lightbend would eventually resolve: dense5 resolves to `{}` in about 3 s in the model without the limits, but dense6 takes minutes, and no fixed bound admits every size.

| Impl | Status | Notes |
| --- | --- | --- |
| go.hocon | ✅ | Since v1.15.0 ([go.hocon#267](https://github.com/o3co/go.hocon/pull/267)). It replaces the 1.14.x guard (go.hocon#218). |
| ts.hocon | ✅ | Since v1.15.0 ([ts.hocon#249](https://github.com/o3co/ts.hocon/pull/249)). It replaces the 1.14.x guard (ts.hocon#241). |
| py.hocon | ✅ | Since v1.15.0 ([py.hocon#75](https://github.com/o3co/py.hocon/pull/75)). It replaces the 1.14.x guard (py.hocon#68). |
| rs.hocon | ✅ | Since v1.15.0 ([rs.hocon#250](https://github.com/o3co/rs.hocon/pull/250)). It replaces the 1.14.x guard (rs.hocon#199). |

**Fixtures**: `testdata/hocon/resolution-model/rv139`–`rv149`. rv140, rv142, rv147 and rv149 fail with the limit; their `.error` comes from the reference model, and Lightbend gives a value or does not finish. The other cases load. `generate/reference-model/limit_probes.py` holds the shapes too large for a fixture.

**Tracking issue**: [#67](https://github.com/o3co/xx.hocon/issues/67).

### E25 — A value that substitutions make too large is an error (deliberate divergence from Lightbend)

**Source**: [go.hocon#227](https://github.com/o3co/go.hocon/issues/227), [ts.hocon#250](https://github.com/o3co/ts.hocon/issues/250) and [#156](https://github.com/o3co/xx.hocon/issues/156).

**Rule**: [resolution-model §10.4](resolution-model.md) is normative. In short:
- Substitutions may add at most 5,000,000 weight units to a document. A scalar, a list or an object is one unit, and every 16 bytes of text are one more. A value that appears in several places counts in each.
- What is written in the document never counts against the limit.
- What concatenations build on the way is limited too, with more room for documents that append to one value line by line.
- Past the limit, the resolve fails with the ResolutionLimit error, "resolved value too large". It never truncates a value and never crashes.

**Why we diverge**: Lightbend 1.4.10 has no bound. A document of 40 lines that doubles a value on each line (`a1 = [${a0}, ${a0}]`, …) describes a value of about 10^12 parts, and resolving and writing it out ends only when memory or patience does.

| Impl | Status | Notes |
| --- | --- | --- |
| go.hocon | ✅ | [go.hocon#276](https://github.com/o3co/go.hocon/pull/276), after v1.15.0, which has no limit. |
| ts.hocon | ✅ | [ts.hocon#313](https://github.com/o3co/ts.hocon/pull/313), after v1.15.0, which stops at 5,000,000 objects and lists, counted while the result is converted; scalars, text and concatenations get past that. |
| py.hocon | ✅ | [py.hocon#128](https://github.com/o3co/py.hocon/pull/128), after v1.15.0, which has no limit. |
| rs.hocon | ✅ | [rs.hocon#266](https://github.com/o3co/rs.hocon/pull/266), after v1.15.0, which has no limit. |

**Fixtures**: `testdata/hocon/resolution-model/rv170`–`rv173`. rv171 builds exactly the limit and loads; the other three fail with the limit, and their `.error` comes from the reference model. `generate/reference-model/limit_probes.py`, rows `size_*`, holds the shapes too large for a fixture.

**Tracking issue**: [#156](https://github.com/o3co/xx.hocon/issues/156).

## How this file is maintained

1. Add a new item when a cross-impl convergence (or divergence worth documenting) is observed that does not map to a row in [`spec-checklist.md`](spec-checklist.md).
2. Use the next available `E<n>` ID; never reuse retired IDs.
3. Each entry records: source / rationale, per-impl status with test refs, and any cross-impl divergence notes.
4. E-items do not affect compliance rates in [`compliance-matrix.md`](compliance-matrix.md), but the matrix should link here so readers can find these conventions when scanning compliance state.

## Last verified

2026-05-16 — file created; E1 (NEL) added.
2026-05-16 — E2 (leading-zero key), E3 (leading `+` key), E4 (leading `-` key incl. `-0`) added as part of S15 numerically-indexed-object → array work (Phase 6 #2).
2026-05-30 — E15 (numeric VALUE JSON rendering: per-impl natural form accepted; differential harness compares semantically) added as the cosmetic-divergence resolution of #53, complementing #50's leading-zero validity fix.
2026-05-17 — E5 (trailing scalar in object/array concat) added as part of S10 concat type-check tightening work (Phase 6 #3b).
2026-05-17 — E6 (`${X[]}` config-defined wins), E7 (whitespace before `[]` allowed) added as part of S13c env-var-list fixture work (Phase 6 #3a).
2026-05-17 — E8 (S8.6 strict unquoted-starts; Lightbend fallback divergences for us02/us03/us13) added as part of Phase 6 #3c.
2026-05-17 — E9 (`include` reserved at start of key path; Lightbend silent-accept for dotted form ir03/ir04) added as part of Phase 6 #3e.
2026-05-18 — ev12a/ev12b/ev13 follow-up fixtures landed (Phase 6 #3g). ev12a/ev12b are the canonical pins for S13c.5 (list suffix suppresses scalar-env fallback — the resolver must NOT consult bare scalar `X` when `listSuffix=true` and no `X_0` is present). ev13 isolates the optional-list-with-elements path (`${?X[]}` as entire value, not inside concat). These complement the ev01-ev11 set; no new E-items introduced (ev12 covers a spec-normative behavior, not an extra-spec convention).
2026-05-18 — E9 flipped ❌ → ✅ in all 3 impls after Phase 6 #3e impl PRs landed ([ts.hocon#102](https://github.com/o3co/ts.hocon/pull/102), [rs.hocon#90](https://github.com/o3co/rs.hocon/pull/90), [go.hocon#88](https://github.com/o3co/go.hocon/pull/88)). Each impl rejects `include.foo = 1` (and `a = { include.bar = 1 }`) via its post-PathParser path-element check on the constructed key list, with quoted-vs-unquoted provenance captured locally in the field-parser before `parseKey` / `parse_key` advances the cursor. The ir03/ir04 fixtures remain without xx.hocon `.error` sidecars — Lightbend's tokenizer joins `include.foo` into a single unquoted token before `isIncludeKeyword` runs, so it silently accepts. Each impl's conformance test maintains a per-impl override list (`IMPL_OVERRIDE_ERRORS` in ts, `KNOWN_LIGHTBEND_QUIRKS` in rs, `implErrors` in go) pinning ir03/ir04 to error. **Side-clear**: go.hocon S14a.10 (#80) also flipped ❌ → ✅ via the same PR — `parseInclude` now requires the include argument to be a quoted TokenString; unquoted `include foo.conf` raises `*parser.Error`. Spec-aligned error-message split applied in go.hocon (S14a.10 case → "include argument must be a quoted string"; S12.5 case → "'include' is reserved as a key name") per Claude multi-agent-review Important finding fixed in-PR (commit 7b5c80a). ts/rs were already ✅ on S14a.10 pre-fix so their flips are S12.5-only.
2026-05-18 — E5 flipped ❌ → ✅ in all 3 impls after Phase 6 #3b impl PRs landed ([ts.hocon#101](https://github.com/o3co/ts.hocon/pull/101), [rs.hocon#89](https://github.com/o3co/rs.hocon/pull/89), [go.hocon#87](https://github.com/o3co/go.hocon/pull/87)). Each impl rejects the `{object} scalar`, `scalar {object}`, `[array] scalar`, `scalar [array]` constructs via its pairwise-fold `joinPair` / `join_pair` type-mismatch branch — same code path that closes S10.4/S10.13/S10.19 in the canonical matrix. go.hocon merge is **BREAKING** (prior permissive `[1, 2] 3 → [1, 2, 3]` removed); ts and rs were already error on the construct pre-fix so their flips are non-breaking. The ce05 fixture remains without an xx.hocon `.error` sidecar — Lightbend silently accepts the construct, so the generator omits the sidecar; each impl's conformance test maintains a per-impl override list pinning ce05 (and other E-marked Lightbend-quirk fixtures) to error.
2026-05-18 — E6 and E7 flipped 🤷 → ✅ in all 3 impls after Phase 6 #3g impl PRs landed ([ts.hocon#100](https://github.com/o3co/ts.hocon/pull/100), [rs.hocon#88](https://github.com/o3co/rs.hocon/pull/88), [go.hocon#86](https://github.com/o3co/go.hocon/pull/86)). E7 enforcement narrowed via multi-agent-review (I2 fix): only ASCII space (0x20) / tab (0x09) accepted between path and `[]`; broader Unicode whitespace (NBSP, CR, Zs) errors. E6 known limitation (cross-impl: include-scope `${X[]}` does not fall back to original-path config) tracked at [xx.hocon#22](https://github.com/o3co/xx.hocon/issues/22) — Copilot review on go.hocon#86 surfaced the issue; cross-impl scope (also affects ts + rs).
2026-05-21 — E12 (deferred substitution resolution — Lightbend-aligned `parse / withFallback / resolve()` lifecycle) added as a project-introduced cross-impl API convention. Fourteen normative spec decisions established covering: parse-with-options entry point, options encoding per language (Go builder / TS Partial / Rust Default), WithFallback semantics for unresolved operands, single-pass transitive resolution, hidden-substitution discard, cross-layer cycle detection, ResolveWith semantics + precondition (intentional Lightbend divergence per decision 10), IsResolved granularity, getter behavior, FromMap type coercion, include-resolution timing invariance. Cross-spec interactions clarified for S13a (self-reference lookback across fallback layers) and S10 (concat type-check behavior under AllowUnresolved=true) inline in E12 section. 31 scenario YAML fixtures (30 scenario IDs, with dr11 split into dr11a/dr11b) landed under `testdata/hocon/deferred-resolution/`, runnable via new `DeferredResolutionRunner.java` (Lightbend ground truth: 29 success or expected-error, 2 lightbendSkip — dr11b [decision 10 divergence] + dr17 [E11 not applicable to Lightbend]). External origin [go.hocon#99](https://github.com/o3co/go.hocon/issues/99); tracking issue [#37](https://github.com/o3co/xx.hocon/issues/37). Status 🤷 in all 3 impls — impls to follow in per-impl PRs targeting v1.4.0 bundle release with E11.

2026-05-21 — E11 (`include package(...)` qualifier — service-locator pattern for non-JVM HOCON) added as a project-introduced extension to HOCON syntax. Five normative spec decisions established: (1) identifier MUST be Go-module-path-style canonical form `<host>/<org>/<name>`; (2) two-arg form `package("id", "file")` mandatory, one-arg rejected; (3) collision on `(id, file)` is hard error (idempotent byte-equal re-registration allowed); (4) registry-miss is hard error at parse time (no silent empty-include fallback); (5) `include required(package(...))` follows existing required semantics. Per-impl registration mechanism: ts.hocon via runtime `require.resolve`, go.hocon via `init()`+`embed.FS`+`RegisterPackage`, rs.hocon via explicit `Parser::register_package` + `include_str!`. Driven by cross-impl design discussion 2026-05-20 (tracking issue [#33](https://github.com/o3co/xx.hocon/issues/33)); supersedes earlier ts-only proposal [ts.hocon#109](https://github.com/o3co/ts.hocon/issues/109) (closed). Status 🤷 in all 3 impls — fixtures and impls to follow in per-impl PRs.

2026-05-25 — E14 status roll-up to ✅ across all 3 impls. Per-impl PRs merged: [ts.hocon#136](https://github.com/o3co/ts.hocon/pull/136), [rs.hocon#124](https://github.com/o3co/rs.hocon/pull/124), [go.hocon#126](https://github.com/o3co/go.hocon/pull/126). 3 rounds of multi-agent-review (Claude + Codex) per PR caught 4 cross-impl regression classes: (a) dotted-key cache collision in resolveResObj (rs+ts), fixed via segment-key escape; (b) `shouldFoldNested` correctness gate (ts → rs follow-up): non-Obj overwrites must fold nested self-refs, same-key Obj-Obj subset must too, but not Obj-Obj-adding-new-keys (sr13 double-fold guard); (c) sentinel scope (go): `containsKnownAbsentSentinel` / `rehydrateSentinel` must recurse into ArrayVal/ObjectVal containers, with single-element rehydration (NOT splice — matches Lightbend immediate-resolve semantics, verified via go probe); (d) leaf-prior preference over outer-nav for multi-segment self-refs (rs): when both inner leaf prior and outer-folded prior exist, leaf takes precedence to avoid double-fold. sr13 was un-verified pre-fix; verified during fix work as ts/rs `xbarbar` (Bug #1 + prior combo), go ✅ (pointer-identity structurally robust). All 5 sr fixtures now pass across all 3 impls. Branch coverage: ts 100% / rs/go ~95-97% on the new fold/sentinel helpers (45 new unit tests in go, 20 in ts, 10 in rs).

2026-05-23 — E14 (S13a.13 self-ref detection mechanism — narrower-than-path-equality variants accepted) added as amendment to the S13a.13 cluster 3f spec ★1 decision #1. Round-2 multi-agent-review found the original "path-equality detection is correct" claim too coarse — it misfires when an external field references a self-ref'd field's value. All 3 impls independently arrived at strictly-narrower mechanisms (ts: `resolvingConcats` WeakSet; rs: `is_owner` guard; go: AST-node pointer-identity). E14 records the convention that any mechanism narrower than path-equality is acceptable, and pins 5 regression fixtures (sr12–sr16) covering the 4 newly-surfaced resolver bugs: sr12/sr13 nested external ref (Bug #1); sr14 cache pollution (Bug #2); sr15 same-field double-self-ref (Bug #3, universal failure); sr16 order-dependent ref-before-self-ref (Bug #4). Cross-impl pre-fix matrix: go.hocon green on 3/4 (only sr15 fails); ts.hocon fails sr14/sr15/sr16; rs.hocon fails sr12 (hard stack overflow) + sr14/sr15/sr16. Per-impl PRs to follow in cluster 3h. Tracking issue [#27](https://github.com/o3co/xx.hocon/issues/27).

2026-05-23 — E13 (key-position parsing — S8.6 not enforced on key path segments, path-expression whitespace preserved verbatim) added, aligned with Lightbend 1.4.3. Companion to E8 (value-position): E8 documents value-start S8.6 reading; E13 documents key-position scope. Driven by issue [#42](https://github.com/o3co/xx.hocon/issues/42), surfaced during S10.8 cross-impl work (Codex review on rs.hocon#115 / ts.hocon#128 flagged `foo -bar = 1` rejected by S8.6 in newly-reachable space-concat path; FCoT probe revealed Lightbend does not enforce S8.6 in key position at all). 8 `kh*` (`key-hyphen-position/`) + 6 success `pw*` + 1 error `pw06` (`path-expr-whitespace/`) fixtures land alongside the E-item: kh08 covers the hyphen-then-digit branch (distinguishes "S8.6 not enforced at all" from "S8.6 still triggers on hyphen-then-digit"); pw07 covers HOCON_WS tab adjacent to dot. Probe matrix at `generate/src/main/java/ProbeKeyHyphenAndPathWS.java`. Status 🤷 in all 3 impls — fixtures land first; per-impl PRs to follow targeting v1.5.3.

2026-05-20 — E8 **rewritten** to adopt Lightbend's pragmatic reading of HOCON.md L270-276 "begin" as value-position (not token-position at any lexer offset). Driven by external issue [xx.hocon#31](https://github.com/o3co/xx.hocon/issues/31) (@cgordon, first external issue), which surfaced `b = ${a}-bar` rejected under the strict reading. Concat-continuation cases (`${a}-bar`, `${a}--bar`, `${a}-1`, `${a}1bar`, `${a}.bar`, `"foo"-bar`, etc.) now accepted; us02 (`a = -foo`) / us03 (`a = -`) / us13 (`a = 01`) moved from per-impl error overrides to `SUCCESS_CONFS`. **BREAKING for downstream**: F3 (`a = 01` → `1` number, was `"01"` string) is a value-type change; other changes are additive. `+` rejection retained in both value-start and concat-continuation positions (HOCON `+=` operator reservation, distinct from number-lex). Lightbend probe matrix recorded at [`generate/src/main/java/ProbeIssue31.java`](../generate/src/main/java/ProbeIssue31.java) (groups A–F). Project principle established alongside this amendment: where xx.hocon and Lightbend differ and both behaviors derive from a reasonable reading of the spec, xx.hocon is the side that needs correcting (E5/E9/E10 to be re-audited under this principle as separate follow-ups; E10 may be a genuine Lightbend spec violation rather than an interpretation difference and will be raised upstream).

2026-05-26 — E6 **extended** from same-source to cross-source. Original wording ("`${X[]}` config-defined wins, in the same source") tightened to apply anywhere reachable via the standard substitution lookup path — prefixed lookup plus S14c.2 original-path fallback when the substitution originates from an included file. Aligns with **Lightbend 1.4.6** (`ResolveSource.java::lookupSubst`), which shipped native `${X[]}` support via [PR lightbend/config#833](https://github.com/lightbend/config/pull/833) on 2026-02-24. xx.hocon's generator Lightbend dep bumped 1.4.3 → 1.4.6 in the same PR (verified bit-identical output for all 191 pre-existing fixtures — zero cascading drift from the version bump). New fixture [`ev12c-include-config-defined-wins`](../testdata/hocon/env-var-list/ev12c-include-config-defined-wins.conf) pins the cross-source case; existing `test03.conf` revived to `SUCCESS_CONFS` (with `filterPath(root, "test01.system")` to strip machine-dependent env vars from test03's transitively-included subtree) to pin the `${X}` non-list cross-source case (S14c.2). Status flips: rs.hocon ✅ same+cross (S14c.2 already shipped in [rs.hocon#44](https://github.com/o3co/rs.hocon/pull/44)); go.hocon ✅ same / ⏳ cross (lands via per-impl PR — resolver branch reorder); ts.hocon ✅ same / ⏳ cross (lands via per-impl PR — new S14c.2 implementation + spec-compliance.md row correction, the row was mis-classified ✅ but cited test covered S14c.1 relativization not S14c.2 fallback). Tracking issue [xx.hocon#22](https://github.com/o3co/xx.hocon/issues/22); originating Copilot review thread [go.hocon#86 discussion_r3256065883](https://github.com/o3co/go.hocon/pull/86#discussion_r3256065883). Env-var fallback base path divergence (impls' `[full_base, bare_base]` vs Lightbend's `unprefixed` only) deferred to separate tracking issue — not user-surfaced by current fixtures.

2026-08-17 — E16 (superseded delayed-merge stack entries resolve only when the winning value can merge with them) added as the triage of [#67](https://github.com/o3co/xx.hocon/issues/67). The pair of harvested fixtures is decided **together**, as the phase-2 harvest comment required, but not in the same direction: the live-stack half (`object6`, plus probe P2's false-positive cycle error) aligns to Lightbend and is a bug in all four impls; the dead-stack half (`delayed-merge`) keeps the sibling behaviour and becomes the first entry in `differential/known-divergences.json`. Status ❌ in all four impls pending the per-impl resolver PRs.

2026-08-18 — E18 (HOCON emitter round-trip contract) added as the spec half of [#74](https://github.com/o3co/xx.hocon/issues/74). The go implementation (v1.11.0 `RenderHOCON`) is promoted from de-facto to convention: round-trip-not-bytes as the invariant, the quoting/triple-quoting decision tables, and the resolved-data-only input domain. Round-trip corpus `testdata/emitter-roundtrip/` (rt01–rt10) added; ts/py/rs ports land in the same window. The leading-newline triple-quote case is only correct because S9.2 landed first — ordering that mattered.

2026-08-17 — E17 (env-var fallback base path) added as the resolution of [#55](https://github.com/o3co/xx.hocon/issues/55), which the #22 cluster had deferred. The two axes are decided differently: consulting the prefixed base at all is **accepted** (not shell-reachable — POSIX env names cannot contain a dot), while go.hocon's scalar bare-first order is **fixed** to match its own list form and the three siblings. The four impl columns are measured at v1.12.0 via the differential adapters; py.hocon is measured for the first time here (#55's table predates it) and is symmetric with ts/rs. No fixtures — pinning this needs per-case env injection the corpus does not have.

2026-08-26 — E19 (overflowing float literals are a parse error) added as the posture-B resolution of [#97](https://github.com/o3co/xx.hocon/issues/97). go's long-standing behaviour is promoted to the convention; ts#194 / py#45 / rs#182 align the siblings in one window (rs also hardens its serde path against programmatically constructed non-finite scalars). No shared-corpus fixture is possible — Lightbend parses the literal (UNEXPECTED-SUCCESS trip) and GSON cannot serialize the resulting Infinity — so the per-impl tests are the pins. The stranded E17 tail paragraphs (Fixtures / Out of scope / Tracking issue), which had been sitting after E18's table since E18 was inserted, were moved back into the E17 section. The int64-overflow integer-literal divergence found while scoping E19 (go alone rejects `9223372036854775808`) is split out to [#99](https://github.com/o3co/xx.hocon/issues/99).

2026-10-15 — E20 (unit arithmetic is exact decimal) added from [#102](https://github.com/o3co/xx.hocon/issues/102). Fixtures ud09 / ud10 / ud11 / ub07 / ub08 land with it. Status: py duration ✅ (py#46); every other cell ❌; per-impl PRs follow.

2026-10-15 — E21 (a duration the implementation cannot represent is an error) added from [#102](https://github.com/o3co/xx.hocon/issues/102). Fixtures ud12 / ud13. E20 gains the number-value note (single-value `getDuration` parses a NUMBER's text; only `getDurationList` takes `longValue()` ms). Lightbend values measured on 1.4.6.

2026-10-16 — E11 decision 1 reworded; the normative rule is unchanged. Its body has made Go-module-path form `<host>/<org>/<name>` a SHOULD since it was written, and it already allowed npm-style names such as `@acme/auth`. The rewording makes "non-empty" an explicit MUST, adds py.hocon, and cites where each implementation enforces it: ts / py / rs / go each reject only an empty identifier. This also corrects the 2026-05-21 entry's summary above, which misstated the form as a MUST. No status cell changes.

2026-10-16 — status tables re-checked against the implementations' default branches (ts/go/rs `develop`, py `main`), with the cited tests run locally. E2–E4: ts/rs/go 🤷 → ✅ (the na08 / na10a / na10b accessor tests had existed since the S15 PRs). E6: ts/go ⏳ cross-source → ✅ (xx.hocon#22 C4 / C2 shipped in v1.5.3; ev12c is in both runners). E8: the plan-time `❌ → ✅` cells are replaced by measured ones — go ✅; ts and rs ⚠️, because both still accept `us15` (`a = 1e+x`), which step 4 of the number-lex algorithm requires to error, and pin it as a known gap. E11: rs/go 🤷 → ✅ (ipk01–ipk14 runners); ts 🤷 → ✅ — the audit found its ipk fixture loop skipping in CI (it read a sibling checkout that does not exist, and `include-package/` was not synced); ts.hocon#208 fixed both before this entry landed; the fixture list loses its "planned" label. E12: ts/rs/go 🤷 → ✅ (scenario-YAML runners). E13: the `❌ → ✅` cells become ✅, citing kh01–kh08 and pw01–pw07 (the old cell said kh01–kh07 / pw01–pw06). py.hocon rows added to E1–E9 and E11–E15: ✅ wherever a py test exercises the convention (the conformance runner discovers every `-expected.json`, plus the E5/E9 override list and the E11/E12 fixture runners); 🤷 for E1 (no NEL test) and E2–E4 (the na fixtures are compared only as parse trees, never through `get_list`); ⚠️ for E8 (same `us15` gap as ts/rs, a strict xfail).

2026-10-16 — E20 and E21 status rolled up to ✅ in all four after the per-impl PRs landed (go#200 / #201 / #202, ts#203, py#46 / #47 / #48, rs#186), from [#102](https://github.com/o3co/xx.hocon/issues/102). E21 records Lightbend's negative saturation to `Long.MIN_VALUE` (measured on 1.4.6) and rs's range (the whole of `std::time::Duration`).

2026-10-16 — E8 step 4 reworded to state the whole unquoted-`+` rule: outside quotes `+` is legal only inside a run that parses as a number (the exponent sign) or as the `+=` operator; any other `+` is a parse error (S8.1), in value and key position. The rule is unchanged — Lightbend 1.4.6 already behaves this way — but step 4 previously spelled out only the failed-number-run case. Fixtures `us31`–`us59` pin it (16 error, 13 success; list under E8 Fixtures), with expected outputs generated by Lightbend 1.4.6. No status cell changes; the per-impl cells are re-measured in a later roll-up.

2026-10-16 — E8 Fixtures gains `us60`–`us67`, the S8.4 number-lex edges without `+` (`1.`, `1.e5`, `-1.`, `-.5` are numbers; `1.5.`, `.5`, `-.`, `1.e` are strings), generated by Lightbend 1.4.6. They pin steps 1–3 and the no-`+` fallback of step 4 at the trailing-dot and leading-dot edges, where go.hocon read `1.` / `1.e5` / `-1.` / `-.5` as strings. No status cell changes.

2026-10-16 — E20 extended to exponent forms in unit values (S18.2 / S18.4 / S18.1): Lightbend accepts them, all four implementations rejected them. Fixtures ud14–ud20 / ub09–ub13 (values measured on Lightbend 1.4.6, chosen so the exact decimal and Lightbend's float agree; ud19 is the E21 divergence). Per-impl PRs follow in the v1.14.0 window.

2026-10-16 — E12 decision 12 gains the presence-check clause: `has(path)` returns `true` for a present path whose value is unresolved and never raises `NotResolved` (diverges from Lightbend's `hasPath`, which raises). Per-impl alignment lands in the v1.14.0 window (ts `false` → `true`; py's draft raise removed; go already `true`; rs to confirm).

2026-10-16 — v1.14.0 roll-up. E8 → ✅ in all four (go.hocon#208, ts.hocon#213, py.hocon#51, rs.hocon#189; fixtures us01–us67). E20's exponent-form extension → ✅ in all four (go#209, ts#215, py#53, rs#190). E12's presence-check clause holds in all four (ts#217, py#52; go / rs unchanged).

2026-10-16 — Lightbend's handling of integers beyond `long` corrected in E8 (step 3 and the behaviour table) and E19: an integer-form run is parsed with `Long.parseLong` only and falls back to a **string** (`9223372036854775808`, a 409-digit integer), not to `parseDouble` / Infinity. Measured on 1.4.6 during the v1.14.0 adapter bump; see [#99](https://github.com/o3co/xx.hocon/issues/99).

2026-10-16 — E22 (typed-integration unit helpers can require the unit to be written) added from [ts.hocon#233](https://github.com/o3co/ts.hocon/issues/233): an opt-in option per implementation, ✅ in all four (ts v1.14.3; go, rs and py v1.14.2).

2026-11-28 — E18 decision 5 amended for S1.2.4 ([#130](https://github.com/o3co/xx.hocon/issues/130)): the escaped double-quoted form now escapes every C0 control (`\b \f \n \r \t`, otherwise `\u00xx`) in values and keys, because a raw one inside a double-quoted (non-triple) string is a parse error (measured against Lightbend 1.4.9). Keys are never triple-quoted, since three of the four parsers reject a triple-quoted key. The triple-quote guard widens from "no CR" to "no C0 control other than LF and TAB", which is a readability choice: raw controls inside triple quotes remain valid input. Corpus gains rt11 (control characters). Status ✅ → ⏳ in all four until the per-impl PRs land.

2026-11-28 — E16 dead-stack divergence withdrawn with the oracle bump to Lightbend 1.4.9 ([#121](https://github.com/o3co/xx.hocon/issues/121)). Lightbend 1.4.7+ (measured on 1.4.9) no longer evaluates entries below a value that cannot take fallbacks, so `pushcorn-hocon-parser/delayed-merge` resolves to the siblings' `sub = [10]`. The `h3` suppression in `differential/known-divergences.json` is removed (that minimal input never diverged). The live-stack half is unchanged and is scheduled for the #67 / #125 window. No other expected output changed under 1.4.9. The review also recorded which entries under an object winner 1.4.9 resolves (fully shadowed object skipped; partly shadowed, recursively merging, or non-object middle entries resolved) as an open note for the #67 / #125 window, not as a convention change.

2026-11-28 — E23 added (substitution cycles are resolved in document order, independent of key names: look back through a field's history first, otherwise break at the innermost optional on the cycle, and resolve every substitution once). It is a deliberate divergence from Lightbend's HashMap resolution order and from where it breaks a cycle, and is not yet implemented. E16 gains an anchor.

2026-11-28 — Oracle moved to Lightbend 1.4.10 (#121 follow-up). E5 is no longer a divergence (1.4.10 rejects text after an array or object, lightbend/config#862), and ce05 gains a `.error` sidecar. E8 amended to 1.4.10: a run that starts with `-.` fails step-3 conversion (lightbend/config#861; step 1 is unchanged), so us59 becomes an error and us63 the string `"-.5"`; status ✅ → ⏳ in all four until the lexer PRs for [#140](https://github.com/o3co/xx.hocon/issues/140) land. The E8 step-3 note records lightbend/config#860 (`9223372036854775808.0` is no longer clamped to `Long.MAX_VALUE`). The four earlier E16 open-note probes are unchanged; zig 051 and 067, which changed, are added to the note.

2026-11-28 — E16's open note on entries below an object winner becomes the rule (decided in the #67 window, Lightbend 1.4.10): every entry below an object winner is evaluated, except a fully shadowed object entry; zig 051, 067 and duplicate-keys 015 are errors. The rule is specified in [resolution-model.md](resolution-model.md) (W1/W2, §5.5). E23's table gains zig 030 (error, as in Lightbend; the suite expects `2`).

2026-11-29 — E23's defaults-then-override row corrected: with the two `server` lines swapped, `${defaults}` is the later assignment and wins, so `port = 80` and `url = "http://localhost:80"` (Lightbend 1.4.10 and the reference model agree; pinned by `stack-override/so04`). The row had said the swapped form also gives `:8080`. No rule changes.

2026-11-29 — E23 gains rule 1's accepted scope against Lightbend (approved by the user): about 515 strict sibling-gate documents where Lightbend errors for every key name will load once step (b) implements rule 1; all are adversarial shapes. No rule changes.

2026-11-29 — E24 (resolution limit after a cycle break: L = 100,000 lookups, B = 10,000 × V, region-scoped; resolution-model §10.3) added. Replaces the per-impl 1.14.x crash-guard bounds with one rule in the #67 window.

2026-11-29 — E12 decision 12 gains the kept-stack lookup clause: under `AllowUnresolved=true`, a substitution that looks a key up through a kept merge stack and reaches the kept unresolved value first makes `Resolve()` raise `NotResolved` (resolution-model §8.2 / §11 J7, [#146](https://github.com/o3co/xx.hocon/issues/146)). Fixtures dr36–dr48 (dr42–dr44 and dr47 `lightbendSkip`, o3co-J7).

2026-11-29 — E12 decision 12: a typed getter checks the type first. The string getter on an object or a list raises WrongType whether or not it is resolved, as in Lightbend 1.4.10, and the deferred-resolution scenarios probe that way (`expectError: TypeError`; docs/fixture-conventions.md "Getter assertions"). No getter outcome changes for a scalar path; dr50's getter on the kept stack `b` is TypeError accordingly.

2026-11-30 — E1 gains fixtures `whitespace-predicate/` wp01–wp10 (Lightbend-generated) and resolution-model.md §1.3 gives the whole whitespace set, measured over every code point (xx.hocon#168). rs.hocon 🤷 → ❌: its lexer cuts an unquoted run with `str::trim_end()`, which strips a trailing NEL (released 1.14.x too). ts / py stay 🤷 (no NEL test of their own, but both pass the fixtures); go stays ✅.

2026-11-30 — E23 rule 1 states its exception: a self re-entry, an optional substitution that meets only itself, is missing even when rule 0 answered it (it can happen only through a field merged while resolving). Rule 1's scope note gives the numbers re-measured on the reference model with rule 1 (resolution-model §6.3, window step (b)): 381 strict errors become values, 136 of them where every Lightbend answer is an error.

2027-01-01 — E12 decision 5 and [resolution-model §8.3](resolution-model.md) state that a resolved Config merged again (`withFallback`, `resolveWith`, `getConfig(…).withFallback`) keeps its objects' ignoresFallbacks and its strings' quotedness, as Lightbend 1.4.10 does. An object that a substitution copies out of it still has the flag cleared (§5.5). Fixtures, generated by Lightbend 1.4.10: `deferred-resolution/dr33` (`a = null` / `a = {x = 1}` resolved first, then merged over `a { helper = 0 }` → `{a: {x: 1}}`), `dr35` (the same with `x = ${y}`, so the first resolve evaluates a substitution → `{a: {x: 1}, y: 1}`) and `dr34` (a fallback `x = ${?p} ${?q}` resolved first to the unquoted `" "`, then merged under `a = [1]${x}` → `{a: [1], x: " "}`). All four implementations pass the three.

2027-01-01 — Four differences from Lightbend 1.4.10 that all four implementations shared are settled for Lightbend, all BREAKING and in 1.15.0. Fixtures, generated by Lightbend 1.4.10 unless noted:

- E12 decision 9 and [resolution-model §8.4](resolution-model.md): `resolveWith` looks substitutions up in the source only ([#202](https://github.com/o3co/xx.hocon/issues/202)). §8.4 also says what it does where Lightbend throws `BugOrBroken`, which #151 had left open. `deferred-resolution/dr73`–`dr81` (`dr78` and `dr79` are o3co's).
- E13: whitespace next to a dot is part of the path inside `${…}` too ([#199](https://github.com/o3co/xx.hocon/issues/199)). `path-expr-whitespace/pw08`–`pw13`.
- `//` inside `${…}` is a parse error, as `#` is: it starts a comment, which a path expression cannot hold ([#200](https://github.com/o3co/xx.hocon/issues/200)). `unquoted-forbidden/uf13`–`uf17`.
- E13: a path element inside `${…}` may start with `-`, as in a key, and `"""` opens a triple-quoted string there (S9.1), where it used to be read as `""` and another quoted string ([#204](https://github.com/o3co/xx.hocon/issues/204)). `key-hyphen-position/kh09`, `triple-quoted/tq05`, `tq06`.

2027-01-01 — A triple-quoted string may be a key and an `include` path in all four implementations, as in Lightbend 1.4.10 (S9.1, [#207](https://github.com/o3co/xx.hocon/issues/207)). go read both already; rs, ts and py do from 1.15.0. `triple-quoted/tq07`, `tq08`. E18 decision 5 is unchanged, with its reason reworded: a rendered key stays in the escaped form, which the earlier releases read too.

2027-01-01 — Status tables brought up to the v1.15.0 implementations: E1 (rs ❌ → ✅, ts / py 🤷 → ✅), E8 (⏳ → ✅), E16's live-stack half (❌ → ✅), E18 (⏳ → ✅), E23 (implemented) and E24 (❌ → ✅), in all four where not named. Each runner reads every fixture group and has no known gap in these. The E1, E8, E16, E18 and E23 inputs were also run on the published packages (Go module proxy, crates.io, npm, PyPI). No rule changes.
