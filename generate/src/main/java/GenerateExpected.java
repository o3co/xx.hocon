import com.typesafe.config.*;
import com.google.gson.*;
import java.nio.file.*;
import java.util.*;

public class GenerateExpected {

    // Conf files that should parse successfully and produce expected JSON.
    // Fixtures with a .env sidecar are processed via EnvVarListExpander
    // (which expands ${X[]} patterns using the sidecar env vars before Lightbend parses).
    static final String[] SUCCESS_CONFS = {
        // xx.hocon#50: leading-zero numeric VALUE literals canonicalize to numbers
        // (Lightbend authority): 023->23, 08.53->8.53, -023->-23. Distinct from
        // E2/E3/E4 (leading-zero/sign object KEYS for array conversion).
        "leading-zero-value/lzv01-int-float-negative.conf",
        "test01.conf",
        "test02.conf",
        "test03.conf",
        "test04.conf",
        "test05.conf",
        "test06.conf",
        "test07.conf",
        "test08.conf",
        "test09.conf",
        "test10.conf",
        "test11.conf",
        "test12.conf",
        "test13-reference-with-substitutions.conf",
        "test13-application-override-substitutions.conf",
        "bom.conf",
        "file-include.conf",
        // "include-from-list.conf",  // typesafe-config limitation: include in list can't resolve ${}
        // "env-variables.conf",      // ${VAR[]} now supported natively (typesafe-config 1.4.6+),
        //                            // but env vars (SECRET_A, MY_LIST, etc.) aren't namespaced;
        //                            // host env would leak. Equivalent coverage provided by ev01-ev13
        //                            // fixtures with project-namespaced keys + .env sidecar pipeline.
        "subst-tokenize/st01-unquoted-simple.conf",
        "subst-tokenize/st02-quoted-single-segment.conf",
        "subst-tokenize/st03-quoted-dot-in-key.conf",
        "subst-tokenize/st04-quoted-dots-separator.conf",
        "subst-tokenize/st05-unquoted-dot-chain.conf",
        "subst-tokenize/st06-mixed-quoted-unquoted.conf",
        "subst-tokenize/st07-quoted-ws-concat.conf",
        "subst-tokenize/st08-quoted-unquoted-concat.conf",
        "subst-tokenize/st09-empty-quoted-key.conf",
        "subst-tokenize/st10-escape-newline.conf",
        "subst-tokenize/st11-escape-tab.conf",
        "subst-tokenize/st12-escape-backslash.conf",
        "subst-tokenize/st13-escape-quote.conf",
        "subst-tokenize/st14-escape-unicode-bmp.conf",
        "subst-tokenize/st15-optional-subst.conf",
        "subst-tokenize/st16-optional-quoted.conf",
        "subst-tokenize/st17-optional-mixed-concat.conf",
        "subst-tokenize/st18-deep-nested-quoted.conf",
        "subst-tokenize/st19-quoted-escape-slash.conf",
        "subst-tokenize/st20-quoted-escape-backspace-formfeed.conf",
        "numeric-obj-array/na01-basic.conf",
        "numeric-obj-array/na02-lazy-getobject.conf",
        "numeric-obj-array/na03a-concat-left-list.conf",
        "numeric-obj-array/na03b-concat-right-list.conf",
        "numeric-obj-array/na03c-concat-two-objs.conf",
        "numeric-obj-array/na03d-concat-multi-piece.conf",
        "numeric-obj-array/na03e-multi-piece-overlap.conf",
        "numeric-obj-array/na04-empty.conf",
        "numeric-obj-array/na05-non-int-keys.conf",
        "numeric-obj-array/na06-gaps.conf",
        "numeric-obj-array/na07-sort.conf",
        "numeric-obj-array/na08-leading-zero.conf",
        "numeric-obj-array/na09-negative.conf",
        "numeric-obj-array/na10a-plus-sign.conf",
        "numeric-obj-array/na10b-minus-zero.conf",
        "numeric-obj-array/na11-overflow.conf",
        "numeric-obj-array/na12-no-eligible.conf",
        // §1.3 rule 0 at concat time (resolution-model.md): direct objects on either side of a list
        // (na13, na14; na03a/na03b substitute them), a substituted object in index order (na15), and a
        // list between two objects (na18). Errors: na16, na17.
        "numeric-obj-array/na13-concat-direct-obj-left.conf",
        "numeric-obj-array/na14-concat-direct-obj-right.conf",
        "numeric-obj-array/na15-concat-index-order.conf",
        "numeric-obj-array/na18-concat-list-between-objects.conf",
        // na19, na20: the converted object holds a substitution. Error: na21.
        "numeric-obj-array/na19-concat-substitution-in-object.conf",
        "numeric-obj-array/na20-concat-substitution-in-several-objects.conf",
        // concat-errors success fixtures (regression guards: ce09 S15 bridge, ce15 optional-omission)
        "concat-errors/ce09-numeric-obj-still-works.conf",
        "concat-errors/ce15-optional-missing-suppresses-pair.conf",
        // env-var-list fixtures (S13c): processed via EnvVarListExpander with .env
        // sidecar. EnvVarListExpander pre-expands ${X[]} textually against the .env
        // values; it was originally a workaround for typesafe-config <=1.4.3 not
        // supporting ${X[]} natively, but is still used in 1.4.6+ for hermeticity —
        // the .env sidecar baked into source removes any dependency on host env vars.
        //
        // EXCEPTION (ev12c, below): the cross-source case — ${X[]} in an included
        // file with X defined as config in the including file — cannot be modeled by
        // EnvVarListExpander's per-file isDefinedInConfig check. ev12c ships WITHOUT
        // a .env sidecar and routes through the native Lightbend path
        // (the `else` branch in the SUCCESS_CONFS loop), which has full resolver
        // semantics including S14c.2 original-path fallback. See xx.hocon#22.
        "env-var-list/ev01-basic.conf",
        "env-var-list/ev02-stops-at-gap.conf",
        // ev03-required-no-elements.conf is in ENV_VAR_LIST_ERROR_CONFS (expected resolve error)
        "env-var-list/ev04-optional-no-elements.conf",
        "env-var-list/ev05-config-defined-wins.conf",
        "env-var-list/ev06-concat-prepend.conf",
        "env-var-list/ev07-concat-append.conf",
        "env-var-list/ev08-self-append.conf",
        "env-var-list/ev09-whitespace-before-suffix.conf",
        "env-var-list/ev10-empty-string-element.conf",
        "env-var-list/ev11-include-context.conf",
        // ev12b: S13c.5 — list suffix suppresses scalar env-var fallback (optional form).
        // S13C_EV12_X=scalar in env (no _0), ${?S13C_EV12_X[]} → key removed → {}.
        // Companion to ev12a (required form → error in ENV_VAR_LIST_ERROR_CONFS below).
        "env-var-list/ev12b-list-suffix-suppresses-scalar-fallback-optional.conf",
        // ev12c: E6 cross-source — ${X[]} in an included file when X is
        // config-defined in the including file at root. NO .env sidecar:
        // routes through the native Lightbend path (not EnvVarListExpander)
        // because cross-source config-vs-env precedence cannot be modeled by
        // EnvVarListExpander's per-file pre-expansion. Pins xx.hocon#22 spec
        // posture: config exhaust (prefixed + original-path) before env list.
        "env-var-list/ev12c-include-config-defined-wins.conf",
        // ev13: S13c — optional list expansion, direct (not inside concat).
        // Isolates ${?S13C_EV13_MY_LIST[]} with _0=a set → {"x": ["a"]}.
        // Complements ev06/ev07 (which embed ${?X[]} inside concat expressions).
        "env-var-list/ev13-optional-list-direct.conf",
        // S8.6 unquoted-string-starts fixtures (cluster 3c, E8 rewritten 2026-05-20).
        // E8 now adopts Lightbend's pragmatic reading of HOCON.md L270-276 "begin" as
        // value-position begin (not token-position at any lexer offset). See
        // docs/extra-spec-conventions.md#e8 and xx.hocon issue #31.
        //
        // Lightbend-aligned fixtures (us02/us03/us13 moved here from per-impl error overrides):
        //   - us02 (`a = -foo`) → {"a":"-foo"}  (`-` not followed by digit → unquoted)
        //   - us03 (`a = -`)    → {"a":"-"}     (same)
        //   - us13 (`a = 01`)   → {"a":1}       (Java numeric semantics, leading-zero handled)
        //
        // New concat-continuation fixtures (us17–us30, added with E8 rewrite — probe matrix
        // groups A/B/D/E): cover ${a}-bar, ${a}-, ${a}--bar, ${a}-1, ${a}1bar, ${a}.bar,
        // ${a}_bar, "foo"-bar, "foo".bar, "foo"1bar, ${a}-${a}, ${a}-${b}, foo-${a},
        // "foo"-${a}.
        //
        // SIDECAR_ERROR_CONFS still handles us15 (`a = 1e+x`) — `+` is reserved (HOCON `+=`
        // operator), error in both value-start and concat-continuation positions.
        // S11.6 guard for the path-empty-segment group: a QUOTED empty segment is
        // legal (`a."".b` is a three-element path), unlike the unquoted forms.
        "path-empty-segment/pe07-quoted-empty-segment-ok.conf",
        // S8.1 guard: a backtick inside a quoted string is ordinary content.
        "unquoted-forbidden/uf04-backtick-quoted-ok.conf",
        // S8.1 guard for uf05-uf11: `:` / `=` inside a quoted string, or quoted and concatenated, is content.
        "unquoted-forbidden/uf12-colon-equals-quoted-ok.conf",
        // Guard for uf13-uf16: a quoted `//`, or a single `/`, is part of a substitution's path.
        "unquoted-forbidden/uf17-slashes-in-substitution-ok.conf",
        // S1.2.4 guards for the quoted-control group (xx.hocon#130): escaped controls,
        // DEL / C1 (outside the C0 range JSON forbids), triple-quoted (S9.1, kept
        // verbatim) and unquoted (S8.8) controls are all legal.
        "quoted-control/qc09-escaped-controls-ok.conf",
        "quoted-control/qc10-del-c1-ok.conf",
        "quoted-control/qc11-triple-quoted-controls-ok.conf",
        "quoted-control/qc12-unquoted-controls-ok.conf",
        // A backslash-u surrogate pair in a quoted string is one character (xx.hocon#134), in value,
        // key and substitution-path position (both directions), adjacent pairs, and lowercase hex.
        "unicode-escape/ue01-surrogate-pair-value.conf",
        "unicode-escape/ue02-surrogate-pair-key.conf",
        "unicode-escape/ue03-surrogate-pair-subst-path.conf",
        "unicode-escape/ue04-surrogate-pairs-adjacent.conf",
        "unicode-escape/ue05-surrogate-pair-lowercase.conf",
        "unicode-escape/ue06-surrogate-pair-key-raw-path.conf",
        // Whitespace predicate (xx.hocon#168): Lightbend's ConfigImplUtil.isWhitespace is exactly 29 code
        // points (docs/resolution-model.md §1.3). U+0085 (NEL) is not one of them: it is unquoted text
        // wherever it appears (E1), so a run ending in NEL keeps it (wp03-wp10). wp11-wp16 pin the other
        // classes in the set, each in the same six positions on five lines (end of a key and of a value, between two
        // lists, around a substitution path, inside a value, between two objects): U+00A0 (no-break,
        // which Java's own isWhitespace leaves out), U+3000 (Zs), U+2028 (Zl, not a newline), U+001C (C0
        // separator), U+FEFF (BOM mid-document) and CR (whitespace, not a newline). The .conf files hold
        // the raw characters (wp16: raw CR; a line whose value ends in CR ends in CR LF) -- edit them with a script, not an editor.
        "whitespace-predicate/wp03-nel-end-of-value.conf",
        "whitespace-predicate/wp04-nel-end-of-key.conf",
        "whitespace-predicate/wp05-nel-after-number.conf",
        "whitespace-predicate/wp06-nel-list-item.conf",
        "whitespace-predicate/wp07-nel-between-substitutions.conf",
        "whitespace-predicate/wp08-nel-after-quoted.conf",
        "whitespace-predicate/wp09-nel-in-substitution-path.conf",
        "whitespace-predicate/wp10-nel-start-and-middle.conf",
        "whitespace-predicate/wp11-nbsp.conf",
        "whitespace-predicate/wp12-ideographic-space.conf",
        "whitespace-predicate/wp13-line-separator.conf",
        "whitespace-predicate/wp14-c0-separator.conf",
        "whitespace-predicate/wp15-bom-mid-document.conf",
        "whitespace-predicate/wp16-carriage-return.conf",
        "unquoted-starts/us01-digit-prefix-with-tail.conf",
        "unquoted-starts/us02-hyphen-no-digit.conf",
        "unquoted-starts/us03-hyphen-alone.conf",
        "unquoted-starts/us04-hyphen-with-digit.conf",
        "unquoted-starts/us05-number-then-comment.conf",
        "unquoted-starts/us06-embedded-digits.conf",
        "unquoted-starts/us07-embedded-hyphen.conf",
        "unquoted-starts/us08-numeric-key-positive.conf",
        "unquoted-starts/us09-dotted-number-key.conf",
        "unquoted-starts/us10-greedy-backtrack-exp.conf",
        "unquoted-starts/us11-greedy-backtrack-frac.conf",
        "unquoted-starts/us12-hex-prefix.conf",
        "unquoted-starts/us13-leading-zero.conf",
        "unquoted-starts/us14-multi-dot-version.conf",
        "unquoted-starts/us16-negative-with-tail.conf",
        "unquoted-starts/us17-concat-subst-dash-text.conf",
        "unquoted-starts/us18-concat-subst-dash-only.conf",
        "unquoted-starts/us19-concat-subst-double-dash.conf",
        "unquoted-starts/us20-concat-subst-dash-digit.conf",
        "unquoted-starts/us21-concat-subst-digit-text.conf",
        "unquoted-starts/us22-concat-subst-dot-text.conf",
        "unquoted-starts/us23-concat-subst-underscore.conf",
        "unquoted-starts/us24-concat-quoted-dash-text.conf",
        "unquoted-starts/us25-concat-quoted-dot-text.conf",
        "unquoted-starts/us26-concat-quoted-digit-text.conf",
        "unquoted-starts/us27-concat-subst-dash-subst.conf",
        "unquoted-starts/us28-concat-subst-dash-subst-other.conf",
        "unquoted-starts/us29-concat-unquoted-dash-subst.conf",
        "unquoted-starts/us30-concat-quoted-dash-subst.conf",
        // E8 step 4 / S8.1 — unquoted `+` (us31–us59). Outside quotes `+` is legal only
        // inside a valid number run (pullNumber's greedy `[0-9.eE+-]` run, i.e. as the
        // exponent sign after `e`/`E`) or as the `+=` operator. A valid number run
        // followed by other characters concatenates into a string. Success guards here;
        // the error cases (including us59 since the 1.4.10 oracle) are in
        // SIDECAR_ERROR_CONFS next to us15.
        "unquoted-starts/us35-exp-plus.conf",                    // 1e+5     → 100000
        "unquoted-starts/us40-exp-plus-unit.conf",               // 1e+5ms   → "1e+5ms"
        "unquoted-starts/us41-exp-plus-space-unit.conf",         // 1e+5 ms  → "1e+5 ms"
        "unquoted-starts/us42-frac-exp-plus-unit.conf",          // 1.5e+3s  → "1.5e+3s"
        "unquoted-starts/us43-exp-plus-letter-tail.conf",        // 1e+5x    → "1e+5x"
        "unquoted-starts/us44-exp-minus-letter.conf",            // 1e-x     → "1e-x" (no `+`)
        "unquoted-starts/us45-exp-minus-double-exp.conf",        // 1e-5e5   → "1e-5e5" (no `+`)
        "unquoted-starts/us46-negative-frac-exp-plus.conf",      // -1.5e+3  → -1500
        "unquoted-starts/us53-dot-no-frac-exp-plus.conf",        // 1.e+5    → 100000
        // Key position (whole documents; us08/us09 precedent for keys in this group).
        "unquoted-starts/us54-key-exp-plus.conf",                // 1e+5 = 1   → {"1e+5":1}
        "unquoted-starts/us55-key-exp-plus-letter-tail.conf",    // 1e+5x = 1  → {"1e+5x":1}
        // `+=` operator guard — the `+` of the operator is not a reserved-char error.
        // A list prior value is used on purpose: `x = 1` then `x += 2` parses but fails
        // at resolve (WrongType, int concatenated with [2]), which would not isolate `+`.
        "unquoted-starts/us58-plus-equals-list.conf",            // x = [1], x += 2 → [1,2]
        // S8.4 number-lex edges without `+` (us60–us67): which `.`-bearing runs are
        // numbers. The greedy `[0-9.eE+-]` run is kept as a number when Java parses it
        // (`Double.parseDouble` accepts `1.`, `1.e5`), else it falls back to unquoted
        // text. Since Lightbend 1.4.10 a run starting `-.` fails conversion before
        // parseDouble is tried (lightbend/config#861), so `-.5` is text (us63). A
        // leading `.` is not number-lex eligible at all (us65).
        "unquoted-starts/us60-trailing-dot.conf",                // 1.    → 1
        "unquoted-starts/us61-trailing-dot-exp.conf",            // 1.e5  → 100000
        "unquoted-starts/us62-negative-trailing-dot.conf",       // -1.   → -1
        "unquoted-starts/us63-negative-leading-dot.conf",        // -.5   → "-.5" since 1.4.10 (was -0.5; o3co/xx.hocon#140)
        "unquoted-starts/us64-frac-trailing-dot.conf",           // 1.5.  → "1.5."
        "unquoted-starts/us65-leading-dot.conf",                 // .5    → ".5"
        "unquoted-starts/us66-hyphen-dot.conf",                  // -.    → "-."
        "unquoted-starts/us67-trailing-dot-bare-exp.conf",       // 1.e   → "1.e"
        // S8.1/S8.8 unquoted-parens — clarifying fixtures for issue #34 (@cgordon).
        // HOCON.md L274 forbidden set does NOT include `(` or `)`; parens are special
        // only inside include resource syntax (`file(...)`, `required(...)`,
        // `classpath(...)`, `url(...)`). Outside of that contextual use, `(` and `)`
        // are ordinary unquoted-string content. ts.hocon and rs.hocon already match
        // this reading; go.hocon currently emits TokenLParen/TokenRParen as standalone
        // tokens unconditionally — these fixtures pin the cross-impl spec target so
        // go.hocon's fix (tracked at o3co/go.hocon#100) has a Lightbend-faithful
        // ground truth to converge on.
        "unquoted-parens/up01-paren-mid-token.conf",
        "unquoted-parens/up02-paren-leading.conf",
        "unquoted-parens/up03-paren-real-world.conf",
        "unquoted-parens/up04-paren-nested.conf",
        "unquoted-parens/up05-paren-unbalanced-open.conf",
        "unquoted-parens/up06-paren-unbalanced-close.conf",
        // S12.5 include-reservation positive fixtures (cluster 3e). Negative fixtures
        // distributed between SIDECAR_ERROR_CONFS (Lightbend throws) and Lightbend-quirk
        // exclusions (Lightbend silently accepts dotted `include.foo`). See E9 in
        // docs/extra-spec-conventions.md and "Lightbend quirks" in docs/fixture-conventions.md.
        "include-reservation/ir05-include-statement.conf",
        "include-reservation/ir06-quoted-include.conf",
        "include-reservation/ir07-include-non-initial.conf",
        "include-reservation/ir08-include-as-value.conf",
        "include-reservation/ir09-include-file-form.conf",
        "include-reservation/ir11-quoted-include-dotted.conf",
        "include-reservation/ir14-substitution-include-path.conf",
        // Where an include ends (o3co/xx.hocon#129): what may follow it. The rejected
        // forms are in SIDECAR_ERROR_CONFS. ie00-inner.conf is include-only.
        "include-end/ie11-comma-then-field.conf",
        "include-end/ie12-close-brace-then-field.conf",
        "include-end/ie13-comment-then-field.conf",
        // S13a.13 self-ref look-back fixtures (cluster 3f). Per-impl bug (ts/rs/go produce
        // "foofoo" for `a = ${?a}foo` with no prior `a`; spec/Lightbend produce "foo").
        // All 10 positive fixtures are Lightbend-spec-conformant. sr05 (required no prior)
        // is the only error fixture and lives in SIDECAR_ERROR_CONFS below.
        "self-ref-lookback/sr01-optional-no-prior.conf",
        "self-ref-lookback/sr02-optional-no-prior-leading.conf",
        "self-ref-lookback/sr03-optional-no-prior-both-sides.conf",
        "self-ref-lookback/sr04-optional-with-prior.conf",
        "self-ref-lookback/sr06-required-with-prior.conf",
        "self-ref-lookback/sr07-array-optional-no-prior.conf",
        "self-ref-lookback/sr08-array-optional-with-prior.conf",
        "self-ref-lookback/sr09-nested-no-prior.conf",
        "self-ref-lookback/sr10-nested-with-prior.conf",
        "self-ref-lookback/sr11-mutual-ref-forward.conf",
        // S13a.x follow-ups (xx.hocon#27) — fixtures pinning the 4 cross-impl resolver
        // bugs surfaced by S13a.13 cluster 3f Round 2 review. All 5 are Lightbend-
        // spec-conformant (typesafe-config 1.4.3 probe is the authoritative oracle).
        // Bug coverage: sr12/sr13 = nested external ref (Bug #1); sr14 = cache pollution
        // on prior-with-external-ref (Bug #2); sr15 = same-field double-self-ref (Bug
        // #3); sr16 = order-dependent external-then-self-ref (Bug #4).
        "self-ref-lookback/sr12-nested-external-ref-no-prior.conf",
        "self-ref-lookback/sr13-nested-external-ref-with-prior.conf",
        "self-ref-lookback/sr14-cache-prior-external.conf",
        "self-ref-lookback/sr15-double-self-ref.conf",
        "self-ref-lookback/sr16-external-before-self-ref.conf",
        // S13a.12 (HOCON.md L791) — a substitution whose target lies INSIDE the field
        // being defined (`foo : ${foo.a}`) resolves against the field's "below" value,
        // never the final tree. All four impls shared the gap (fixed 2026-08-18 in
        // ts#188 / py#37 / go#192 / rs#173); the sandwich form (sr17) discriminates:
        // below-resolution yields {a:2, c:1}, final-tree resolution yields just {a:2}.
        // Expected sidecars were hand-written from the normative spec example (L791),
        // cross-checked against all four impls, then confirmed byte-identical by the
        // Lightbend oracle (typesafe-config 1.4.6) regeneration on 2026-08-18.
        "self-ref-lookback/sr17-path-prefix-sandwich.conf",
        "self-ref-lookback/sr18-path-prefix-two-layer.conf",
        // S9.2–S9.4 (HOCON.md L291–L304) — triple-quoted string content is
        // preserved verbatim. tq01 discriminates the ts/py/rs port bug found
        // 2026-08-18 by the py.hocon verification wave: their lexers stripped
        // a LEADING newline ("""<LF>hello""" must be "\nhello"); equiv05 has
        // no leading-newline case, which is how the strip survived. tq02/tq03
        // give the escape-literal and trailing-extra-quote rules consumed
        // sidecars (previously equiv-only).
        "triple-quoted/tq01-leading-newline.conf",
        "triple-quoted/tq02-escapes-literal.conf",
        "triple-quoted/tq03-trailing-extra-quotes.conf",
        // tq04: CR and CRLF inside triple quotes are content, verbatim —
        // go.hocon normalized them to LF until 2026-08-19 (the same S9.2
        // family as the ts/py/rs leading-newline strip, discovered on the
        // opposite side of the fence by the E18 emitter review).
        "triple-quoted/tq04-crlf-preserved.conf",
        // tq05: a triple-quoted string as a path element inside `${...}` (xx.hocon#204). tq06 is
        // the SIDECAR_ERROR_CONFS case.
        "triple-quoted/tq05-substitution-path.conf",
        // tq07, tq08: a triple-quoted string as a key and as an include path (xx.hocon#207).
        "triple-quoted/tq07-key.conf",
        "triple-quoted/tq08-include-path.conf",
        // S13.12 (HOCON.md L635) — an undefined optional substitution in
        // array ELEMENT position is not added. Discriminates the ts/py/rs
        // null-fill bug found 2026-08-18 (they yielded [1, null, 3]); the
        // impls' prior ✅ cited equiv04, which contains no array-element case.
        // se02 pins that literal null elements ARE kept; se03 nested arrays;
        // se04 the S13.13 concat-remainder interaction inside an element.
        "subst-optional-element/se01-element-missing.conf",
        "subst-optional-element/se02-literal-null-kept.conf",
        "subst-optional-element/se03-nested-arrays.conf",
        "subst-optional-element/se04-concat-element-remainder.conf",
        // S13.10 success guards for subst-removed-target (xx.hocon#123): the
        // error cases rq01–rq16 and rq29 are in SIDECAR_ERROR_CONFS. These pin what
        // must NOT become an error: an optional reference to a removed field
        // (rq17), the prior value an undefined optional leaves in place
        // (rq18/rq19, the #115 direction), a later definition (rq20), hidden
        // references that are never evaluated (rq21/rq22, S13a.5), an empty
        // parent object (rq23), the include fallback finding a value (rq24),
        // and the optional cycles and self-ref under rq09–rq11 on their own
        // (rq25–rq28) — so a fix that turns the optional itself into an error
        // fails here.
        "subst-removed-target/rq17-optional-ref-ok.conf",
        "subst-removed-target/rq18-prior-value-kept-ok.conf",
        "subst-removed-target/rq19-prior-object-kept-ok.conf",
        "subst-removed-target/rq20-later-value-wins-ok.conf",
        "subst-removed-target/rq21-hidden-reference-ok.conf",
        "subst-removed-target/rq22-hidden-nested-reference-ok.conf",
        "subst-removed-target/rq23-empty-parent-object-ok.conf",
        "subst-removed-target/rq24-include-original-path-ok.conf",
        "subst-removed-target/rq25-optional-cycle-ok.conf",
        "subst-removed-target/rq26-optional-closes-cycle-ok.conf",
        "subst-removed-target/rq27-optional-ref-into-cycle-ok.conf",
        "subst-removed-target/rq28-optional-self-ref-ok.conf",
        // rq30–rq33: EXPECTED-LB success fixtures that fail in all four impls
        // until #125 (single-level prior). Two undefined optionals over a
        // value (or a self-ref chain) lose the bottom layer, so the field looks
        // removed and the #123 rule would turn a config Lightbend loads into an
        // error. #123 therefore ships with #125 / #67; impls mark these pending.
        "subst-removed-target/rq30-two-overrides-then-reference-pending-125.conf",
        "subst-removed-target/rq31-two-optionals-then-reference-pending-125.conf",
        "subst-removed-target/rq32-forward-reference-two-optionals-pending-125.conf",
        "subst-removed-target/rq33-self-ref-chain-then-reference-pending-125.conf",
        // rq34–rq37 (`-window`): #123 moved into the #67 window — configs
        // Lightbend loads that the single-slot #123 branches rejected (a hidden
        // required ref evaluated, an optional cycle under optionals, an optional
        // self-ref through an alias, the default-then-env-override object).
        // Canonical today: rq34 silently loses url in rs/ts/py, rq36 crashes go
        // (go.hocon#218 class), rq37 errors in go. rq38 is in SIDECAR_ERROR_CONFS.
        "subst-removed-target/rq34-default-then-env-override-in-object-window.conf",
        "subst-removed-target/rq35-hidden-required-ref-never-evaluated-window.conf",
        "subst-removed-target/rq36-optional-cycle-under-optionals-window.conf",
        "subst-removed-target/rq37-optional-self-ref-concat-through-alias-window.conf",
        // rq39: sibling-leaf optional overrides of an object default — rs/ts/py
        // silently drop db.host today (go right).
        "subst-removed-target/rq39-sibling-leaf-overrides-keep-defaults-window.conf",
        // S13.11 (HOCON.md L632) through a root-level include (xx.hocon#115):
        // an undefined optional that an included file assigns to a root-level
        // key leaves the including file's prior value in place. rs/ts/py
        // dropped the prior value (io01–io08; io01 is differential fuzz seed
        // 25); go matched Lightbend. io09–io15 are the shapes already right
        // in all four impls (include under a key, nested field, optional
        // after or inside the included file, dotted key, self-ref across the
        // include, no include) — the bug is specific to a root-level include.
        // io16 (added after the guards were numbered; S14b.3 L1000) is the same
        // include-merge loss without an optional: an included `a = ${b}` must
        // merge with a's prior object, as in one file; rs/ts/py drop the prior.
        "include-optional-prior/io01-fuzz-seed-25.conf",
        "include-optional-prior/io02-prior-object-and-reference.conf",
        "include-optional-prior/io03-prior-scalar.conf",
        "include-optional-prior/io04-prior-array.conf",
        "include-optional-prior/io05-both-optionals-undefined.conf",
        "include-optional-prior/io06-object-concat-keeps-prior.conf",
        "include-optional-prior/io07-nested-include.conf",
        "include-optional-prior/io08-optional-path-reference.conf",
        "include-optional-prior/io09-include-under-key-ok.conf",
        "include-optional-prior/io10-include-under-key-nested-ok.conf",
        "include-optional-prior/io11-optional-after-included-value-ok.conf",
        "include-optional-prior/io12-optional-inside-included-file-ok.conf",
        "include-optional-prior/io13-dotted-key-ok.conf",
        "include-optional-prior/io14-self-ref-across-include-ok.conf",
        "include-optional-prior/io15-no-include-ok.conf",
        "include-optional-prior/io16-object-subst-merges-prior.conf",
        // io17/io18: #67-window acceptance rows found by the #115 reviews — a
        // single-slot "keep the including value as the prior" fix evaluates a
        // hidden array under an included object (io17, go fails today) and
        // leaks a scoped prior into ${a} (io18). io19 is in SIDECAR_ERROR_CONFS.
        "include-optional-prior/io17-hidden-array-under-included-object.conf",
        "include-optional-prior/io18-scoped-prior-not-leaked.conf",
        "include-optional-prior/io20-self-ref-folded-under-included-concat.conf",
        // optional-cycle-repeat/ (go.hocon#218, rs.hocon#199): a substitution
        // cycle written twice overflowed the stack in go and rs (process crash)
        // and gave a ParseError in ts/py. oc02 is in SIDECAR_ERROR_CONFS.
        "optional-cycle-repeat/oc01-optional-cycle-twice.conf",
        "optional-cycle-repeat/oc03-optional-cycle-twice-in-concat.conf",
        "optional-cycle-repeat/oc04-optional-cycle-repeated-by-include.conf",
        "optional-cycle-repeat/oc05-optional-cycle-once-ok.conf",
        "optional-cycle-repeat/oc06-optional-cycle-then-value-ok.conf",
        // resolution-model/ (docs/resolution-model.md, #67/#125-#128 window): o3co-authored
        // cases whose answer is Lightbend's. The cases whose answer is an E23 / o3co
        // decision carry a <name>.expectation.md and are NOT listed here: their expected
        // files come from `make generate-model` (generate/reference-model/), which refuses
        // any case listed in this file. Errors are in SIDECAR_ERROR_CONFS.
        "resolution-model/rv001-br-a-concat-self.conf",
        "resolution-model/rv002-br-a-opt-self.conf",
        "resolution-model/rv003-br-bar-nested.conf",
        "resolution-model/rv004-br-bar-x.conf",
        "resolution-model/rv005-br-db-url.conf",
        "resolution-model/rv006-br-early-o.conf",
        "resolution-model/rv007-br-outer-use.conf",
        "resolution-model/rv008-br-py-A.conf",
        "resolution-model/rv009-br-py-B.conf",
        "resolution-model/rv010-br-server-concat-self.conf",
        "resolution-model/rv012-e23-p2-bfirst.conf",
        "resolution-model/rv013-e23-p2.conf",
        "resolution-model/rv014-e23-start.conf",
        "resolution-model/rv015-e23-x1-bfirst.conf",
        "resolution-model/rv016-e23-x1.conf",
        "resolution-model/rv017-e23-x2.conf",
        "resolution-model/rv018-e23-x3.conf",
        "resolution-model/rv019-e23-x4.conf",
        "resolution-model/rv020-fo-e23-x3-swap.conf",
        "resolution-model/rv022-pye-01.conf",
        "resolution-model/rv023-pye-03.conf",
        "resolution-model/rv024-pye-04.conf",
        "resolution-model/rv025-pye-05.conf",
        "resolution-model/rv026-pye-06.conf",
        "resolution-model/rv027-pye-07.conf",
        "resolution-model/rv028-pye-08.conf",
        "resolution-model/rv029-pye-09.conf",
        "resolution-model/rv030-pye-10.conf",
        "resolution-model/rv031-pye-11.conf",
        "resolution-model/rv032-pye-12.conf",
        "resolution-model/rv035-pye-15.conf",
        "resolution-model/rv036-pye-16.conf",
        "resolution-model/rv037-pye-17.conf",
        "resolution-model/rv038-pye-18.conf",
        "resolution-model/rv040-pye-22.conf",
        "resolution-model/rv042-pyp-p01.conf",
        "resolution-model/rv043-pyp-p02.conf",
        "resolution-model/rv044-pyp-p03.conf",
        "resolution-model/rv045-pyp-p04.conf",
        "resolution-model/rv046-pyp-p05.conf",
        "resolution-model/rv047-pyp-p06.conf",
        "resolution-model/rv048-pyp-p07.conf",
        "resolution-model/rv049-pyp-p08.conf",
        "resolution-model/rv050-pyp-p09.conf",
        "resolution-model/rv052-pyp-p11.conf",
        "resolution-model/rv053-pyp-p12.conf",
        "resolution-model/rv054-pyp-p13.conf",
        "resolution-model/rv056-pyp-p15.conf",
        "resolution-model/rv057-pyp-p16.conf",
        "resolution-model/rv058-pyp-p17.conf",
        "resolution-model/rv059-pyp-p18.conf",
        "resolution-model/rv060-pyp-p19.conf",
        "resolution-model/rv063-pyp-p22.conf",
        "resolution-model/rv064-pyp-p23.conf",
        "resolution-model/rv065-pyp-p24.conf",
        "resolution-model/rv068-rv-a-concat-list.conf",
        "resolution-model/rv069-rv-dm-top-ignores.conf",
        "resolution-model/rv070-rv-empty-ancestor.conf",
        "resolution-model/rv071-rv-empty-obj-entry.conf",
        "resolution-model/rv072-rv-flag-include.conf",
        "resolution-model/rv073-rv-flag-top-parse.conf",
        "resolution-model/rv074-rv-flag-top-walk.conf",
        "resolution-model/rv075-rv-fold-remainder.conf",
        "resolution-model/rv076-rv-inc-bottom-subst.conf",
        "resolution-model/rv077-rv-inc-own-path-undefined.conf",
        "resolution-model/rv078-rv-lookback-through-list-anc.conf",
        "resolution-model/rv082-rv-own-path-concat-single.conf",
        "resolution-model/rv085-rv-pluseq-include.conf",
        "resolution-model/rv086-rv-pluseq-nested-include.conf",
        "resolution-model/rv087-rv-restrict-list-opt.conf",
        "resolution-model/rv088-rv-restricted-dm-late.conf",
        "resolution-model/rv091-rv-shadow-merge.conf",
        "resolution-model/rv092-rv-sibling-inprog.conf",
        "resolution-model/rv098-rv-y10.conf",
        "resolution-model/rv100-tsc-c02.conf",
        "resolution-model/rv101-tsc-c03.conf",
        "resolution-model/rv102-tsc-c04.conf",
        "resolution-model/rv103-tsc-c05.conf",
        "resolution-model/rv104-tsc-c06.conf",
        "resolution-model/rv105-tsc-c07.conf",
        "resolution-model/rv106-tsc-c08.conf",
        "resolution-model/rv107-tsc-c09.conf",
        "resolution-model/rv108-tsk-k1.conf",
        "resolution-model/rv109-tsk-k2.conf",
        "resolution-model/rv110-tsk-k3.conf",
        "resolution-model/rv111-tsk-k4.conf",
        "resolution-model/rv112-tsk-k5.conf",
        "resolution-model/rv124-alias-presence-other-view.conf",
        "resolution-model/rv125-pe013-appends-after-substituted-object.conf",
        "resolution-model/rv126-pe013-nonempty-base.conf",
        "resolution-model/rv127-presence-below-first-key.conf",
        "resolution-model/rv128-presence-below-first-key-reader-first.conf",
        "resolution-model/rv129-substituted-object-drops-ignored-fallbacks.conf",
        "resolution-model/rv130-concat-list-element-whitespace.conf",
        "resolution-model/rv132-merged-leaf-alias.conf",
        "resolution-model/rv133-merged-leaf-alias-deep.conf",
        "resolution-model/rv134-merged-leaf-alias-three-layers.conf",
        "resolution-model/rv135-merged-leaf-alias-self-concat.conf",
        "resolution-model/rv136-merged-leaf-alias-include.conf",
        "resolution-model/rv137-merged-leaf-alias-substituted-base.conf",
        "resolution-model/rv138-merged-leaf-alias-reader.conf",
        // resolve-memo/ (#67 / #125 window step (a)): resolved values must be
        // memoized per value instance, not per path. rs/ts/py cache a value
        // computed for a lower layer under the live path (rm01, zig-hocon 033;
        // go errors), or computed while another field was resolving (rm02, in
        // SIDECAR_ERROR_CONFS). rm03 is a guard: a path through an
        // object-valued alias (go fails it until the #67 window lands).
        "resolve-memo/rm01-lower-layer-not-cached-under-live-path.conf",
        "resolve-memo/rm03-path-through-alias.conf",
        // stack-override/ (#67 / #125 window, E23 "re-enter"): the common
        // defaults-then-override shape. so01 and so04 fail in all four impls today
        // (so04: rs/ts/py give url :8080 with port 80); so03 fails in go. so02 (one
        // concatenation) is in SIDECAR_ERROR_CONFS.
        "stack-override/so01-defaults-then-override-object.conf",
        "stack-override/so03-reference-from-outside.conf",
        "stack-override/so04-override-object-written-first.conf",
        // rv139, rv141, rv143-rv146, rv148: §10.3 limits after a cycle break; Lightbend has no limit
        // and these load (rv140, rv142, rv147, rv149 fail with the limit: model-generated, see their
        // .expectation.md)
        "resolution-model/rv139-limit-self-ref-large-acyclic.conf",
        "resolution-model/rv141-limit-budget-41-values.conf",
        "resolution-model/rv143-limit-self-reentry-does-not-arm.conf",
        "resolution-model/rv144-limit-own-path-does-not-arm.conf",
        "resolution-model/rv145-limit-region-ends-with-outermost-frame.conf",
        "resolution-model/rv146-limit-budget-62-values-edge-cases.conf",
        "resolution-model/rv148-limit-budget-escaped-surrogates-loads.conf",
        // rv171: §10.4, the size of a value; Lightbend has no limit and this one loads (rv170, rv172, rv173
        // fail with the limit: model-generated)
        "resolution-model/rv171-size-built-at-the-limit.conf",
        // rv150-rv153: a reference §5.5 creates is one marker however often it is created
        // (resolution-model §6.1 / §10.1 / J8, round 3; rv150, rv152, rv153 recursed without bound in
        // the model, py and ts; rv151 is the reader-last order guard). rv154 / rv155 (J8's cost) are
        // model-generated, see their .expectation.md
        "resolution-model/rv150-created-subst-marker-reader-first.conf",
        "resolution-model/rv151-created-subst-marker-reader-last.conf",
        "resolution-model/rv152-created-subst-marker-other-field.conf",
        "resolution-model/rv153-created-subst-marker-pluseq.conf",
        // rv156-rv158: an object concatenation joined while parsing, with several entries per key
        // (resolution-model §10.2 item 8; the round-3 review found the model crashing on rv156)
        "resolution-model/rv156-parse-concat-multi-entry-stacks.conf",
        "resolution-model/rv157-parse-concat-multi-entry-stacks-both.conf",
        "resolution-model/rv158-parse-concat-multi-entry-stacks-list.conf",
        // rv159, rv160, rv162: §10.2 items 8-9 must not change an outcome (ts#249's round-3 alignment
        // found the model's item 9 and item 8 doing so; rv161 is the item 10 case, an error, below)
        "resolution-model/rv159-fold-object-holding-look-back.conf",
        "resolution-model/rv160-fold-alias-object-holding-look-back.conf",
        "resolution-model/rv162-in-place-write-after-resolved-check.conf",
        // rv164: §11 J10's document-list shape where Lightbend and the reference model agree (rv163, where
        // they differ, is model-generated; see its .expectation.md); rv165 (an error) is below
        "resolution-model/rv164-document-list-copy-count-reader-whole.conf",
        // rv166-rv168: the C2 root-cause round (#67). rv166 / rv167: a raw restricted leaf carries the
        // look-back view's mappings below it (resolution-model §3.4, #158), reader first and last;
        // rv168: an EMPTY-mapped key other than the restriction's is absent from a restricted result (§4.3)
        "resolution-model/rv166-restricted-leaf-look-back-view-reader-first.conf",
        "resolution-model/rv167-restricted-leaf-look-back-view-reader-last.conf",
        "resolution-model/rv168-restricted-result-empty-key-absent.conf",
        // S3.1 empty-file fixtures (cluster 3h). An empty document is valid HOCON
        // parsing to `{}` (L134 brace-omission relaxation; L130-132 is the JSON
        // baseline). The `{}` sidecars emitted here are normative — per-impl
        // conformance tests assert them directly, no override list. (The original
        // cluster 3h reject-posture was revoked 2026-07-23; see E10 in
        // docs/extra-spec-conventions.md.)
        "empty-file/ef01-empty.conf",
        "empty-file/ef02-whitespace-only.conf",
        "empty-file/ef03-newlines-only.conf",
        "empty-file/ef04-comment-only.conf",
        "empty-file/ef05-bom-only.conf",
        "empty-file/ef06-mixed-ws-comment.conf",
        // S21.4 single-letter byte abbreviation fixtures (cluster 3h). Lightbend
        // ground truth is binary (powers of two): K=1024, M=1048576, etc.
        // Per-impl tests call getBytes("b") and assert numeric byte counts;
        // the -expected.json sidecars pin only the raw string value preserved
        // through parse (the byte-count assertion is at the accessor layer).
        "byte-single-letter/bsl01-1K.conf",
        "byte-single-letter/bsl02-1k.conf",
        "byte-single-letter/bsl03-1M.conf",
        "byte-single-letter/bsl04-1G.conf",
        "byte-single-letter/bsl05-1T.conf",
        "byte-single-letter/bsl06-1P.conf",
        "byte-single-letter/bsl07-1E.conf",
        "byte-single-letter/bsl08-1024K.conf",
        "byte-single-letter/bsl09-05K.conf",
        // S8.6 in key position (xx.hocon issue #42, v1.5.3). Lightbend accepts hyphen-start
        // segments in field keys when the key is built via space-concat (S10.8), via dot
        // (S11.1), or as the first token in a key path. The S8.6 "begin with `-` requires
        // digit" rule was always intended for value-position lexing; key-position is governed
        // by path-element parsing rules. ts/rs/go previously over-enforced S8.6 on each key
        // segment regardless of position — these fixtures pin the Lightbend-aligned behavior.
        // See docs/extra-spec-conventions.md E13.
        "key-hyphen-position/kh01-space-concat-hyphen-tail.conf",
        "key-hyphen-position/kh02-dotted-then-space-hyphen-tail.conf",
        "key-hyphen-position/kh03-quoted-then-space-hyphen-tail.conf",
        "key-hyphen-position/kh04-space-concat-dot-hyphen-start.conf",
        "key-hyphen-position/kh05-first-token-hyphen-start.conf",
        "key-hyphen-position/kh06-trailing-hyphen-only.conf",
        "key-hyphen-position/kh07-dot-hyphen-start-segment.conf",
        // kh08: hyphen-then-digit branch — distinguishes "S8.6 not enforced at all in key"
        // from "S8.6 still triggers number-lex on hyphen-then-digit". Lightbend accepts
        // `foo -1bar = 1` verbatim as a single space-concat key. Without this fixture an impl
        // could pass kh01-kh07 (which all use `-` not-followed-by-digit) while still applying
        // value-side number-lex to the `-1bar` segment.
        "key-hyphen-position/kh08-space-concat-hyphen-digit-tail.conf",
        // kh09: the same inside `${...}` (xx.hocon#204).
        "key-hyphen-position/kh09-substitution-hyphen-start.conf",
        // Path-expression whitespace preservation (xx.hocon issue #42 comment, v1.5.3).
        // Lightbend preserves literal whitespace adjacent to dots in path expressions —
        // the segment between two dots (or between a dot and the key/value separator) is
        // taken verbatim from the source. ts/rs/go previously stripped leading whitespace
        // on segments following a dot. These fixtures pin the Lightbend-aligned behavior.
        // pw06 is the boundary case: a trailing dot before separator still errors (BadPath),
        // i.e. whitespace adjacency does not relax the trailing-dot rule. pw04 has no
        // whitespace adjacent to a dot — it is a combined-regression guard verifying the
        // path-WS loosening does not regress the S10.8-only case. pw07 pins HOCON_WS tab
        // coverage; HOCON_WS includes tab so the path-WS rule must preserve it the same
        // way it preserves space.
        "path-expr-whitespace/pw01-space-after-dot.conf",
        "path-expr-whitespace/pw02-space-both-sides-of-dot.conf",
        "path-expr-whitespace/pw03-space-before-dot.conf",
        "path-expr-whitespace/pw04-space-concat-both-segments.conf",
        "path-expr-whitespace/pw05-multi-whitespace-both-sides.conf",
        "path-expr-whitespace/pw07-tab-after-dot.conf",
        // The same inside `${...}` (xx.hocon#199): whitespace next to a dot is part of the element,
        // what follows the `${` and precedes the `}` is not (pw09), and whitespace alone between two
        // dots is an element (pw10). pw12 and pw13 are the SIDECAR_ERROR_CONFS cases.
        "path-expr-whitespace/pw08-substitution-space-next-to-dot.conf",
        "path-expr-whitespace/pw09-substitution-outer-space-dropped.conf",
        "path-expr-whitespace/pw10-substitution-whitespace-only-element.conf",
        "path-expr-whitespace/pw11-substitution-space-finds-nothing.conf",
        // include-env-fallback fixtures (go.hocon#128 cross-impl). Pin the
        // include-child `${?ENV}` env-with-default pattern: when the env var
        // is unset, the prior duplicate-key assignment must remain — the
        // include boundary is invisible to S7.1 + S13.2/S13.11 + S14b.2
        // duplicate-key + optional-substitution semantics. go.hocon v1.4.1–
        // v1.5.2 dropped this prior across a separate lenient-resolve pass
        // (priorValues stripped at the include-child boundary), fixed in
        // go.hocon v1.5.3 / #129. These fixtures route through the native
        // Lightbend path with `setUseSystemEnvironment(false)` (see HERMETIC_
        // NO_ENV_GROUPS below) so the env-unset case is bit-exact-stable
        // regardless of the generator's host environment.
        "include-env-fallback/iev01-env-unset-preserves-prior-default.conf",
    };

    // Fixture groups that must be generated with system environment access
    // disabled, so the expected JSON is bit-exact-stable across machines.
    // Used for `${?ENV}`-fallback-shaped fixtures where the bug case under
    // test is the env-UNSET branch — if a host happened to define the same
    // env name, the generator would silently bake the host value into the
    // expected JSON. setUseSystemEnvironment(false) at resolve time forces
    // the optional substitution to its undefined branch.
    static final String[] HERMETIC_NO_ENV_GROUPS = {
        "include-env-fallback/",
        "subst-removed-target/",
        "include-optional-prior/",
        "optional-cycle-repeat/",
        "resolution-model/",
        // rm02 must stay an error: Lightbend reads ${gh67_y.c} from an env var
        // of that name when the document has no such field.
        "resolve-memo/",
    };

    // Resolve options for a SUCCESS_CONFS or SIDECAR_ERROR_CONFS entry: env
    // lookup is disabled for HERMETIC_NO_ENV_GROUPS, so a host variable can
    // neither leak into an expected JSON nor make an error fixture resolve.
    static ConfigResolveOptions resolveOptionsFor(String confName) {
        for (String prefix : HERMETIC_NO_ENV_GROUPS) {
            if (confName.startsWith(prefix)) {
                return ConfigResolveOptions.defaults().setUseSystemEnvironment(false);
            }
        }
        return ConfigResolveOptions.defaults();
    }

    // S23.4 properties-conflict fixtures (cluster 3h). Lightbend's direct
    // ConfigFactory.parseFile(...properties) applies the spec L1485 "object wins"
    // rule correctly (within a single .properties file, dotted keys always win
    // over scalar conflicts regardless of input order). Lightbend's `include`
    // code path through a wrapping .conf is order-dependent and does NOT match
    // spec — we deliberately bypass `include` here and parse the .properties
    // directly to obtain spec-compliant ground truth. Per-impl tests load the
    // .properties via each impl's parseProperties() / propsToObjectVal()
    // equivalent (NOT via include), asserting the resulting nested object.
    static final String[] PROPERTIES_CONFS = {
        "properties-conflict/pc01-forward.properties",
        "properties-conflict/pc02-reverse.properties",
        "properties-conflict/pc03-deep-forward.properties",
        "properties-conflict/pc04-deep-reverse.properties",
        // properties-syntax fixtures: what java.util.Properties actually does,
        // recorded from the Lightbend oracle.
        //
        // These do NOT assert a required behaviour today. S23.5 (backslash
        // continuation) and S23.6 (unicode escapes) are marked out-of-scope in
        // spec-checklist.md, and each implementation's README says the
        // .properties reader handles basic key=value only. The fixtures exist so
        // that the decision can be revisited against real numbers rather than
        // guesses, and so any implementation that does go further has an oracle
        // to check itself against.
        //
        // Two of the behaviours here are covered by no checklist item at all:
        // whitespace alone separating key from value (ps03), and a value keeping
        // its trailing whitespace (ps04). Those are undeclared divergences
        // rather than declared carve-outs.
        //
        // ps04 depends on TRAILING SPACES in the fixture: do not let an editor
        // or formatter strip them.
        "properties-syntax/ps01-continuation.properties",
        "properties-syntax/ps02-escapes.properties",
        "properties-syntax/ps03-separators.properties",
        "properties-syntax/ps04-value-whitespace.properties",
        "properties-syntax/ps05-astral.properties",
    };

    // Conf files expected to produce a parse/resolve error and have a plain-text
    // .error sidecar written to expected/hocon/<group>/<name>.error (format: ErrorCategory.sidecar).
    // Cross-impl conformance tests assert the sidecar's Category (no message matching).
    // Shared convention for clusters 3b, 3c, 3e, 3f and any future cluster using the
    // .error sidecar pattern (see docs/fixture-conventions.md).
    static final String[] SIDECAR_ERROR_CONFS = {
        // §1.3 rules 0 and 4: an object with no index key (na16; na21 with a substitution) or an empty object (na17) next to
        // a list is not converted, and the join is a WrongType error, as in Lightbend.
        "numeric-obj-array/na16-concat-no-eligible.conf",
        "numeric-obj-array/na17-concat-empty-object.conf",
        "numeric-obj-array/na21-concat-substitution-no-eligible.conf",
        // S11.7 empty path segments in KEY position (xx.hocon#68). The spec's own
        // examples: "`a..b` is invalid", "a path that starts or ends with a `.` is
        // invalid". pe07 (quoted empty segment, S11.6) is the SUCCESS_CONFS guard,
        // and pe08 pins the substitution-path position that all four impls already
        // reject — the key position is the gap.
        "path-empty-segment/pe01-adjacent-dots.conf",
        "path-empty-segment/pe02-leading-dot.conf",
        "path-empty-segment/pe03-trailing-dot.conf",
        "path-empty-segment/pe04-triple-dots.conf",
        "path-empty-segment/pe05-adjacent-dots-nested.conf",
        "path-empty-segment/pe06-triple-dots-quoted-empty.conf",
        "path-empty-segment/pe08-subst-adjacent-dots.conf",
        // S8.1 backtick — the one forbidden character (HOCON.md L245-247) that the
        // impls' unquoted-string lexers still accept (xx.hocon#68). uf04 (backtick
        // inside a quoted string, legal) is the SUCCESS_CONFS guard.
        "unquoted-forbidden/uf01-backtick-value.conf",
        "unquoted-forbidden/uf02-backtick-key.conf",
        "unquoted-forbidden/uf03-backtick-mid-token.conf",
        // S8.1 `:` and `=` after a value (an unquoted string, a number, a substitution), in a
        // field, a list item and a nested object: Lightbend 1.4.10 rejects every one ("Expecting
        // end of input or a comma, got ':'"). ts, py and rs read them as text and concatenate
        // (`a = x:y` -> "x:y"); go rejects them. uf12 is the SUCCESS_CONFS guard.
        "unquoted-forbidden/uf05-colon-in-value.conf",
        "unquoted-forbidden/uf06-equals-in-value.conf",
        "unquoted-forbidden/uf07-colon-after-number.conf",
        "unquoted-forbidden/uf08-equals-spaced-in-value.conf",
        "unquoted-forbidden/uf09-colon-in-list-item.conf",
        "unquoted-forbidden/uf10-equals-in-nested-value.conf",
        "unquoted-forbidden/uf11-colon-after-substitution.conf",
        // `//` inside `${...}` (xx.hocon#200): a comment start, which a path expression cannot
        // hold, also with an optional substitution. uf17 is the SUCCESS_CONFS guard.
        "unquoted-forbidden/uf13-comment-start-in-optional-substitution.conf",
        "unquoted-forbidden/uf14-comment-start-after-space-in-substitution.conf",
        "unquoted-forbidden/uf15-comment-start-in-required-substitution.conf",
        "unquoted-forbidden/uf16-comment-start-as-substitution-path.conf",
        // `"""` inside `${...}` opens a triple-quoted string, which one `"` does not close
        // (xx.hocon#204).
        "triple-quoted/tq06-substitution-path-unterminated.conf",
        // S1.2.4 raw C0 control (U+0000-U+001F) inside a double-quoted (non-triple) string
        // (xx.hocon#130). The four impls rejected only LF (subst-tokenize/st-err07);
        // tab, CR, U+0001, U+001F and NUL were accepted in every position. Lightbend
        // rejects all of them in value, key, substitution-path and include position.
        // qc09-qc12 are the SUCCESS_CONFS guards.
        "quoted-control/qc01-tab-value.conf",
        "quoted-control/qc02-u0001-value.conf",
        "quoted-control/qc03-nul-value.conf",
        "quoted-control/qc04-u001f-value.conf",
        "quoted-control/qc05-cr-value.conf",
        "quoted-control/qc06-tab-key.conf",
        "quoted-control/qc07-tab-subst-path.conf",
        "quoted-control/qc08-tab-include.conf",
        // Whitespace predicate (xx.hocon#168): U+0085 (NEL) between two lists or two objects is unquoted
        // text, not whitespace that the concatenation drops (docs/resolution-model.md §1.3 rule 3), so
        // the join is a WrongType error. The reference model counted NEL as whitespace (str.isspace).
        "whitespace-predicate/wp01-nel-between-lists.conf",
        "whitespace-predicate/wp02-nel-between-objects.conf",
        // S13.10 (HOCON.md L627) — a REQUIRED substitution whose target field
        // was removed by an undefined optional (S13.11) is unresolved, so it
        // is an error (xx.hocon#123). All four impls dropped it silently: the
        // referring field vanished or became {}, the array element was
        // skipped (rq04), or the concat treated it as empty (rq05–rq07) — the
        // S13.11–S13.14 rules, which are for ${?} only. rq11–rq13 are the
        // zig-hocon conformance rows self-referential-examples/041 and
        // include-substitution/010 and /015; rq14 reaches the removed field
        // through the include fallback to the original path; rq15 (merge, not
        // hidden) and rq16 (kept prior value is the reference) bound the
        // S13a.5 and #115 rules. rq29 (added after the success guards were
        // numbered) pins that a fixed-up path that is found but removed does
        // not fall back to the original path. A required self-ref whose only
        // prior was removed (`a = ${?U}` / `a = ${a}`) is deliberately not
        // here: it cannot be told apart from `a = 1` / `a = ${?U}` /
        // `a = ${a}` (Lightbend: {"a":1}) without the multi-level prior of
        // #125. Success guards are in
        // SUCCESS_CONFS.
        "subst-removed-target/rq01-required-to-removed-field.conf",
        "subst-removed-target/rq02-forward-ref.conf",
        "subst-removed-target/rq03-both-optionals-undefined.conf",
        "subst-removed-target/rq04-array-element.conf",
        "subst-removed-target/rq05-string-concat.conf",
        "subst-removed-target/rq06-object-concat.conf",
        "subst-removed-target/rq07-array-concat.conf",
        "subst-removed-target/rq08-nested-path.conf",
        "subst-removed-target/rq09-optional-cycle.conf",
        "subst-removed-target/rq10-optional-self-ref.conf",
        "subst-removed-target/rq11-optional-closes-cycle.conf",
        "subst-removed-target/rq12-include-fixed-up-path.conf",
        "subst-removed-target/rq13-include-both-paths-removed.conf",
        "subst-removed-target/rq14-include-original-path-removed.conf",
        "subst-removed-target/rq15-merged-not-hidden.conf",
        "subst-removed-target/rq16-kept-prior-is-required-ref.conf",
        "subst-removed-target/rq29-include-fixed-up-removed-original-set.conf",
        // rq38 (`-window`): no value may be invented for a path through a list
        // (rs/py #123 branches gave c = 1).
        "subst-removed-target/rq38-no-value-invented-through-list-window.conf",
        "subst-removed-target/rq40-optional-closes-cycle-over-prior-object-window.conf",
        // io19: the including file's required ${gh115_missing} is live under the
        // included object (E16), so it is an error — accepted by rs/ts/py today,
        // so the #115 redesign is BREAKING for it. oc02: the required form of
        // the cycle-written-twice crash (go.hocon#218 / rs.hocon#199).
        "include-optional-prior/io19-live-prior-required-missing.conf",
        "optional-cycle-repeat/oc02-required-cycle-twice.conf",
        // resolution-model/: Lightbend-aligned error cases (see SUCCESS_CONFS).
        "resolution-model/rv011-br-top-seen.conf",
        // rv161: §10.2 item 10 must not turn this error into a value (ts#249's round-3 alignment); the
        // category differs (model CycleError, Lightbend ResolveError: agrees-except-category, #153)
        "resolution-model/rv161-multi-entry-restricted-result-walked-again.conf",
        // rv165: §11 J10's document-list shape; the error is Lightbend's unresolved ${m}
        "resolution-model/rv165-document-list-copy-count-error-category.conf",
        // rv117, rv118: §11 J1 (v5, 2026-11-29): a lookup through a partial stack whose key's collected stack
        // holds a non-object entry is not found, as Lightbend's peek gives up (rv119, all objects, stays o3co-J1)
        "resolution-model/rv117-rv-restricted-dm.conf",
        "resolution-model/rv118-rv-restricted-dm2.conf",
        // rv169: §11 J1's not-found is kept per (path, view) (C2 review: no fixture pinned the memo)
        "resolution-model/rv169-peek-not-found-kept-per-view.conf",
        "resolution-model/rv021-fo-rv-restricted-then-full.conf",
        "resolution-model/rv033-pye-13.conf",
        "resolution-model/rv034-pye-14.conf",
        "resolution-model/rv039-pye-20.conf",
        "resolution-model/rv041-pye-23.conf",
        "resolution-model/rv051-pyp-p10.conf",
        "resolution-model/rv055-pyp-p14.conf",
        "resolution-model/rv061-pyp-p20.conf",
        "resolution-model/rv062-pyp-p21.conf",
        "resolution-model/rv066-pyp-p25.conf",
        "resolution-model/rv067-pyp-p30.conf",
        "resolution-model/rv079-rv-merged-leaf-ext.conf",
        "resolution-model/rv080-rv-merged-leaf.conf",
        "resolution-model/rv081-rv-nonobj-middle.conf",
        "resolution-model/rv083-rv-partial-shadow.conf",
        "resolution-model/rv089-rv-self-bottom-noenv.conf",
        "resolution-model/rv090-rv-self-single.conf",
        "resolution-model/rv093-rv-single-alias-cycle.conf",
        "resolution-model/rv094-rv-single-alias-opt.conf",
        "resolution-model/rv095-rv-xd1.conf",
        "resolution-model/rv096-rv-xd2.conf",
        "resolution-model/rv097-rv-y1.conf",
        "resolution-model/rv099-tsc-c01.conf",
        "resolution-model/rv084-rv-pluseq-concat-elem.conf",
        "resolution-model/rv123-alias-presence-renamed.conf",
        // resolve-memo/ rm02: gh67_y is a list, so ${gh67_y.c} names no field
        // (rs/ts/py cached b's field under gh67_y.c). stack-override/ so02: the so01 shape written
        // as one concatenation re-enters server (E23). See SUCCESS_CONFS.
        "resolve-memo/rm02-no-cache-leak-into-list-path.conf",
        "stack-override/so02-same-as-one-concatenation.conf",
        "concat-errors/ce01-array-plus-object.conf",
        "concat-errors/ce02-object-plus-array.conf",
        "concat-errors/ce03-array-plus-scalar.conf",
        "concat-errors/ce04-scalar-plus-array.conf",
        // ce05: Lightbend up to 1.4.9 silently accepted "a = { b: 1 } x" (object wins,
        // trailing scalar discarded); 1.4.10 rejects it (lightbend/config#862), as E5
        // and S10.13 require, so it now has a .error sidecar like ce01–ce04.
        "concat-errors/ce05-object-plus-scalar.conf",
        "concat-errors/ce06-scalar-plus-object.conf",
        "concat-errors/ce07-subst-obj-plus-array.conf",
        "concat-errors/ce08-subst-array-plus-obj.conf",
        "concat-errors/ce10-empty-array-plus-object.conf",
        "concat-errors/ce11-array-plus-empty-object.conf",
        "concat-errors/ce12-string-concat-resolved-array.conf",
        "concat-errors/ce13-string-concat-resolved-object.conf",
        "concat-errors/ce14-optional-missing-mid-concat.conf",
        // S8.6 us15: Lightbend errors on reserved `+` outside quotes in the unquoted tail.
        // Strict-spec impl would also lex-error (number(1) backtrack from `e+`, then `+` as
        // reserved char). Both produce "some error" — conformance test asserts error raised.
        "unquoted-starts/us15-incomplete-exp.conf",
        // E8 step 4 / S8.1 — every other unquoted `+` is an error: a number run that
        // contains `+` but is not a valid number (us31–us33, us49–us52, us59), a leading
        // `+` (us34), and a `+` that is not part of a number run at all (us36–us39, us47,
        // us48, and key position us56/us57). Success guards are in SUCCESS_CONFS.
        "unquoted-starts/us31-plus-between-digits.conf",         // 1+2
        "unquoted-starts/us32-plus-after-version.conf",          // 1.2.3+build
        "unquoted-starts/us33-plus-semver-build.conf",           // 1.0.0+abc
        "unquoted-starts/us34-leading-plus.conf",                // +1
        "unquoted-starts/us36-plus-after-digit-letter.conf",     // 1x+2
        "unquoted-starts/us37-plus-after-letters.conf",          // abc+1
        "unquoted-starts/us38-plus-trailing.conf",               // abc+
        "unquoted-starts/us39-plus-between-letters.conf",        // a+b
        "unquoted-starts/us47-letter-then-exp-plus.conf",        // x1e+5
        "unquoted-starts/us48-leading-dot-exp-plus.conf",        // .5e+3
        // us59 (-.5e+3): a success up to Lightbend 1.4.9 (-500). Since 1.4.10 `-` still
        // starts number-lexing, but a run starting `-.` fails conversion (E8 step 3,
        // lightbend/config#861), so its `+` is outside a number: a parse error (E8
        // step 4). o3co/xx.hocon#140.
        "unquoted-starts/us59-negative-leading-dot-exp-plus.conf", // -.5e+3
        "unquoted-starts/us49-exp-plus-trailing-frac.conf",      // 1e+5.5
        "unquoted-starts/us50-exp-plus-trailing-frac-alt.conf",  // 1e+5.2
        "unquoted-starts/us51-exp-plus-double-exp.conf",         // 1e+5e5
        "unquoted-starts/us52-exp-plus-trailing-minus.conf",     // 1e+5-
        "unquoted-starts/us56-key-plus-between-letters.conf",    // a+b = 1
        "unquoted-starts/us57-key-dotted-exp-plus.conf",         // a.1e+5 = 1
        // S12.5 include-reservation negative fixtures (cluster 3e). Lightbend throws on
        // ir01/ir02/ir10/ir12/ir13 via the include-statement parser (text after `include`
        // is not a valid include argument). Lightbend EXCLUDES (quirks):
        //   - ir03 `include.foo = 1`: tokenizer joins into single unquoted, PathParser
        //     splits later → silently accepted as key path
        //   - ir04 `a = { include.bar = 1 }`: same mechanism inside nested object
        // Both are documented under §Lightbend quirks in docs/fixture-conventions.md and
        // E9 in docs/extra-spec-conventions.md. Per-impl tests load ir03/ir04 directly.
        "include-reservation/ir01-include-equals.conf",
        "include-reservation/ir02-include-colon.conf",
        "include-reservation/ir10-include-plus-equals.conf",
        "include-reservation/ir12-include-newline-arg.conf",
        "include-reservation/ir13-include-object-body.conf",
        // Where an include ends (o3co/xx.hocon#129): each `(` is closed, no `)` is left
        // over, and a newline, `,`, `}` or the end of the document follows.
        "include-end/ie01-required-unclosed.conf",
        "include-end/ie02-required-unclosed-next-line.conf",
        "include-end/ie03-file-unclosed.conf",
        "include-end/ie04-required-file-one-close.conf",
        "include-end/ie05-required-extra-close.conf",
        "include-end/ie06-field-same-line.conf",
        "include-end/ie07-field-same-line-no-space.conf",
        "include-end/ie08-field-same-line-in-braces.conf",
        "include-end/ie09-two-includes-same-line.conf",
        "include-end/ie10-required-field-same-line.conf",
        // S13a.13 sr05: `a = ${a}foo` with no prior `a` — required self-ref to undefined
        // value. Lightbend throws UnresolvedSubstitution. Strict-spec impl behaviour is
        // identical: required substitution to no-prior is an error regardless of
        // optional/required asymmetry — the fix only changes optional from "foofoo"
        // resolution to undefined; required already errors today.
        "self-ref-lookback/sr05-required-no-prior.conf",
        // Path-expression whitespace pw06: `a b. = 1` — trailing dot before separator.
        // Lightbend throws BadPath ("path has a leading, trailing, or two adjacent period").
        // Pins that whitespace adjacency does not relax the trailing-dot rule even after
        // we loosen key parsing in companion fixtures pw01-pw05 (xx.hocon issue #42, v1.5.3).
        "path-expr-whitespace/pw06-trailing-dot-before-separator.conf",
        // pw12: the same inside `${...}`, where the space before the `}` is no element.
        // pw13: `${a .b}` does not find `a.b` (xx.hocon#199).
        "path-expr-whitespace/pw12-substitution-trailing-dot-then-space.conf",
        "path-expr-whitespace/pw13-substitution-required-space-unresolved.conf",
        // S3.5 array-root fixtures: an array-root document is VALID HOCON at the
        // document level (HOCON.md L989-991: "both JSON and HOCON allow arrays as
        // root values"), but the object-rooted Config API rejects it with a TYPE
        // error, not a syntax error — Lightbend parses the document then throws
        // ConfigException.WrongType in Parseable.forceParsedToObject ("object at
        // file root" vs LIST). ar03 pins S14b.1: an INCLUDED file with an array
        // root is invalid per HOCON.md L993-994. Per-impl tests assert an error
        // of the impl's type-mismatch class raised after a successful syntax
        // parse (not "expected key").
        "array-root/ar01-basic.conf",
        "array-root/ar02-array-of-objects.conf",
        "array-root/ar03-include-array-root.conf",
    };

    // Conf files that should produce a parse/resolve error (traditional JSON error record format)
    static final String[] ERROR_CONFS = {
        "cycle.conf",
        "test13-reference-bad-substitutions.conf",
        "subst-tokenize/st-err01-invalid-escape-x.conf",
        "subst-tokenize/st-err02-invalid-escape-q.conf",
        "subst-tokenize/st-err03-invalid-unicode-short.conf",
        "subst-tokenize/st-err04-invalid-unicode-nonhex.conf",
        "subst-tokenize/st-err05-unterminated-subst.conf",
        "subst-tokenize/st-err06-unterminated-string.conf",
        "subst-tokenize/st-err07-newline-in-string.conf",
        "subst-tokenize/st-err08-empty-path.conf",
        "subst-tokenize/st-err09-empty-segment-leading-dot.conf",
        "subst-tokenize/st-err10-empty-segment-trailing-dot.conf",
        "subst-tokenize/st-err11-empty-segment-double-dot.conf",
    };

    // env-var-list error fixtures: these use ${X[]} syntax so require sidecar-based
    // expansion before we can determine if they error. The generator pre-processes the
    // source text to expand ${X[]} patterns; if the expanded form still has an unresolvable
    // substitution (no env vars set for a required subst), Lightbend throws.
    static final String[] ENV_VAR_LIST_ERROR_CONFS = {
        // ev03: required ${X[]} with no env elements → UnresolvedSubstitution error
        "env-var-list/ev03-required-no-elements.conf",
        // ev12a: S13c.5 — list suffix suppresses scalar env-var fallback (required form).
        // S13C_EV12_X=scalar in env (no _0), ${S13C_EV12_X[]} → ResolveError.
        // Pins that the bare scalar S13C_EV12_X must NOT be consulted as fallback
        // when listSuffix=true and no _0 is present.
        "env-var-list/ev12a-list-suffix-suppresses-scalar-fallback-required.conf",
    };

    static final Gson GSON = new GsonBuilder()
        .setPrettyPrinting()
        .disableHtmlEscaping()
        .create();

    public static void main(String[] args) throws Exception {
        Path testdataDir = Path.of("../testdata/hocon");
        Path expectedDir = Path.of("../expected/hocon");
        Files.createDirectories(expectedDir);

        System.out.println("Generating expected JSON from typesafe-config...");
        System.out.println("testdata dir: " + testdataDir.toAbsolutePath());
        System.out.println();
        // A case with a <name>.expectation.md takes its expected file from the reference
        // model (`make generate-model`, generate/reference-model/), never from Lightbend.
        // Refuse a listing here, so the two generators can never write the same file.
        for (String[] list : new String[][] { SUCCESS_CONFS, SIDECAR_ERROR_CONFS, ERROR_CONFS, ENV_VAR_LIST_ERROR_CONFS, PROPERTIES_CONFS }) {
            for (String confName : list) {
                if (!confName.endsWith(".conf")) continue;
                Path sidecar = testdataDir.resolve(confName.substring(0, confName.length() - ".conf".length()) + ".expectation.md");
                if (Files.exists(sidecar)) {
                    throw new RuntimeException(confName + " has " + sidecar.getFileName()
                        + ": its expected file comes from the reference model (make generate-model);"
                        + " remove it from GenerateExpected or remove the sidecar");
                }
            }
        }

        int okCount = 0;
        // Every fixture that could not be generated as listed. Each one is reported, the
        // remaining fixtures are still generated, and the run exits non-zero at the end
        // (after the deferred-resolution scenarios), so a stale expected file can never
        // pass for a fresh one.
        List<String> failures = new ArrayList<>();

        for (String confName : SUCCESS_CONFS) {
            Path confPath = testdataDir.resolve(confName);
            if (!Files.exists(confPath)) {
                fail(failures, confName, "listed but not found");
                continue;
            }

            // Check for .env sidecar — use EnvVarListExpander if present
            Path sidecarPath = testdataDir.resolve(confName.replace(".conf", ".env"));
            boolean hasSidecar = Files.exists(sidecarPath);

            try {
                String json;
                if (hasSidecar) {
                    Map<String, String> env = EnvVarListExpander.loadEnvSidecar(sidecarPath);
                    json = EnvVarListExpander.generateJson(confPath, env);
                } else {
                    ConfigParseOptions parseOpts = ConfigParseOptions.defaults()
                        .setOriginDescription(confName);
                    Config config = ConfigFactory.parseFile(confPath.toFile(), parseOpts)
                        .resolve(resolveOptionsFor(confName));
                    ConfigObject root = config.root();
                    // Filter out environment-dependent keys that differ per machine.
                    // test01.conf has a top-level `system { home = ${?HOME}, ... }` block.
                    // test03.conf transitively includes test01 via `test01 { include "test01" }`,
                    // pulling the same `system` block into `test03.test01.system`. Both need
                    // filtering to keep generated JSON stable across machines.
                    if (confName.equals("test01.conf")) {
                        root = filterPath(root, "system");
                    } else if (confName.equals("test03.conf")) {
                        root = filterPath(root, "test01.system");
                    }
                    json = toSortedJson(root) + "\n";
                }

                String outName = confName.replace(".conf", "-expected.json");
                Path outPath = expectedDir.resolve(outName);
                Files.createDirectories(outPath.getParent());
                Files.writeString(outPath, json);
                System.out.println("  OK" + (hasSidecar ? " (sidecar)" : "") + ": " + confName + " -> " + outName);
                okCount++;
            } catch (Exception e) {
                fail(failures, confName, "unexpected error: " + e);
            }
        }

        // PROPERTIES_CONFS: .properties fixtures parsed directly (no .conf wrapper).
        // Lightbend's direct parseFile(.properties) is spec-compliant for the L1485
        // "object wins" rule, unlike the order-dependent `include "..properties"` path.
        for (String propsName : PROPERTIES_CONFS) {
            Path propsPath = testdataDir.resolve(propsName);
            if (!Files.exists(propsPath)) {
                fail(failures, propsName, "listed but not found");
                continue;
            }
            try {
                Config config = ConfigFactory.parseFile(propsPath.toFile());
                ConfigObject root = config.root();
                String json = toSortedJson(root) + "\n";
                String outName = propsName.replace(".properties", "-expected.json");
                Path outPath = expectedDir.resolve(outName);
                Files.createDirectories(outPath.getParent());
                Files.writeString(outPath, json);
                System.out.println("  OK (.properties): " + propsName + " -> " + outName);
                okCount++;
            } catch (Exception e) {
                fail(failures, propsName, "unexpected error: " + e);
            }
        }

        for (String confName : ERROR_CONFS) {
            Path confPath = testdataDir.resolve(confName);
            if (!Files.exists(confPath)) {
                fail(failures, confName, "listed but not found");
                continue;
            }
            try {
                ConfigFactory.parseFile(confPath.toFile()).resolve();
                fail(failures, confName, "UNEXPECTED SUCCESS: an ERROR_CONFS fixture must throw under Lightbend");
            } catch (Exception e) {
                String category = ErrorCategory.of(e);
                if (category == null) {
                    fail(failures, confName, "Lightbend's " + e.getClass().getName() + " has no error category (ErrorCategory)");
                    continue;
                }
                JsonObject errObj = new JsonObject();
                errObj.addProperty("error", true);
                errObj.addProperty("type", e.getClass().getSimpleName());
                errObj.addProperty("category", category);
                errObj.addProperty("message", e.getMessage());
                String outName = confName.replace(".conf", "-expected-error.json");
                Path outPath = expectedDir.resolve(outName);
                Files.createDirectories(outPath.getParent());
                Files.writeString(outPath, GSON.toJson(errObj) + "\n");
                System.out.println("  OK (error): " + confName + " -> " + outName);
                okCount++;
            }
        }

        // ENV_VAR_LIST_ERROR_CONFS: error fixtures that use ${X[]} syntax. Pre-process via
        // EnvVarListExpander.expandListSubstitutions so the expanded form can be evaluated
        // by Lightbend; expect Lightbend to throw. Emits a plain-text .error sidecar (same
        // format as SIDECAR_ERROR_CONFS) and applies the same UNEXPECTED-SUCCESS safety net.
        // setUseSystemEnvironment(false) ensures the expanded fixture cannot leak through
        // to host env / system properties — same hermeticity guarantee as EnvVarListExpander.
        for (String confName : ENV_VAR_LIST_ERROR_CONFS) {
            Path confPath = testdataDir.resolve(confName);
            if (!Files.exists(confPath)) {
                fail(failures, confName, "listed but not found");
                continue;
            }
            Path sidecarPath = testdataDir.resolve(confName.replace(".conf", ".env"));
            if (!Files.exists(sidecarPath)) {
                // The safety net only catches "did NOT throw"; it cannot detect "threw the
                // wrong error". Without its .env sidecar the fixture would error vacuously,
                // so a missing sidecar is a failure, not a warning.
                fail(failures, confName, "no .env sidecar (" + sidecarPath.getFileName() + ")");
                continue;
            }
            String processed;
            try {
                Map<String, String> env = EnvVarListExpander.loadEnvSidecar(sidecarPath);
                processed = EnvVarListExpander.expandListSubstitutions(Files.readString(confPath), env);
            } catch (Exception e) {
                fail(failures, confName, "could not expand the fixture: " + e);
                continue;
            }
            // Origin appears in Lightbend's exception message and lands in the .error sidecar.
            // We go through parseString (because the source is pre-expanded), so we set the
            // origin manually to the short conf path. This differs from SIDECAR_ERROR_CONFS
            // which uses parseFile and gets `../testdata/hocon/<group>/<name>.conf` as origin.
            // Per fixture-conventions.md §Semantics, conformance tests MUST NOT match on
            // message content, so the format difference is purely cosmetic.
            ConfigParseOptions parseOpts = ConfigParseOptions.defaults()
                .setOriginDescription(confName)
                .setSyntax(ConfigSyntax.CONF);
            ConfigResolveOptions resolveOpts = ConfigResolveOptions.defaults()
                .setUseSystemEnvironment(false);
            Exception caught = null;
            try {
                ConfigFactory.parseString(processed, parseOpts).resolve(resolveOpts);
            } catch (Exception e) {
                caught = e;
            }
            if (caught == null) {
                fail(failures, confName, "UNEXPECTED SUCCESS: expected error fixture did NOT throw — verify the .env sidecar "
                    + "(missing keys?) or move to SUCCESS_CONFS per docs/fixture-conventions.md");
                continue;
            }
            {
                String sidecar;
                try {
                    sidecar = ErrorCategory.sidecar("hocon/" + confName, caught);
                } catch (IllegalStateException bad) {
                    fail(failures, confName, bad.getMessage());
                    continue;
                }
                String outName = confName.replace(".conf", ".error");
                Path outPath = expectedDir.resolve(outName);
                Files.createDirectories(outPath.getParent());
                Files.writeString(outPath, sidecar);
                System.out.println("  OK (.error sidecar): " + confName + " -> " + outName);
                okCount++;
            }
        }

        // SIDECAR_ERROR_CONFS: fixtures expected to fail; write plain-text .error sidecars
        // (format: ErrorCategory.sidecar). Cross-impl test runners assert the sidecar's Category.
        for (String confName : SIDECAR_ERROR_CONFS) {
            Path confPath = testdataDir.resolve(confName);
            if (!Files.exists(confPath)) {
                fail(failures, confName, "listed but not found");
                continue;
            }
            Exception caught = null;
            try {
                ConfigFactory.parseFile(confPath.toFile()).resolve(resolveOptionsFor(confName));
            } catch (Exception e) {
                caught = e;
            }
            if (caught == null) {
                // FAIL the run: an entry in SIDECAR_ERROR_CONFS must throw under Lightbend.
                // If Lightbend silently accepts (e.g. ir03/ir04-style Lightbend quirk), the fixture
                // MUST be moved out of SIDECAR_ERROR_CONFS and documented under §Lightbend
                // quirks in docs/fixture-conventions.md. This safety net catches both regressions
                // (Lightbend used to throw, now doesn't) and typos (fixture content doesn't
                // actually trigger the expected error).
                fail(failures, confName, "UNEXPECTED SUCCESS: expected error fixture did NOT throw — verify the fixture input "
                    + "or move it to a Lightbend-quirk section per docs/fixture-conventions.md");
                continue;
            }
            {
                String sidecar;
                try {
                    sidecar = ErrorCategory.sidecar("hocon/" + confName, caught);
                } catch (IllegalStateException bad) {
                    fail(failures, confName, bad.getMessage());
                    continue;
                }
                String outName = confName.replace(".conf", ".error");
                Path outPath = expectedDir.resolve(outName);
                Files.createDirectories(outPath.getParent());
                Files.writeString(outPath, sidecar);
                System.out.println("  OK (.error sidecar): " + confName + " -> " + outName);
                okCount++;
            }
        }

        System.out.println();
        System.out.printf("Done. OK: %d, Failed: %d%n", okCount, failures.size());

        // --- E12 deferred-resolution scenarios ---
        // Each dr*.yaml is a multi-step scenario run through Lightbend and emits:
        //   <name>-expected.json  (success)
        //   <name>-expected.txt   (isResolved + getter assertions)
        //   <name>-expected.error (error scenarios)
        //   <name>-expected.skip  (lightbendSkip: true)
        // See DeferredResolutionRunner and testdata/hocon/deferred-resolution/README.md.
        Exception scenarioFailure = null;
        try {
            DeferredResolutionRunner.runAll(testdataDir, expectedDir);
        } catch (Exception e) {
            scenarioFailure = e;
        }

        if (!failures.isEmpty()) {
            System.err.println();
            System.err.println(failures.size() + " fixture(s) failed to generate; their expected files were not written:");
            for (String f : failures) {
                System.err.println("  " + f);
            }
        }
        if (scenarioFailure != null) {
            throw scenarioFailure;
        }
        if (!failures.isEmpty()) {
            throw new IllegalStateException(failures.size() + " fixture(s) failed to generate (listed above)");
        }
    }

    /** Records a fixture that could not be generated, and prints it as it happens. */
    static void fail(List<String> failures, String fixture, String reason) {
        String line = fixture + ": " + reason;
        System.err.println("  FAILED: " + line);
        failures.add(line);
    }

    /**
     * Remove a dot-separated nested key path from a ConfigObject.
     *
     * Single-segment path (no dots): removes the named top-level key.
     * Nested path (e.g. "test01.system"): descends into the head segment,
     * recursively filters the tail from that subtree, and rebuilds. If any
     * intermediate segment is missing or non-object, returns input unchanged.
     *
     * Used to strip machine-dependent subtrees from generated expected JSON
     * (e.g. test01.conf's `system { home = ${?HOME}, path = ${?PATH}, ... }`
     * block, which resolves to user-specific values).
     *
     * LIMITATION: path segments are split on '.' literally. HOCON quoted-dot
     * keys (e.g. `"a.b.c" = 1` — single key `a.b.c`) are NOT supported as
     * segments; passing `"a.b.c"` here would split into 3 segments and try
     * to descend `a → b → c`. Current call sites use unquoted single-dot
     * paths only ("system", "test01.system"), so this is fine in practice;
     * if a future caller needs quoted dotted keys, refactor to accept
     * `String... segments` instead.
     */
    static ConfigObject filterPath(ConfigObject obj, String dotPath) {
        int dotIdx = dotPath.indexOf('.');
        if (dotIdx < 0) {
            Map<String, ConfigValue> filtered = new HashMap<>(obj);
            filtered.remove(dotPath);
            return ConfigValueFactory.fromMap(filtered).toConfig().root();
        }
        String head = dotPath.substring(0, dotIdx);
        String tail = dotPath.substring(dotIdx + 1);
        ConfigValue child = obj.get(head);
        if (!(child instanceof ConfigObject)) {
            return obj;
        }
        ConfigObject filteredChild = filterPath((ConfigObject) child, tail);
        Map<String, ConfigValue> rebuilt = new HashMap<>(obj);
        rebuilt.put(head, filteredChild);
        return ConfigValueFactory.fromMap(rebuilt).toConfig().root();
    }

    static String toSortedJson(ConfigObject root) {
        JsonElement el = configValueToJson(root);
        return GSON.toJson(el);
    }

    static JsonElement configValueToJson(ConfigValue value) {
        switch (value.valueType()) {
            case OBJECT: {
                ConfigObject obj = (ConfigObject) value;
                JsonObject json = new JsonObject();
                TreeMap<String, ConfigValue> sorted = new TreeMap<>(obj);
                for (Map.Entry<String, ConfigValue> e : sorted.entrySet()) {
                    json.add(e.getKey(), configValueToJson(e.getValue()));
                }
                return json;
            }
            case LIST: {
                ConfigList list = (ConfigList) value;
                JsonArray arr = new JsonArray();
                for (ConfigValue v : list) {
                    arr.add(configValueToJson(v));
                }
                return arr;
            }
            case NUMBER: {
                Number n = (Number) value.unwrapped();
                if (n instanceof Double || n instanceof Float) {
                    return new JsonPrimitive(n.doubleValue());
                }
                return new JsonPrimitive(n.longValue());
            }
            case BOOLEAN:
                return new JsonPrimitive((Boolean) value.unwrapped());
            case NULL:
                return JsonNull.INSTANCE;
            case STRING:
                return new JsonPrimitive((String) value.unwrapped());
            default:
                throw new RuntimeException("Unknown type: " + value.valueType());
        }
    }
}
