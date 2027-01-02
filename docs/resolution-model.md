# HOCON resolution model (o3co, v2)

**In one line: keep every assignment, and resolve `${}` only when a value is taken out.**

This is the shared resolution algorithm for go.hocon, rs.hocon, ts.hocon and py.hocon. Parity is a gate: if two implementations give different answers on a row of the acceptance corpus (§12), stop and fix this document or the implementation before moving on.

The reference model of this document is [`generate/reference-model/`](../generate/reference-model/README.md), a Python model written against this text.
- It is an expectation generator for E23 / o3co fixtures, **not a fifth implementation**.
- Where this text and the model disagree, one of them is fixed in the same PR.
- Cases whose answer is Lightbend's always take their expected value from Lightbend.

Related documents:
- [E23](extra-spec-conventions.md#e23) is the convention this document implements where it departs from Lightbend. E23 links back here.
- [E12](extra-spec-conventions.md#e12), E16 and E17 (in [extra-spec-conventions.md](extra-spec-conventions.md)) are the other conventions it relies on.

## 0. How to read this document

Every rule carries one tag:

- **[LB *File.java:line*]**: a Lightbend config **1.4.10** mechanism (the oracle since xx.hocon#141), reproduced exactly. Where 1.4.10 changed a 1.4.9 mechanism, the rule says so. Paths are relative to `config/src/main/java/com/typesafe/config/impl/`. Citations are against the 1.4.10 source tree.
- **[E23]**: the o3co convention in [E23](extra-spec-conventions.md#e23), where it deliberately departs from Lightbend. **[E23-am1]** … **[E23-am4]** are the E23 amendments listed in §13. am1–am3 are in E23 on xx.hocon#138; am4 is proposed and assumed here.
- **[E17]**, **[E12]**: other o3co conventions.
- **[o3co]**: a decision made in this document where Lightbend gives no deterministic answer. Each one is listed in §11.

"Must" is normative. Anything this document does not cover keeps the implementation's current behaviour. The lexer and token rules, typed getters, rendering, each implementation's error classes and error messages are out of scope, except the error kind ResolutionLimit, whose mapping and messages §10.3 and §10.4 specify. In scope are *which* inputs error and the **category** of the error reported, which is the first in §3.1 visit order when several fields fail. The categories are those of the deferred-resolution fixtures (CycleError, ResolveError, TypeError, which is Lightbend's WrongType, and NotResolved), the ResolutionLimit of §10.3 and §10.4, and a parse error; each implementation maps its own classes onto them (§12). The parse-error category covers load-time failures, including a missing required include.

## 1. Values

### 1.1 Value kinds

After parsing, a value is one of:

| kind | meaning |
|---|---|
| `Scalar` | string, number, boolean or null. A string also records whether it was quoted. |
| `List(items)` | each item is one value. Items are *not* stacks. |
| `Obj(fields, flag)` | `fields` is an insertion-ordered map from key to **slot**. `flag` is ignoresFallbacks, false unless a rule below sets it. |
| `Subst(path, optional, prefixLength)` | one `${…}` / `${?…}` occurrence. Each occurrence is its own instance with a stable identity. |
| `Concat(pieces)` | a value concatenation that still has at least one `Subst` among its own pieces after consolidation (§1.4). |

A **slot** is the pair (object instance, key) that holds a **stack**. A stack is a non-empty list of values, top first (latest assignment first). A stack never contains a stack: stacks are always flattened. [LB ConfigDelayedMerge.java:37-41]

A slot has a **path**, which is the full key path from the document root. Slots created by parsing (including slots of objects in included files, and slots inside objects that a `Subst` later returns) are **document slots**. Slots created while resolving (§3.5) are **synthesized slots**.

### 1.2 Resolved, ignoresFallbacks

- A value is **resolved** when it contains no `Subst` and no stack with more than one entry. A `Scalar` is always resolved. A `List` or `Obj` is resolved when all of its parts are. A `Subst` or `Concat` is never resolved.
- **ignoresFallbacks** [LB AbstractConfigValue.java:162-168, SimpleConfigObject.java:325-327, ConfigConcatenation.java:71-77, ConfigReference.java:55-58]:
  - a `Scalar`: true;
  - a `List`: true exactly when it is resolved;
  - an `Obj`: its `flag`;
  - a `Subst` or `Concat`: false.
- A **stack ignores fallbacks** exactly when its *last* entry does. [LB ConfigDelayedMerge.java:254-262]

### 1.3 Resolved concatenation (joining pieces)

Pieces are joined left to right. Each step joins the last built value `L` with the next piece `R` [LB ConfigConcatenation.java:94-143]:

0. If one side is an object and the other a list, the object is first converted to a list by the S15 numeric-key conversion (S15.3–S15.5: non-integer keys are ignored, and there is no conversion when no eligible key remains, so an empty object or one without an index key falls through to rule 4, a WrongType error), as in `numeric-obj-array/`. An index key is a canonical non-negative decimal integer within Java's `int` range. **Exception to Lightbend** (extra-spec-conventions E2, E3, E4): `00`, `+1` and `-0` are not index keys, and only ASCII digits count; Lightbend's `Integer.parseInt` takes all of these. The items are the keys' values in index order, gaps closed (S15.6, S15.7). Each join converts on its own, so in `{"0":"x"} [y] {"0":"z"}` the two objects never merge (na18). [LB ConfigConcatenation.java:98-104, DefaultTransformer]
1. `L` and `R` are both objects: the result is `fallback([R], [L])` (§2.1). The right piece is on top.
2. `L` and `R` are both lists: the result is their concatenation.
3. `L` is a list or an object, and `R` is an unquoted string that is **whitespace only** (every character is whitespace, as defined below) [LB ConfigImplUtil.unicodeTrim]: `R` is dropped. Any other text after a list or an object (`[1] s`, `{ b: 1 } x`, a substituted `s`) falls through to rule 4 and is a WrongType error. This applies to the parse-time joins of §1.4 and to the resolve-time joins alike [E5; LB 1.4.10 ConfigConcatenation.java:84-89, 114-116, lightbend/config#862]. 1.4.9 dropped any unquoted text here (zig 051 resolved); 1.4.10 rejects it (zig 051 and 067 are errors).
4. Otherwise both are rendered to strings and joined. If either is an object or a list, the result is a WrongType error, which aborts the resolve.

**Whitespace** is exactly these 29 code points, the set of Lightbend 1.4.10's `ConfigImplUtil.isWhitespace` [LB ConfigImplUtil.java:104-121: ' ', '\n', U+00A0, U+2007, U+202F and U+FEFF, then `Character.isWhitespace`], enumerated over U+0000–U+10FFFF on JDK 17, 21 and 26 (#168):

| class | code points |
|---|---|
| ASCII controls | U+0009 (tab), U+000A (LF), U+000B (VT), U+000C (FF), U+000D (CR) |
| C0 separators | U+001C, U+001D, U+001E, U+001F |
| space separators (Zs) | U+0020, U+00A0, U+1680, U+2000–U+200A, U+202F, U+205F, U+3000 |
| line and paragraph separators (Zl, Zp) | U+2028, U+2029 |
| byte order mark | U+FEFF |

Lightbend uses this one set (ConfigImplUtil.isWhitespace and unicodeTrim, ConfigImplUtil.java:104-169) wherever it decides whitespace: between tokens, inside `${…}` too (Tokenizer.java:175-181, 216), where an unquoted string ends (Tokenizer.java:317), the whitespace-only check of an unquoted token (ConfigDocumentParser.java:293-305), rule 3, the trim of an API path (PathParser.java:273), and the trim of a duration, period or size string (SimpleConfig.java:657, 741, 887). Inside a substitution only the whitespace before the first token and before `}` is dropped; whitespace between two tokens, next to a dot too, is part of the path (`${a. b}` is `a." b"`). It is also the whitespace of spec-checklist S6.1–S6.4. A newline is U+000A alone (S6.5): CR, U+2028, U+2029 and the C0 separators are whitespace, not newlines. Every other code point is text, in particular U+0085 (NEL, [E1](extra-spec-conventions.md#e1)), U+180E, U+200B–U+200D, U+2060 and the other C0 and C1 controls: `[1] <U+0085> [2]` is a WrongType error under rule 4, and an unquoted string that ends in U+0085 keeps it (`whitespace-predicate/` wp01–wp16).

No standard predicate gives this set. Python's `str.isspace()` adds U+0085 and leaves out U+FEFF; Go's `unicode.IsSpace` and Rust's `char::is_whitespace` (and so `trim`) add U+0085 and leave out U+001C–U+001F and U+FEFF; JavaScript's `String.prototype.trim` leaves out U+001C–U+001F; Java's own `Character.isWhitespace` leaves out U+00A0, U+2007, U+202F and U+FEFF, which Lightbend adds back. The set depends on the JDK's Unicode data only through `Character.isWhitespace`; U+180E was a space separator before Unicode 6.3, so Lightbend on JDK 8 also counts it, and the fixtures are generated on JDK 21.

An optional piece that resolves to MISSING is omitted. If every piece is omitted, the concatenation is MISSING. [LB ConfigConcatenation.java:184-234]

### 1.4 Consolidation at parse time

The parser applies §1.3 at parse time to every run of adjacent pieces that are neither a `Subst` nor a `Concat`. Whitespace between two pieces is kept only when neither neighbour is an object or a list. If one piece remains, it is the value (no `Concat`). Otherwise the value is `Concat(consolidated pieces)`. [LB ConfigConcatenation.java:145-182]

- So `a = {x=1} {y=${a.x}}` is a single `Obj` (S13a.11).
- `${x} {a=1} {b=2}` has the two pieces `${x}` and `{a=1, b=2}`.

## 2. Building stacks at parse time

### 2.1 `fallback(top, existing)`

Repeated assignment, dotted paths, includes, the merges in §3.2 W5 and the API merge in §8.3 all use one function. `top` is a stack, which is usually a single value. `existing` is a stack, or nothing. Apply the first rule that matches [LB AbstractConfigValue.java:192-284, SimpleConfigObject.java:339-385, ConfigDelayedMerge.java:270-283]:

| rule | condition | result |
|---|---|---|
| F1 | `existing` is nothing | `top` |
| F2 | `top` ignores fallbacks (§1.2: a resolved scalar or list, a flagged object, or a stack whose last entry ignores fallbacks) | `top`. Everything in `existing` is dropped and never evaluated (`a = {x=${nope}}` / `a = 5` gives `{a: 5}`; rv072–rv074). |
| F3 | `top` has more than one entry | `top ++ existing` |
| F4 | (`top = [t]`) `existing` has more than one entry, or its single entry is a `Subst` or `Concat` | `[t] ++ existing` |
| F5 | `existing = [e]`, and `t` and `e` are both `Obj` | `[merge(t, e)]`, as below |
| F6 | `existing = [e]`, `e` is a `Scalar` or `List`, and `t` is an `Obj` | `t` resolved: `[t′]`, where `t′` is `t` with the flag set (`e` is dropped: `c = [${nope}]` / `c = {a = 1}` gives `{c: {a: 1}}`). `t` unresolved: `[t] ++ existing` (rv096). |
| F7 | otherwise (`t` is a `Subst`, a `Concat`, or an unresolved `List`) | `[t] ++ existing` |

`merge(t, e)` is a new `Obj` [LB SimpleConfigObject.java:339-385]:

- A key present in both gets a new slot whose stack is `fallback(t.k, e.k)`.
- A key present in only one keeps **the same slot** (same identity). So does a key whose top stack ignores fallbacks: F2 returns that stack unchanged, and the merged key is the top's slot. This holds for the parse-time merge and for the lazy resolve-time merge of §10.2 alike, so a slot's look-back is a document-slot view (§4.1) however its object was merged (rv131).
- Key order is `e`'s keys first, in `e`'s order, then the keys only `t` has, in `t`'s order [E23 document order].
- The flag is **`e`'s flag**. [LB SimpleConfigObject.java:376]
- At parse time the new slots are document slots. While resolving, they are synthesized (§3.5).

### 2.2 Where the parser calls it

- `k = v`, where `k` already exists in the current object: `stack(k) := fallback([v], stack(k))`. [LB ConfigParser.java:332-349]
- `a.b.c = v` is `a = Obj{b: Obj{c: v}}`, applied with `fallback`. [LB ConfigParser.java:356-362]
- `k += v` is `k = Concat(Subst(fullPath(k), optional), List([v]))`. `fullPath` includes the enclosing object keys and is relative to the file being parsed. [LB ConfigParser.java:287-300]
- `include` (§7.1): for each key `k` of the included root, in the included root's order, `stack(k) := fallback(included.k, stack(k))`. Keys new to the including object are appended at the include's position. [LB ConfigParser.java:221-229]
- The parser holds a field's whole history this way. A value dropped by F2 is gone. There is no other "prior" slot.

### 2.3 Parse errors (unchanged; listed so that no implementation resolves them)

- `+=` anywhere inside a list value, including inside an object that is a list element, is a parse error (row 127/015). [LB ConfigParser.java:262-276]
- The value of a `+=` counts as inside a list for these two rules, so `a += { b += 1 }` is a parse error, and so is an `include` with substitutions inside a `+=` value. [LB ConfigParser.java:275: `arrayCount` is incremented while the value is parsed]
- An `include` inside a list value whose included object is unresolved is a parse error. [LB ConfigParser.java:211-214]

## 3. Resolving

### 3.1 Entry points

- `resolve()` resolves the root object with `resolveObj(root, rootView, none)` (§3.6). The root view maps nothing.
- Fields are visited in insertion order (first appearance), depth first. Within a value, the order is left to right: list items in order, concatenation pieces in order. [E23 document order; Lightbend uses HashMap order, ConfigParser.java:233 / SimpleConfigObject.java:399]
- Fields whose value is MISSING are omitted from the result.
- The first error aborts the resolve. **When several fields fail, the error reported is the first in this visit order**, so the same document reports the same error in every implementation. [E23 document order; Lightbend reports the first in its HashMap order]

### 3.2 `valueOf(slot, view, restrict)`: walking a stack

Let `st` be the slot's stack *in the view* (§4.1). Take the memoized result if there is one (§5.3). Otherwise set `merged := nothing`. For each entry `e` of `st`, top first, with `i` its index [LB ConfigDelayedMerge.java:63-180]:

- **W1. Cut.** If `merged` ignores fallbacks (§1.2), stop. [LB :88] An object winner cuts only if it is flagged (F6). A substituted object never is (§5.5). So, apart from the W2 skip, every entry below an unflagged object winner is evaluated (E16).
- **W2. Shadow skip.** If all of these hold, skip `e` without evaluating it [LB :140-148, :183-197]:
  - `merged` is a single `Obj`, or a **kept stack** (§8.2, allowUnresolved) whose top entry is an `Obj`. Lightbend's test is `merged instanceof AbstractConfigObject`, which a ConfigDelayedMergeObject passes [LB :140-148]. On a kept stack a key of `e` counts as shadowed when, walking the entries from the top, an object entry has the key with a stack that ignores fallbacks before the walk reaches a non-object entry. That is the walk of §3.4 `child()` / J7 and of Lightbend's peek [ConfigDelayedMergeObject.java:246-325], except that where `child()` fails with NotResolved or gives up, W2 only answers "not shadowed" and evaluates `e` (Lightbend's `allKeysShadowed` catches the NotResolved) [o3co note, corrected].
    - The earlier note said that a partial stack "only arises under a restriction, and its peek gives up on any unresolved layer". Both halves were false under allowUnresolved:
      - a kept stack is a partial stack outside any restriction;
      - the peek walks the object entries above the kept value, and finds a shadowing key there. `b = ${z}` / `a.x = ${a}` / `b = {x=1}` / `a = ${b}` (dr56, sibling E2_04924) loads with `a` kept only with the skip; without it `${a}` is evaluated and the resolve is a cycle error.
    - A partial stack built under a restriction, with no kept value in it, is still not skipped. Skipping there too was measured: on the sibling gate and the 40k fuzz it moves the same single document as this rule (E2_04924) and nothing else, so the narrower rule is kept.
  - `e` is a **non-empty** `Obj`;
  - every key of `e` is shadowed in `merged`: on a single `Obj`, the key is present and its stack ignores fallbacks; on a kept stack, as above.
- **W3. Look-back entry.** If `e` is a `Subst` or a `Concat` [LB :101-126]:
  - If `st` has more than one entry, resolve `e` in `view.with(slot ↦ substitute(st, i+1))` (§4.2). A document slot is mapped by identity; a synthesized slot (a merged leaf) by its path and entries (§3.5).
  - If `st` has a single entry, resolve `e` in `view`. **No view is created.** [E23 rule 0: "a field with a single assignment never creates a view"; LB has no ConfigDelayedMerge for a single value]
- **W4. Forward entry.** Otherwise (an `Obj`, a `List` or a `Scalar`), resolve `e` in `view`. [LB :127-149]
- **W5. Fold.** If the result is MISSING, it contributes nothing, and the next entry shows through. Otherwise set `merged := r` if `merged` is nothing, else `merged := fallback(merged, r)` (§2.1). [LB :158-170] An entry of the result that is **inert** and the same value as one already folded in this walk (the same written occurrence under the same memo key, §10.2 item 9) is skipped, unless a value kept unresolved (§8.2) was already met in this walk. Any other entry is folded again: the copy of a value that holds a look-back is what that look-back sees below the first copy (rv159, rv160).

The result is MISSING if nothing contributed, the single value if `merged` has one entry, and otherwise a **partial stack** (under a restriction, §3.4, or, under allowUnresolved, a kept stack, §8.2).

### 3.3 `lookup(subst, view, restrict)`: finding the target of `${p1.….pn}`

`find(path, view)`:

1. Let `slot` be the root's slot for `p1`. If there is none, the path is **not found**.
2. For each `j = 1..n`:
   - If the slot is mapped to EMPTY in the view, apply §4.4.
   - If `j = n`, the path is **found**, and this slot is the leaf.
   - Otherwise compute `v := valueOf(slot, view, restrict = [p(j+1) … pn])`, with the presence rule of §5.3. If `v` is MISSING or not an object (and not a partial stack whose top layers are objects, §3.4), the path is **not found**. Otherwise `slot := child(v, p(j+1))` (§3.4). If there is no such child, the path is **not found**.

Then the leaf slot is resolved with `valueOf(leaf, view, callerRestrict)`. `callerRestrict` is the restriction under which this `Subst` itself is being resolved: none at the top level, or the remaining path when the `Subst` is a stack entry walked under a restriction (049). **The leaf is not resolved fully when the caller is restricted.** [LB ResolveSource.java:44-59 restores the caller's restriction; ConfigReference.java:82-89]

- **Found means present in the raw value** (§5.3) [o3co, §11 J2]. A found leaf that resolves to MISSING gives MISSING for `${?…}`, and an unresolved error for `${…}`. It never falls back to §7.2 (rq29, #123). [LB ResolveSource.java:71-88, 102]
- A list is not an object: a path through a list is not found (rm02).
- Only the ancestors on the path are resolved, and only restricted. Siblings are never touched (S13a.14, rows 038/047/049).

### 3.4 Restricted resolution

`resolve(value, view, restrict)` with `restrict = [k, rest…]`:

- **`Obj`.** The result is the object with only key `k` changed [LB SimpleConfigObject.java:438-475]:
  - If `rest` is non-empty, `k`'s slot is replaced by a synthesized slot holding `valueOf(slot_k, view, rest)`. The key is removed when that is MISSING.
  - If `rest` is empty, the leaf slot is left raw, with the same slot identity. If the view maps that slot to a stack (not EMPTY), the leaf carries the mapped stack but stays **the same slot** (an alias: view mappings and cycle markers still see that slot). A merge with other layers then sees the look-back, and a further look-back in that leaf advances the slot's own mapping (zig `plus-equals-field-separator/013`, rv125/rv126). [LB: the replaced node lives in the partially resolved tree, ResolveSource.java:206-287]
    - **If the view maps a slot below that leaf, the leaf carries those mappings too**: each mapped slot under it is that slot's alias with the mapped stack, as Lightbend's look-back replaces the node in the partly resolved tree [LB ResolveSource.replaceWithinCurrentParent; the leaf itself stays unresolved, SimpleConfigObject.java:452-459]. An EMPTY mapping is left as it is (§4.3). So a look-back's raw leaf resolves later as the look-back view saw it, whichever field is resolved first: `z = ${a.k.k.k}` / `a = {k = {k = {k = 1}}}` / `a.k.k = ${?a}` gives `z = {k: {k: 1}}` with the reader first (rv166) as with it last (rv167), as Lightbend does; without the mappings the leaf `a.k` expanded `a` once more with the reader first, `{k: {k: {k: {k: 1}}}}` (#158).
    - An alias of a **document slot** is that document slot (mapped by identity).
    - An alias of a **merged leaf** (§3.5) is that merged leaf: it stays synthesized, and its identity is the aliased leaf's path and entries, not the mapped stack it carries. It is never a document slot. (Keying it by the carried stack instead gives the same values on every fixture; the rule is there for the termination argument of §10.1, and an implementation must not drift from it.) A merged leaf is rebuilt by every lookup, so a document-slot alias of it would be a new slot each time, and each look-back in it a new cycle marker: `app = ${?overrides}` / `app { opts { flags = [], flags += a } }` / `app { opts { flags += b, flags += c } }` then recursed without bound instead of giving Lightbend's `[a, b, c]` (rv132–rv138, §10.1).
  - Other keys are raw, keeping the same slots, except a key that the view maps to EMPTY: it is absent (§4.3).
- **`List`.** The list is returned unchanged and unresolved. [LB SimpleConfigList.java:151-154]
- **`Subst`.** Resolved as in §3.3, with `callerRestrict = restrict`.
- **`Concat`.** Every piece is resolved **unrestricted**, and the joined result is returned. [LB ConfigConcatenation.java:203-211]
- **Merging partial values (W5)** uses `fallback` exactly as at parse time, with each slot's stack **as the view maps it** (§3.5). A partial (unresolved) object over a scalar or list therefore gives a two-entry **partial stack** (F6/F7). The walk continues per W1, using the last entry's ignoresFallbacks.
- **`child(v, key)`** when `v` is a partial stack: walk its entries from the top while they are objects. Collect `key`'s stack from each of those objects that has `key`, folding them with `fallback`, top first, and stop as soon as the fold ignores fallbacks (§1.2): nothing below it can contribute (W1). [o3co, §11 J1]
  - If the walk stops at a **kept unresolved value** (§8.2) below an object entry, before the fold ignores fallbacks, the lookup fails with NotResolved (§8.2). The kept value may still hold or hide `key`. This holds whether or not `key` was collected above it. [LB 1.4.10 ConfigDelayedMergeObject.java:246-325; §11 J7]
  - The fold is judged on the key's stacks **as the restricted resolution of the lookup's path leaves them**, never on a memoized result (§5.3). For the last segment of the path that is the **raw** stack: a substitution stays a substitution, also when the object entry comes from a substitution (`a = ${t}` / `t = {x = ${r}}`). For an earlier segment it is the stack resolved toward the rest of the path (this section): `${?c.x.m}` through `a = {x = ${r}}` / `r = 5` finds `x = 5`, which ignores fallbacks and is not an object, so `c.x.m` is not found.
  - Otherwise the walk stops at the first entry that is not an object (a resolved scalar or list, or an unresolved list). If nothing was collected, the key is not found.
  - **If the key's stack collected so far does not ignore fallbacks and holds an entry that is not an object** (a substitution, a concatenation or a list), the key is **not found** either: Lightbend's peek gives up there [LB 1.4.10 ConfigDelayedMergeObject.java:263-275, 296-316; §11 J1]. `b = 5` / `b = {k: ${c}}` / `a = ${b.k}` is an unresolved-substitution error (rv117, rv118, as Lightbend). Under allowUnresolved that includes `a = ${U}` / `a = [${V}]` / `a = {x = ${?unset}}`, where `${?c.x}` then reads the environment (§7.2), as in Lightbend.
    - **The not-found is kept for that path in that view.** A later `find` of the same path in the same view is not found without descending, as Lightbend's MemoKey(root, path) keeps it [LB ResolveContext.java:149-227]. This memo is keyed by (path, view), holds no value, and is journalled and discarded with the memos of §5 (§5.4). J7's second descent (§5.3) keeps its own entries: no not-found recorded outside it answers there. rv169 pins the memo: without it `e = ${c.x}` there finds `x`.
  - Otherwise the child is a synthesized slot whose stack is the fold. A key whose collected stack holds only objects is found, also where Lightbend's peek would give up below it (rv119: `b = 5` / `b = {k: {j: ${c}}}` / `${b.k.j}`; §11 J1).

### 3.5 Synthesized slots (merged leaves)

A slot created while resolving is **synthesized**. These are a restricted object's replaced child, a `child()` of a partial stack, and a key merged by F5 during resolution. Its path is the full path of the key it represents.

- **It can look back.** A merged leaf stack such as `[x += 2 …, x += 1 …, x from ${d}]` walks like any stack (W3). Its identity is its **path together with the entry instances it is built from**. A slot derived from a merged leaf keeps that identity: an alias of §3.4, or the §5.5 rule-1 rewrite of a child object. A child that §5.5 replaces by a new `Subst` is a new synthesized slot with its own identity. The look-back maps that identity: `view.with((path, entries) ↦ substitute)`. A later lookup that rebuilds the same merged leaf (through `find`) has the same identity and gets that substitute. A different merged leaf at the same path, for example one that also contains another layer's entry, is not affected. [LB ResolveSource.java:206-287: the remainder replaces the node at that position of the partially resolved tree]
  - Example: `d { x = [] }` / `c = ${d}` / `c { x += 1, x += 2 }`. The inner `${?c.x}` of `x += 1` looks back through the merged leaf to the `[]` that `${d}` contributed, so `c.x = [1, 2]` (`[0, 1, 2]` with `d.x = [0]`), as Lightbend gives.
- **A path mapping never makes a cycle marker fresh** (§6.1). The markers key on the `Subst` instance and the view's **document-slot** mappings only.
  - So `a = {x = {m = 1}}` / `a = ${r}` / `a = {x = ${a.x} {n = 2}}` (rv079/rv080) still meets the same `${a.x}` again inside the merged leaf's look-back. That is a re-entry caught by the outer `${a.x}`, which is Lightbend's cycle error (its markers ignore the source).
- For this to hold, a rebuilt leaf must consist of the same entry instances. The rewrite of §5.5 is therefore made once per (value, substitution), and memoized restricted results are reused (§5.3).
- **A memo added for speed must not change what a merged leaf is built from.** §10.2 item 10 therefore records a restricted result only when it has a single entry: recording a multi-entry result changed which look-back view applied to a later lookup, and an error became a value (rv161). That a merged leaf is identified by the entries it is built from, rather than by a structural key such as its path and its entries' written occurrences and positions, is the open question of [#154](https://github.com/o3co/xx.hocon/issues/154) (post-window).

### 3.6 Resolving values (unrestricted)

| value | rule |
|---|---|
| `Scalar` | itself |
| `List` | each item in `view`. A MISSING item is dropped. [LB SimpleConfigList.java:95-125, 146-165] |
| `Obj` | `resolveObj`: each key in order. A key whose slot is EMPTY in the view is **omitted** (§4.3). Otherwise the value is `valueOf(slot, view, none)`, and MISSING values are omitted. The result keeps the object's flag. [LB SimpleConfigObject.java:397-435, 479-495] |
| `Subst` | §5.1 and §6 |
| `Concat` | §5.2, then §1.3 |

## 4. Views (look-back)

### 4.1 Definition

- A **view** is an immutable map to **substitutes**. A substitute is a stack, or EMPTY. The view maps document slots by identity, and synthesized slots (§3.5) by path and entries.
- Two views are equal when they map the same document slots and merged-leaf identities (path and entries) to the same substitute instances.
- The root view is empty.
- Whenever a slot is reached (by `valueOf`, `resolveObj` or `find`) and the view maps it, its stack *is* the substitute.
- This also holds when the slot is reached through an ancestor: the ancestor's value then contains the substitute (zig-hocon `self-referential-examples/054`). [LB ResolveSource.java:206-287 (replace, replaceCurrentParent, replaceWithinCurrentParent); E23 rule 0]

### 4.2 Substitute

`substitute(st, i)` describes the entries below index `i - 1` [LB ConfigDelayedMerge.java:205-223 makeReplacement]:

- No entries: **EMPTY**, which records the entry `st[i-1]` it stands under (§4.4).
- One entry: that entry, **the same instance**.
- Several: the fold `m := [st[i]]; m := fallback(m, [st[j]])` for `j = i+1 …`.

The same `(st, i)` always gives the same substitute instance.

### 4.3 EMPTY inside values

A slot mapped to EMPTY is **absent** from every value that an **unrestricted** `resolveObj` builds in that view, and so from the result: the key is omitted (rv070: `o { a = ${o} }` / `o { a = {x : 1} }` gives `{o: {a: {x: 1}}}`). [LB SimpleConfigObject.java:293-307: replaceChild with null removes the key]

A **restricted** resolution (§3.4) toward key `k` leaves `k`'s slot in place when the view maps it to EMPTY, so that `find` reaches it and applies §4.4. It never removes that key, because "absent" there would turn a §4.4 re-entry into a plain "not found". **Every other key that the view maps to EMPTY is absent from the restricted result**, as from an unrestricted one [LB ResolveSource.replaceWithinCurrentParent(old, null) removes it from the partly resolved tree]. `c = ${b.x}` / `b.x.z = ${?b.x}` / `b.x.z = {}` / `b = ${b.x.z}` gives `{b: {x: {z: {}}}, c: {z: {}}}` (rv168, Lightbend agrees); with `z` kept in the restricted result, a later lookup reached it, a re-entry, and the resolve was a cycle error.
- **Stated loss** (fuzz fzA/023421, in both modes): Lightbend is name-dependent there (two answers across the renamings), and the old outcome was one of them; the new one, with `b = {}` and `c = {}`, is neither. The restricted result with the EMPTY key dropped is resolved, so §5.1 stores it under the `Subst` instance alone, and it answers `b = ${?d}` in the root view. A §5.1 memo that does not serve a restricted look-back result to another view (#152's narrow candidate) removes this loss, but it also undoes this rule's three sibling-gate agreements (A_02275, A_03890, A_04185) and breaks three stable ones, so #152 stays post-window.

### 4.4 A lookup that reaches EMPTY

When `find` reaches a slot mapped to EMPTY:

- **Own-path exception** [E23-am3; LB treats every such lookup as absent]: if the looking-up `Subst` has the slot's own path and is written inside the bottom entry that the EMPTY stands under, the path is **not found**. §7.2 then continues: original path, then environment. Then `${?…}` gives MISSING, and `${…}` an unresolved error.
  - 003: `foo : ${foo}` / `foo : {a : 1}` is an error.
  - `X = ${X}` / `X = {x: 1}` with `X=seed` gives `{x: 1}`.
  - `a = ${a}"-suffix"` / `a = ${?nope}` with `a=seed` gives `"seed-suffix"`.
  - An include's relativized own-path reference falls back to the original path (rv077).
- **Otherwise** (an alias, or a `Subst` written in another field), the slot is treated as **absent** for the lookup order of §7.2. That is, the original path (step 2) and then the environment (step 3) are tried. [LB ResolveSource.java:90-136: the key is removed from root′]
  - If one of them finds a value, that value is the result.
  - If neither does, it is a **re-entry** (§6.2), not an undefined path. [E23 rule 0: "nothing to look back at … is a cycle"; E23-am4]
  - The substitution doing this lookup is the closing frame of the cycle (§6.3). If it is optional and not a self-reference answered by rule 0, it gives MISSING, as in Lightbend. If it is required, E23 rule 1 passes the re-entry out to the first optional further out on the cycle, which Lightbend never does; with none, it is an error, as in Lightbend.
  - **Under allowUnresolved, §8.2 applies to this lookup** as to any other that finds nothing: a required `Subst` stays itself, and an optional one gives MISSING, as above. Nothing re-enters, so there is no cycle for rule 1 to break, and the result is Lightbend's. `foo : "x "${foo.a}` / `foo : {a:1}` is an error in strict mode (rv095) and loads with `foo` kept under allowUnresolved (dr57), as in Lightbend. [§11 J5]

A single-entry field never maps to EMPTY (§3.2 W3). Reaching it again is handled by §6.2: `a = ${a}` is a cycle error even with `a` set in the environment, and `a = ${?a}` is MISSING. [E23-am3; LB ConfigReference.java:71-105]

## 5. Memo

### 5.1 Substitutions [E23 rule 2 with E23-am1; LB ResolveContext.java:149-227]

- Keep `memoS[instance] = result` for **unrestricted** resolutions of each `Subst` instance. The key is the instance only, regardless of view.
- Look up `memoS` before anything else in §6.1. A hit skips cycle detection. [LB :151-166]
- **First completed result wins.** When a resolution finishes and `memoS[instance]` was already set (by a resolution of the same instance inside a view, which finished first), the stored result is returned and kept.
- A restricted resolution of a `Subst` is stored only if its result is resolved, or if it is MISSING from a cycle break by marker re-entry (the next bullet applies to restricted and unrestricted resolutions alike). [LB :192-213]
- **MISSING is stored only when it is the result of a cycle break by marker re-entry (§6.3).** That is E23 rule 1's drop in case (a) (§6.2). MISSING is never stored for:
  - an undefined path;
  - a path whose target resolved to MISSING;
  - a re-entry caused by reaching EMPTY (§4.4).

  This keeps 063 (`{d: []}`) while 061/062 keep `a = {z: 3}`. [E23-am1; LB stores no null at all]

### 5.2 Concatenations [E23-am2]

- Keep `memoC[(instance, M)] = result` for every `Concat` with a substitution among its pieces. Here `M` is the set of the view's mappings for slots **strictly below** the concatenation's own field path.
- The concatenation's own field's mapping, and any mapping elsewhere, do not count. The same "first completed result wins" rule applies.
- MISSING is not stored.
- Lightbend memoizes every value instance by identity, regardless of view. This makes rq37 give `b = "foo"`. [LB ResolveContext.java:149-227 MemoKey(value, restrict)]

### 5.3 Stacks

- Keep `memoV[(slot, stack in the view, M, restrict)] = result` for finished `valueOf`. Here `M` is the set of the view's mappings for slots **at or below** the slot's path. MISSING is not stored.
- Mappings of unrelated slots do not count. This is the shape of Lightbend's memo: siblings keep their identity in the look-back tree, and only the replaced node and its ancestors are new instances. [LB ResolveSource.java:206-265, ResolveContext.java:149-227]
- **A full result satisfies a restricted request** [LB :151-164], **except for presence**: when a restricted request `[k1, …, kn]` would be answered from a full result that lacks **any** key of that path (`k1`, or `k2` below it, and so on), the restricted resolution is performed anyway, and decides whether the path is present. Presence is judged on the whole raw path, not only on its first key: otherwise the answer would depend on whether the parent happened to be memoized first, which is to say on line order (J2).
  - This applies wherever a restricted request is made: in `find`'s descent (§3.3), in a restricted object's child (§3.4), and in the leaf of a `Subst` resolved under a restriction.
  - When the full result is a `memoS` entry, the restricted resolution runs in **the view in which that entry was computed**, not the caller's view. A key that exists only in another view is not present (rv124: `a = {}` / `a = ${b} { y = 1 }` / `b = ${a}` / `z = ${?b.y}` gives no `z`, as in Lightbend).
  - Example (rq29): `x.y = ${?unset}` already resolved to `{}`, so `${x.y}` is still found (raw), resolves to MISSING, and is an error.
  - Example (rv127/rv128): `a.x.y = ${?unset}` / `b = ${?a.x.y}` omits `b` in both line orders. `a` resolves to `{x: {}}`, but `a.x.y` is raw-present.
  - Lightbend gives these only in some key orders (rv115, rv122). [o3co, §11 J2]
- **A path through a kept stack is looked up again, with no full result answering.** When `find` (§3.3) meets a kept stack (§8.2) at any segment of its path, it starts again from the root. During that second descent, including every lookup made while resolving its segments, a restricted request is answered only by a result that was itself computed during such a descent: a separate memo of restricted results (`memoV` and `memoS` keys, the latter with the view), kept for the whole resolve and journalled like the others (§5.4). Nothing else answers it: no full result that is an object or a kept stack (a `memoV` entry, or a `memoS` entry, which reruns in the view in which it was computed, as above), whether or not it shows the key, and no restricted `memoV` entry computed outside such a descent. A full result that is a scalar, or a value kept unresolved that is not a stack, still answers, as it would anywhere: a restricted resolution gives the same answer (a scalar ignores fallbacks either way; a value kept unresolved stays unresolved), and resolving it again could only meet substitutions that are still active, which would turn the lookup into a cycle error that the first descent never met. (Measured in round 3 with a model variant outside the repository: letting no memoized result answer during the second descent changes no error category and no value in the fixtures, the 33 single-source deferred-resolution scenarios, the sibling gate or the 40k fuzz under `allowUnresolved`. Only the message differs on one fuzz document, fzA/013450, which reports its NotResolved for another key.) A list does not answer: a resolved list ignores fallbacks, but the raw list a restriction leaves (§3.4) does not when it holds a substitution, so it would end `child`'s walk of the kept stack (§3.4) where the raw stack does not (`a = {x = ${s}}` / `s = [${r}]`, dr47). `child` (§3.4) then judges the stacks as the restriction leaves them. [o3co, §11 J7]
  - Otherwise presence would be judged on values that the full resolution happened to resolve first, which is to say on line order. `a = ${U}` / `a = {x = ${r}}` / `r = 5` / `c = ${a}` / `b = ${?c.x}` (dr41, dr42) would find `x = 5` (which ignores fallbacks) with `c` resolved first, and fail with NotResolved with `b` first. So would `a = ${t}` / `t = {x = ${r}}` with `t` resolved first (dr43): the memoized `${t}` holds `x = 5`. And so would a copy nested in an object, `d = {c = ${a}}` / `${?d.c.x}` (dr44): walking `d.c` again alone would still see the `{x: 5}` that the first descent took from the memo, which is why the second descent starts from the root.
  - Its own memo bounds the number of lookups of the second descent (each restricted request is computed once per descent), as §10.2 requires: without it, a document that shares a value (`t_i = ${t_(i-1)}` written twice, then `a = ${U}` / `a = ${t_n}` / `${?a.x}`) took `2^n` lookups. Its results do not depend on what was resolved first, because none of them was answered by a result from outside such a descent. What each of those lookups costs is bounded by §10.2 items 9 and 10.
  - Only a path through a kept stack is looked up again this way, and only allowUnresolved makes one, so a resolve without allowUnresolved is unaffected.
  - Per-impl test (environment-dependent, so not a fixture): with `a.x.y` set in the environment, `a.x.y = ${?unset}` / `b = ${?a.x.y}` must still omit `b` in both line orders. The path is found, so §7.2 never reaches the environment. Lightbend reads the environment here only because `a` is resolved before `b` by key hash; with the reader named `p` it omits it too.
- Never cache *values* by path. The §3.4 not-found memo (J1) is keyed by (path, view), holds no value, and is journalled (§5.4).

### 5.4 Abandoned work

When a re-entry reaches a `Subst` frame (§6.3), whether the frame catches it or passes it on [LB ConfigReference.java:71-105]:
- **During the frame's `find`** (§3.3, including §7.2 steps 1–2): every `memoS`, `memoC` and `memoV` entry written since the frame started is discarded. Lightbend's `newContext` is still the context from :71.
- **After `find` returned** (while resolving the found leaf, or a §4.4 re-entry raised after the environment lookup): the entries written by `find` are kept. Only those written after it are discarded. Lightbend reassigns `newContext` at :75, after `lookupSubst`, and keeps it.

### 5.5 A substituted object does not carry ignored fallbacks [LB 1.4.10 ConfigReference.java:113-122, SimpleConfigObject.java:75-91, 244-284]

When a `Subst` resolves to a single object (not a partial stack, §3.4), its result is changed as follows before it is returned and memoized. A substituted object that a substitution returns again is returned as it is, because the change does nothing to its own result (§10.2):

1. If the object is unresolved (a partial result under a restriction), each child is examined. A child that does not carry ignored fallbacks is kept. A child whose stack is a single object goes through this same rule with the path extended by its key; if it is resolved it is kept unchanged. Any other child that carries ignored fallbacks is replaced by a new `Subst` to the same path (`S.path ++ key`), with the optionality and `prefixLength` of `S`. Its marker identity is (its origin, its path), not the new instance (§6.1, J8). It resolves later like any other reference.
2. Then every object in the result has its ignoresFallbacks flag cleared, recursively through object children.

A value **carries ignored fallbacks** when:
- it is an object that is flagged, or has a child stack that carries them;
- or it is a multi-entry stack that ignores fallbacks (§1.2) or has an entry that carries them.

Scalars, lists, substitutions and concatenations never do.

The flag is a merge instruction for the key whose history held the non-object. It is not part of the value that a substitution copies. So the receiver's own lower layers survive under a substituted object:
- `b = {k = {d = 2}}` / `b = ${r}` / `r = {k = "", k = {c = 1}}` gives `b.k = {c: 1, d: 2}` (rv074; 1.4.9 gave `{c: 1}`);
- zig `duplicate-keys-and-object-merging/010`–`013`, `016`, `029`;
- zig `array-and-object-concatenation/023`.

The lower layers are therefore also evaluated: `r = null` / `r = { y = 1 }` / `a = { x = ${missing} }` / `a = ${r}` is an error (zig `duplicate-keys-and-object-merging/015`, E16).

## 6. Cycles

### 6.1 Active substitutions [LB ConfigReference.java:71, 109-123; E23 rule 0 view sensitivity]

Resolving a `Subst` `S` in view `V` (unrestricted or restricted):

1. Check `memoS` (§5.1). On a hit, return it (subject to the presence rule of §5.3).
2. If `(S, V_slots)` is **active**, raise a **re-entry** (§6.2). `V_slots` is `V` without its path mappings (§3.5). [LB ResolveContext.java:176-181]
3. Mark `(S, V_slots)` active, perform `lookup` (§3.3, §7.2), then unmark it.

- Only `Subst`s are ever marked. Stack walks, objects, lists and concatenations are not marked.
- **Marker identity.** The `S` of a marker is the substitution's marker identity:
  - A substitution written in the document is its own instance. That includes the relativized copies of §7.1.
  - A substitution that §5.5 creates is **(its origin, its path)**. Its origin is the document substitution at the root of the chain of lookups that produced the object whose child it replaces.
  - §5.5 makes a new one each time it rewrites a new object, but it is the same marker every time (rv150–rv153, §10.1). [o3co, §11 J8]
  - Lightbend marks by instance (`ResolveContext.cycleMarkers` is an identity set). It still terminates on these documents, and rv150–rv153 have its values: its look-back replaces the node in a partially resolved tree, so it never adds a path mapping and never rebuilds the object each round.
- The marker includes the view's document-slot mappings. So `S` reached again inside a look-back view of a document slot is resolved **afresh** there [E23 rule 0]. Lightbend's markers ignore the view, and it errors in document order on 037, 048, 023 and P2-with-`b`-first.
- A look-back on a merged leaf adds only a path mapping, so it never makes `S` fresh (§3.5). This is what keeps rv079/rv080 at Lightbend's cycle error and bounds the recursion (§10).

### 6.2 Re-entry

A re-entry happens in two cases:
- (a) §6.1 step 2: an active `(S, V)` is needed again;
- (b) §4.4: a lookup reaches EMPTY outside the own-path exception and finds nothing in the original path or the environment. Only in strict mode: under allowUnresolved §8.2 keeps that lookup, and nothing re-enters (§4.4, §11 J5).

### 6.3 What a re-entry does [E23 rule 1]

A re-entry (§6.2) closes a **cycle**. Its members are active `Subst` frames (§6.1 step 3), listed from the inside out:

1. The **closing** frame is the innermost active frame: the substitution whose lookup led to the re-entry. In case (a) the new attempt at the re-entered `(S, V_slots)` starts no frame, so the closing frame is the one that needed it again. In case (b) it is the substitution whose lookup reached EMPTY.
2. Then each enclosing frame in turn, out to the nearest one that **left the re-entered field**:
   - in case (a), the frame of the re-entered `(S, V_slots)` itself;
   - in case (b), the nearest enclosing frame of a substitution written inside the entry that the EMPTY stands under (§4.2, §4.4). When both the full path and the original path (§7.2) reach an EMPTY, the full path's is used. If no active frame is one, because the lookup ran in a view taken from a memo (§5.3), the list goes on to the outermost active frame.

[E23 rule 1; Lightbend catches every re-entry at the innermost frame, ConfigReference.java:96-105, ResolveContext.java:176-181]

The re-entry passes through the members in that order, closing frame first:
- **The first optional member that is not a self-reference answered by rule 0** catches it. Its result is MISSING, exactly as if its path were undefined. It is remembered per §5.1, but only in case (a). Resolution continues from there, and nothing outside that frame is affected.
- A **self-reference answered by rule 0** is a `Subst` that is resolved in a view mapping some field to the non-EMPTY substitute below the very entry the `Subst` is written in (§3.2 W3, §4.2). In addition, the `Subst`'s path must be that field's path, an ancestor's, or a path inside it. Such a member is never chosen: it reads the field's earlier assignments, and dropping it would drop the field's history. The re-entry passes on.
- **A self re-entry is caught by its own optional frame**, whether or not rule 0 answered it. A self re-entry is case (a) where the re-entered `(S, V_slots)` is the closing frame's own: the cycle has one member, and no other frame lies between. A substitution answered by rule 0 meets its own marker again only through a merged-leaf look-back (§3.5): its path mapping never makes a marker fresh (§11 J3), and a created reference keeps its marker (§11 J8). Rule 0's exclusion covers the members of a longer cycle.
- **If no member catches the re-entry**, the error is UnresolvedSubstitution ("part of a cycle"), and it aborts the whole resolve. That happens when the last member, or the outermost frame, does not catch it. No optional outside the cycle can absorb it.
- **Memo entries are discarded per §5.4.** Each member that the re-entry passes discards what it wrote. The catching frame applies §5.4 to its own frame, so all work after the dropped substitution, up to and including the closing one, is discarded and resolved again when it is next needed (E23 rule 2).

**Key names and document order.** The members are the active frames, nested in the order the resolve reached them. The only properties rule 1 reads are whether a member is optional, which entry it is written in, and its view mappings. None of these depends on a key's name, so rule 1 is theoretically key-name independent: renaming keys while keeping the assignments' order does not change which frame catches (§11's principle). It does depend on document order (§3.1): which field is visited first decides which frame closes a cycle.

**Rule 0 and rule 1** (theory). Rule 0 answers most self-references by a look-back view. A substitution answered there is not re-entered: inside that view, its field stands for its earlier assignments only (§4.1), and a document substitution reached in a different view is fresh (§6.1). Rule 0 and rule 1 meet in two places, and nowhere else:
- a self-reference answered by rule 0 that lies on a longer cycle is passed over, as above;
- a field with nothing to look back at (§4.4, EMPTY) is a re-entry handled by rule 1, after the original path and the environment have found nothing (E23-am4).

**Values of the #128 rows.** They must be identical in all four implementations.

| row | value | Lightbend 1.4.10 as named |
|---|---|---|
| 024 `e += ${?c}` ×2 / `c = ${e}` | `e = [[]]`, `c = []` | `{c: [], e: []}` |
| 025 (`c` first) | `e = [[]]`, `c = []` | `{c: [], e: []}` |
| 026 `a += ${?b}` / `b += ${?a}` | `{a: [[]], b: []}` | same |
| 027 (lines swapped) | `{b: [[]], a: []}` | `{a: [[]], b: []}` |
| 039 `v { x = ${?r} }` / `r = ${v}` | `{v: {}, r: {}}` | same |
| 045 `d = yes${?c}` / `c = ${d}` | `d = c = "yes"` | same |
| 046 `e += ${?c}` / `c = ${e}` | `e = c = []` | same |
| 057 `b = [${?a}]` / `a = [${?b}]` | `{b: [[]], a: []}` | `{a: [[]], b: []}` |
| 063 `d = [${?c}]` / `c = ${?d}` | `{d: []}` | `{c: [], d: []}` |
| 064 (`c` first) | `{c: [], d: []}` | same |
| 065 `e = x${?c}` / `e = ${e}y${?c}` / `c = ${e}` | `e = "xyx"`, `c = "x"` | `{c: "xy", e: "xy"}` |
| 066 (`c` first) | `e = "xyx"`, `c = "x"` | `{c: "xy", e: "xy"}` |

In 039, 045, 046, 024, 025, 065 and 066 the closing substitution is required, so rule 1 drops the optional further out. With these key names Lightbend's hash order breaks 039, 045 and 046 at an optional too; with keys renamed so that its order is file order, it errors on 039, 045, 046, 024 and 065 (E23).

Rows 022 and 023 (#127) need no cycle break in this model: both give `{b: {c: [[1], 2]}, y: [1]}`.

**Rule 1's scope against Lightbend** is recorded in [E23](extra-spec-conventions.md#e23) ("Rule 1's scope against Lightbend", approved by the user on 2026-11-29). That entry also gives the numbers re-measured on this model.

## 7. Include and environment

### 7.1 Include

- An included file is parsed on its own.
- When it is included inside an object at path `P` (non-empty), every `Subst` in it is **relativized**: its path becomes `P ++ path`, and `prefixLength` increases by `|P|`. Objects, lists, stacks and concatenations are relativized recursively. An include at the root is not relativized. [LB ConfigParser.java:216-219, ConfigReference.java:144-147]
- The included keys are merged per §2.2. `+=` across includes then needs no special case (#134).

### 7.2 Lookup order [LB ResolveSource.java:90-136; E17]

For `Subst(path, optional, prefixLength)`:

1. `find(path)`, the full, relativized path.
2. **Only if not found** and `prefixLength > 0`: `find(path[prefixLength:])`, the original path.
3. If still not found, the environment:
   - when `prefixLength > 0`, first the variable named by the full dotted path, then the one named by the original dotted path [E17: full base first, then bare; Lightbend consults only the bare name];
   - otherwise only the original name.
4. If still not found: `${?…}` gives MISSING, and `${…}` an UnresolvedSubstitution error, which aborts the resolve.

Further rules:
- A path that is found but resolves to MISSING does **not** consult steps 2–3 (rq29, #123, rq01).
- `${X[]}` list expansion keeps its current semantics (E6, S13c, E17 order).
- Step 3 runs only when the resolve options enable the environment (the default).

### 7.3 Optionals in context (unchanged, S13.11–S13.15) [LB]

An undefined (MISSING) optional:
- as a whole stack entry: the entry is skipped (W5), and a field left with nothing is not created;
- as a list item: the item is dropped;
- as a concatenation piece: the piece is omitted (§1.3).

## 8. API

### 8.1 `resolve()`

§3.1. When several fields fail, the error reported is the first in §3.1 visit order.

### 8.2 `allowUnresolved`

- A required `Subst` that would raise an *undefined* UnresolvedSubstitution, or that resolves to nothing (MISSING, e.g. through an optional substitution that is absent), resolves to itself instead. That includes a lookup that reaches EMPTY and finds nothing in the original path or the environment (§4.4). [LB ConfigReference.java:107-111: `v == null` covers both] The reference model kept only the undefined case until #150's round-3 alignment; the sibling gate's re-pin records the 319 outcomes that moved.
  - A multi-entry result one of whose entries is itself such a value is a **kept stack**: `a = ${U}` / `a = {x = 1}` resolves to the object on top of the unresolved `${U}`.
  - **A kept concatenation.** A concatenation is kept, not joined, when one of its pieces is itself such a value: an unresolved substitution, a kept stack, or a kept concatenation. It counts as such a value.
    - A kept concatenation used as a piece is flattened into the enclosing concatenation, as Lightbend flattens nested concatenations. Its known pieces then meet their new neighbours. So `a = ${missing} [1]` / `b = ${a} {x = 2}` is a WrongType error, as in Lightbend.
    - An object or a list that merely *holds* an unresolved value is not such a piece. It is joined as §1.3 joins it: objects merge, lists concatenate, and the conversion and whitespace rules of §1.3 apply first. Only then is an object or list next to a piece of another kind a type error (E12), under `allowUnresolved` too. So `x = {k = ${missing}}` / `y = ${x} [1, 2, 3]` is a WrongType error (dr49, Lightbend 1.4.10 agrees), while `x = {0 = ${missing}}` / `y = ${x} [1]` converts the object to a list first (§1.3 rule 0), and the lists join to `[${missing}, 1]` (Lightbend agrees; the reference model does not model rule 0, and gives WrongType there).
    - Adjacent resolved pieces of a kept concatenation are still checked against each other (E12).
    - Its weight is in §10.3. An object entry that merely contains one (`a = 1` / `a = {x = ${V}}`) does not make a kept stack.
  - **A substitution whose target is a pending merge** [LB 1.4.10 ConfigReference.java:113-118]. Under allowUnresolved a substitution can resolve to a multi-entry value: a kept stack, or an unresolved object over another value. That is Lightbend's pending merge, and Lightbend decides what to substitute on its `carriesIgnoredFallback` test (§5.5). One rule, two branches:
    - **The merge is a kept stack that carries ignored fallbacks** (§5.5): the substitution is not replaced. It stays itself, kept unresolved, as an undefined one does. `b = [[]]` / `b = ${missing}` / `b = {x=1}` / `a = ${b}` keeps `a = ${b}`, as Lightbend writes it, and `${?a.z}` then looks into a reference, which is not an object: `z` is not found and the document loads (dr54). Substituting the stack instead made `${?a.z}` walk it, reach `${missing}` and fail with NotResolved. The top entry need not be an object: `b = 1` / `b = ${missing}` / `a = ${b}` keeps `${b}` too, as in Lightbend.
    - **Otherwise** the substitution gives the merge. A concatenation that joins a merge whose top entry is an object, and that does not carry ignored fallbacks (§5.5), with a list fails with NotResolved: the object cannot be converted to a list while it is unresolved [LB ConfigConcatenation.join → DefaultTransformer.java:83-93 `keySet()` → ConfigDelayedMergeObject.java:195-202]. `b = ${missing}` / `b = {x=1}` / `a = ${b} [1]` is NotResolved (dr55), where keeping the concatenation loaded. Compare dr49: an object that merely holds an unresolved value, next to a list, is a WrongType error. The joins are checked left to right as §1.3 makes them. An object after the merge merges into it and leaves it pending (Lightbend's `right.withFallback(left)` is still a ConfigDelayedMergeObject): `o = {y=2}` / `a = ${b} ${o} [1]` is NotResolved (dr60), and `a = ${b} ${o} "s"` stays a kept concatenation (dr61). The whitespace after the merge, or after a list before it, is dropped, so `l = [1]` / `a = ${l} ${b}` is NotResolved too (dr58), and an earlier failing join is the error reported, so `s = x` / `a = ${s} [1] ${b}` is a WrongType error (dr59).
    - [o3co] An unresolved object over another value with no entry kept unresolved (`b = 1` / `b = {x = ${missing}}`) carries ignored fallbacks but is still substituted. Lightbend keeps the reference there too, which changes only the kept form. The round's broader variant that kept every such reference moved sibling-gate agreements away from Lightbend, so it was not adopted.
    - `limit_probes.py` pins the kept form of the first branch (`kept_reference_carries`, weight 5).
    - Interaction with §11 J1: fuzz fzA/017225 (allowUnresolved; Lightbend stable) left Lightbend's answer with this rule under J1's earlier "found" (a NotResolved where Lightbend keeps the document unresolved). With J1's peek (§3.4) it keeps Lightbend's answer; measured again with both in place.
- Cycle errors (§6.3) still abort. [LB :102-105]
- **A lookup through a kept stack can fail with NotResolved** [LB 1.4.10 ConfigDelayedMergeObject.java:246-325; §11 J7]. When `find` (§3.3) descends into a kept stack whose top entry is an object, `child` (§3.4) walks its entries from the top. If it reaches the kept unresolved value before the key's raw stack ignores fallbacks, the resolve fails with NotResolved.
  - It applies to `${?…}` as to `${…}`. No optional catches it: like a cycle error (§6.3), it aborts the whole resolve. Lightbend's `ConfigException.NotResolved` passes through `ConfigReference.resolveSubstitutions`, which catches only `NotPossibleToResolve`.
  - The error is each implementation's NotResolved error, the `NotResolved` category of the deferred-resolution fixtures (dr36–dr48). §0 leaves each implementation's error classes out of scope; only the category is compared (§12).
  - Examples, each in every line order and for every key name (dr36–dr41, dr45, dr46, dr48; dr42–dr44 and dr47 are o3co):
    - `a = ${U}` / `a = {x = ${?unset}}` / `c = ${a}` / `b = ${?c.x}`: NotResolved. `x` is present, but `${?unset}` does not ignore fallbacks. Before #146 this gave the environment's `c.x` with `c` resolved first, and no `b` with `b` first.
    - `a = {y = 1}` in its place: NotResolved. The kept `${U}` may still hold `x`, so `x` is not "not found".
    - `a = {x = {m = 1}}`: NotResolved for `${?c.x}` and `${?c.x.m}`. An object does not ignore fallbacks.
    - `a = {x = ${r}}` / `r = 5`: NotResolved, judged on the raw `${r}` (§5.3, J7). So is `a = ${t}` / `t = {x = ${r}}` (dr43, dr45), also through `d = {c = ${a}}` / `${?d.c.x}` (dr44, dr46). `${?c.x.m}` there is not found instead: `x` is resolved toward `m` (§3.4).
    - `a = ${U}` / `a = {x = ${s}}` / `s = [${r}]` / `r = 5` / `c = ${a}` / `${?c.x.y}`: NotResolved (dr47, dr48). The raw list does not ignore fallbacks, so the kept `${U}` may still hold `x`. Compare `${?c.x.m}` on a resolved `x` below, which is "not found".
    - `a = ${U}` / `a.l += 1`, and `a = ${U}` / `a = {x = ${?a.x}}`: NotResolved. The look-back `${?a.l}` of `+=` (§2.2) is a lookup through the kept stack below it.
    - `a = {x = 1}`: `b = 1`. `1` ignores fallbacks, so the walk stops there (dr40).
    - `a = {x = 1}` / `a = ${U}`: the top entry is not an object, so the kept stack is not an object. `c.x` is not found, and §7.2 continues to the environment.
  - These hold for every key name. Where the lookup is part of a cycle, document order decides where the cycle breaks (§3.1, E23 document order), so swapping lines can change the result (§11 J9, dr50–dr52): `b = {y = ${a.y}} ${U}` / `b.y = 1` / `a = ${U} ${?b.x}` loads with `a` and `b` kept; with `a` written first it is NotResolved.

### 8.3 `withFallback(receiver, fallback)` [E12; LB SimpleConfigObject.mergedWithObject]

- The roots combine as `fallback(receiver's root stack, fallback's root stack)`. Per key this is the §2.1 rules: the receiver's assignments are on top, and a receiver value that ignores fallbacks drops the fallback's entries (F2).
- A resolved Config merged again (`withFallback`, `resolveWith`, `getConfig(…).withFallback`) keeps its objects' ignoresFallbacks and its strings' quotedness as resolution left them, as Lightbend's resolved values do. Being resolved first changes neither: a resolved `a = null` / `a = {x = 1}` still drops a fallback's `a` entries, whether or not its resolve had substitutions to evaluate, and a resolved unquoted `" "` is still dropped after a list (§1.3 rule 3). [`deferred-resolution/` dr33, dr34, dr35]
  - This keeps marks on the values of the Config itself. A `Subst` that copies an object out of a resolved Config still follows §5.5, which clears the flag: `resolveWith` of `b = {helper = 0}${a}` against a resolved `a = null` / `a = {x = 1}` gives `b = {helper: 0, x: 1}` (Lightbend 1.4.10).
- **Key order**: the receiver's keys first, in the receiver's order, then the keys that only the fallback has. This applies at every object level merged by this call. It overrides F5's parse-time order. [E23 terms: "Config combined with withFallback puts the receiver's keys first"; §11 J4]
- Look-back crosses layers as in E12 (dr04–dr06).
- The order only decides which field is resolved first. W5 folds during resolution merge entries that are already resolved, so the key order of a folded result never changes a value. It is not asserted: fixtures compare JSON objects regardless of key order.

### 8.4 `resolveWith(source)` [E12 decision 9]

`resolveWith` first replaces the receiver's substitutions, then resolves what comes out as a document of its own (§3.1). The source must be resolved (E12 decision 10), and is never part of the document, so none of its keys reaches the result.

**Replacing.** Each `Subst` of the receiver is replaced by the first of these that exists:

1. the source's value at its full path, then at its original path (§7.1, §7.2); a value copied out of the source carries no ignoresFallbacks flag (§5.5);
2. the environment's value (§7.2 step 3);
3. for an optional `Subst`, nothing: the entry, piece or list item is left out, as §7.3 leaves out what is missing. A key whose stack is then empty is not in the document;
4. for a required one, an undefined `Subst`: resolving it is an UnresolvedSubstitution error, whatever the receiver holds at its path.

The receiver's own value at the path is not read: `x = ${a}` / `a = 1` with a source `a = 2` is `{a: 1, x: 2}` (dr73), and with a source without `a` an error (dr74). [LB SimpleConfig.resolveWith, ResolveSource]

**A look-back is not replaced** [o3co]. It is resolved with the document, by §4, and reads the receiver's own earlier assignments: `a = [1]` / `a += 2` is `[1, 2]` whatever the source holds (dr78). A `Subst` is a look-back when all three hold:

- it is assigned to a field, alone or as a piece of a concatenation. Inside an object it is not one for the field that holds the object, and inside a list nothing is, however deep: `a = [1]` / `a = [${a}]` (dr77, Lightbend) and `a = [{b = 1, b = ${a.b}}]` (dr83) read the source;
- its path is that field's, or one inside it;
- an assignment before it in the receiver, not itself left out, may define that field: one to the field, or the last one to the key of an object around it, if that is an object or may become one (`x = ${o}` / `x.k += 2`). A substitution counts as the value that replaced it, and a concatenation with a list in it as a list. A scalar or a list hides what is assigned before it: `a = {k = [1]}` / `a = [5]` / `a.k += 2` with a source `a.k = [7]` is `{a: {k: [7, 2]}}` (dr82, Lightbend; dr84 in parts).

Lightbend 1.4.10 has no answer where a look-back has something to read, nor for any other field left with several assignments: it throws BugOrBroken ("replace in parent not possible", [#151](https://github.com/o3co/xx.hocon/issues/151)). Such a field is resolved as in any document, so `x = {a = 1}` / `x = ${?missing}` with a source `x = {b = 2}` is `{x: {a: 1}}` (dr79). Where nothing comes before it, a self-reference reads the source, as Lightbend does: `a += 2` with a source `a = [7]` is `[7, 2]` (dr76).

**Under `allowUnresolved`**, a required `Subst` of case 4 stays as written. The result is then the replaced document: what was found is in place, what was left out stays out, and a later `withFallback`, `resolve` or `resolveWith` looks up only what is left, without reading the first source again (dr80, dr81).

## 9. Whole-document result

The result tree contains merged, resolved values only. No `Subst`, `Concat` or multi-entry stack remains (except under `allowUnresolved`).

## 10. Termination and complexity

### 10.1 Termination

- Only a `Subst` starts a lookup. Every nested resolution of a `Subst` is checked against the markers of §6.1, which key on `(S, V_slots)`.
- `V_slots` maps document slots to `substitute(st, i)` of stacks that are document stacks or substitutes of them, so the set of `V_slots` is finite, and so is the set of markers.
  - This needs `V_slots` to be keyed only by slots created by parsing. A slot built while resolving enters it only as the document slot it aliases (§3.4) or rewrites (§5.5 rule 1), never under its own identity. An alias of a merged leaf is that merged leaf, so it never enters (rv132–rv138). Keyed under its own identity, it would be a new slot at every rebuild, so `V_slots`, and the markers, would have no bound.
- Path mappings of merged leaves (§3.5) are not part of a marker. However many of them a lookup creates, a nested resolution of the same `Subst` under the same `V_slots` is a re-entry.
- A `Subst` that §5.5 creates is marked as (its origin, its path) (§6.1), not as the new instance.
  - Each rewrite of a new object creates a new instance. A restricted result that is not memoized is a new object each time: it is unresolved, or a merged-leaf look-back added a path mapping.
  - Marked by instance, such a substitution was a fresh marker in every round. The document substitution that produced it had already finished, so it was not active across rounds. In rv150, rv152 and rv153 the nested lookups were a chain of created substitutions only, which recursed without bound. The model, py and ts all did this, while Lightbend gives a value. rv151 is rv150 with the reader written last; it never recursed, and it guards the order.
  - Marked as (origin, path), the next round's copy is the same marker, so it is a re-entry (§6.2).
  - A created path is its origin's path followed by a key path inside a value that a lookup returned. So for each origin and `V_slots` there are finitely many created markers, **assuming** the values lookups return have bounded depth. Every value is a finite tree built from the document, but this text does not prove a bound on their depth across rounds. The fuzz (12,000 mutation documents around the shape, 234 documents that exercise created references, and 40,000 corpus documents in five modes) found no unbounded chain.
- So the depth of nested `Subst` resolutions is bounded by the number of marker identities × `|V_slots|` (plus one transient level per document frame), and resolution terminates (rv079/rv080 end in Lightbend's cycle error).
- An implementation must not let anything other than document-slot mappings into a marker, must not key a slot built while resolving under its own identity as a document slot, and must not mark a §5.5-created substitution by its instance.

### 10.2 Complexity

The rules above fix *what* is computed. The following fixes *how much*. The four implementations must stay within these bounds.

**Required mechanisms:**

1. **Lazy merge (overlay).** An object merge during resolution (F5 in W5, or an object concatenation in §1.3) does not copy keys. It builds an overlay: the list of object layers, top first.
   - A field of an overlay is merged on demand. Fold that key's stacks top-down, stopping at the first stack that ignores fallbacks (F2).
   - The key set is computed only when the object is iterated (for output, or a full `resolveObj`), each layer once.
   - A walk extends its own overlay in place: one overlay per walk, not one per merge.
   - **A concatenation's object joins extend one overlay**, as a walk's do. An object joined (§1.3 rule 1) onto the result of the same concatenation's earlier joins is pushed on top of that overlay; the result is never wrapped in a new overlay per join. An object that ignores fallbacks replaces the result instead (F2), as before. The fields are the ones the per-join merges give, and so are those of a flagged copy of the overlay (F6). A key's field is folded join by join: the new object's stack over the result so far (`fallback([q_j], [R_(j-1)])`, F5), with item 9's skip judged against the new object's entries only. The fold starts at the topmost layer whose stack ignores fallbacks (F2), so no layer below it is asked. Folding the joined objects as one flat walk instead (item 9's skip judged against every layer above) gives a different value: with the ring `a0 = {k1 = 1} ${?a1} {y = ${?a1}} ${?a1}`, `a1 = {k2 = 1} ${?a2} {y = ${?a2}} ${?a2}`, `a2 = {k0 = 1} ${?a0} {y = ${?a0}} ${?a0}`, the keys of `a0.y` come out as `k2, k0, y` instead of `k0, k2, y`, because the same object is joined twice.
   - **An overlay's field map is built in one pass over its layers**, each layer folding only its own keys. When the object is iterated, every (layer, key) pair is folded once, in the order of the on-demand fold above, so each field is the one that fold gives (the same entries, the same item 9 skip, the same F2 stop) and keeps its identity (a slot, §2.1). A concatenation's overlay builds its map key by key through an index from keys to the layers that hold each key, built once (a chain of at most eight layers is scanned instead: a constant per key). **Exception:** a layer that is itself an overlay (also under a §5.5 wrapper or a patch) is not listed on its own. Its keys come from this overlay's single key walk (item 6), which shares the nested overlays' key lists; listing each nested overlay separately walks that shared structure again (`selfcat_large` took 19.2 s instead of 4.8 s at N = 800 when each nested overlay was listed on its own). An overlay with such a layer is folded key by key over its layers instead.
   - The flag of an overlay is its bottom layer's (F5). A key held by one layer, or whose top stack ignores fallbacks, is that layer's slot (§2.1).
   - "Resolved" and "carries ignored fallbacks" are computed once per object once parsing is over (objects never change after that), and "carries" is exact.
   - "Resolved" of an object built while resolving never builds its field map (item 5).
   - The fold of a field's stacks extends a private list in place (F3/F4).
2. **Lazy restricted overlay.** A restricted resolution (§3.4) touches only the slots on the path. The restricted object is the original with one key replaced or removed (a patch, never a copy). Other keys stay raw, and merging partial layers is an overlay. A restricted lookup never visits a key that is not on its path.
3. **Lazy substitutes.** `substitute(st, i)` (§4.2) is a reference `(st, i)`. The fold is computed only when a lookup reaches the mapped slot, then cached. Folding appends in place: F3/F4 add one entry at the bottom.
4. **Journalled memo.** Every memo write is appended to a journal. A §5.4 snapshot is the journal length, and a discard pops entries back to it.
5. **"Resolved" without a field map.** A restricted lookup makes a new patch, overlay or substituted object per reader, so asking one whether it is resolved must not copy its fields.
   - An object answers from its **unresolved keys** (the keys whose stack is not a single resolved value). A parsed object lists them once.
   - A patch (item 2): the base's unresolved keys other than the replaced key, then the replaced key if its new field is unresolved.
   - An overlay (item 1): it is resolved when every layer is. Otherwise only the keys that some layer has unresolved are merged and looked at, stopping at the first that stays unresolved. A key resolved in every layer that has it is resolved in the merge (F2, F5 and F6 keep it so). A resolved layer (its answer is cached) is skipped, and a layer that occurs twice is looked at once, so nested overlays that share a layer are never walked twice (an object merged with itself at every level would otherwise be walked `2^N` times).
   - A substituted object (§5.5) has its base's unresolved keys: the rewrite keeps each child resolved or not.
   - §5.5 does not ask whether the whole object is resolved. Its rule 1 is applied to a resolved object too: there it gives the same children as rule 2 alone (every child object is resolved, and nothing else carries ignored fallbacks).
6. **An overlay lists its keys once, through wrappers.** An overlay's key list (bottom layer first) is computed by one walk through its layers and kept.
   - A §5.5 substituted layer has exactly its base's keys, so the walk goes on into the base. It builds no field map for the wrapper and starts no new walk.
   - A patch layer gives its base's keys, minus a removed key.
   - A layer met twice is walked once.
   - A nested overlay whose key list is already known is not walked again.
   - A nested overlay that the walk entered first, before any key was listed, keeps its keys as a prefix of the outer list (a shared append-only list and a length), not as a copy.
   - Without this, a chain of overrides (`b_i = ${b_(i-1)} {x = i}`) re-walks every level below it: O(N²) for a linear-size output. Copying a list per level instead is O(N²) on selfcat, and building wrapper field maps O(N³). Probes: `selfcat_large`, `chain_override`, `chain_override_rev`; ts measured ×6.1 → ×4.8 per doubling on selfcat at N = 1600 with the wrappers walked through.
7. **"Carries ignored fallbacks" without a field map.** §5.5 asks it of every unresolved child object, so a restricted reader through a substituted object asked it of a new object per reader.
   - A patch's carrying keys are the base's carrying keys other than the replaced key, plus the replaced key if its new field carries.
   - An overlay's carrying keys are found among the keys of every layer except the widest one, plus the widest layer's own carrying keys. A key that only the widest layer holds keeps that layer's slot, so it carries exactly when it carries there. Each candidate's merged field is then looked at. The widest layer is chosen by key count, and a patch or a §5.5 wrapper counts its base's keys without listing them.
   - A parsed object lists its carrying keys once.
   - Probes: `subst_patch_nested`, `subst_overlay_nested`.
8. **Parse-time writes copy nothing.** The parser owns every object and stack it builds, so `fallback` at parse time works in place.
   - F3 and F4 put the new entries on top of the existing stack, using an append-only store (bottom first) or a persistent structure, turned into the resolver's stack once when parsing ends.
   - F5 merges the new object into the existing one.
   - This holds for every write: a key, a dotted path, a nested key reached through F5, and the keys an `include` merges (§2.2).
   - An object concatenation joined while parsing (§1.4) still merges through an ordinary `fallback` on copies. It must see ordinary stacks, so any parse-time store is turned back into one there (rv156–rv158).
   - Copying is O(N²) for N writes to one key or N keys added to one object. Probes: `many_writes`, `nested_writes`, `path_widen`; ts measured 28,000 assignments at 2.6 s.
   - **No answer about an object is kept past a later write.** A write can change an object after the parser asked something of it: F6 asks whether an object is resolved (`a = 5` / `a { n { p = 1 } }`), and `a.n.z = ${c}` then writes into that object in place. Keep only answers computed while resolving, or copy the object before such a write, as ts does. An answer kept from parsing left `${c}` in the output (rv162).
9. **No inert value is folded under itself.** Neither a walk nor an overlay folds an inert entry under itself. *Itself* means the same **written occurrence under the same memo key**: one parse-time document value, identified by its source position after include expansion (two includes of one file are different occurrences: each is parsed anew), reached again; or one §5 memo entry handed out again, under whichever key it answers (its own: the same slot or substitution, the same view mappings at or below it, the same restriction; or a restricted request that a full result answers, §5.3), whatever occurrences it was built from. Two resolutions of one written object in different views are different values. A §5.5 wrapper is a different value from its base (§5.5 may replace its children, and created markers key on the substitution, J8); two wrappers are the same value only when the same wrapper is handed out again (one per (value, substitution), §5.5).
   - §3.2 W5 skips an inert entry of the result that is the same value as one already folded in this walk, for example two substitutions that resolve to the same memoized result;
   - an overlay's field fold (item 1) skips a layer whose stack holds only inert entries already in the fold, for example the field entries that two §5.5 wrappers of one object share.
   - An implementation that shares no instances tags each value it builds with (written occurrence, memo key) and compares tags. One that shares memoized results may use instance identity to *implement* this, since the memo hands out the same instance for the same key. Neither is permission to rely on instance identity anywhere else (the instance keys of §3.5 and §6.1 are #154).

   **Inert** means that no substitution or concatenation in the value can be reached by a look-back through the stack that holds it: a scalar; a list from the document as written, returned raw under a restriction (§3.4) (its items look back through their own fields, never through the stack that holds the list); a list built while resolving, when it is resolved; an object whose every field holds only inert entries. **The skip is normative**, not an optimisation: the number of copies of a value in a stack decides which slots are merged leaves (§3.5) and so outcomes (§11 J10, #154). An implementation skips exactly these duplicates and folds every other one. A value that is not inert is folded again: an object whose field holds a look-back (`b.x.z = ${?b}` / `b.x.z = {}`) gives that look-back its copy to see, and skipping it turned Lightbend's value into a cycle error (rv159, rv160).
   - **Once a value kept unresolved (§8.2) is met in a walk or fold, nothing after it is skipped.** The kept form keeps every entry, as Lightbend writes it, including an object next to the kept entries (`b = ${m}` / `b = {x = 1}` / `a = ${b}` ×2 keeps `a: {x: 1}, ${m}, {x: 1}, ${m}`), so its weight (§10.3) is that form's (`limit_probes.py` row `kept_duplicate_object`: 24). The rule is observable in both places: `limit_probes.py` row `kept_guard_after_kept_value` (26; 24 if the walk skipped the entries after the kept value) and row `kept_guard_overlay_field` (37; 31 if the field fold skipped the layer after it) each fail without it, and Lightbend 1.4.10 writes every entry in both. "After" means the later results of the walk and the later layers of the fold. The result that holds the first kept value is judged like any other: in a walk, its inert duplicates are skipped wherever they stand in it, before or after the kept value; a field fold skips only whole layers, and a layer that holds a kept value is never skipped, since a value kept unresolved is not inert. A value kept unresolved is not inert, so it is never skipped itself. No committed document, none of the 40k fuzz and none of 30,000 shapes searched around a raw list read through a kept stack tells this apart from keeping those entries too. A multi-entry result is not a separate case.
   - Whether an occurrence was already folded is a constant-time lookup (for example a map keyed by the occurrence), not a scan of `merged`. A scan makes each walk step O(d), against the bounds below: `pluseq_merged` went from 0.43 s to 2.02 s at N = 800.
   - Without this rule, a chain of aliases each written twice kept both copies at every level, which is 2^n entries in strict mode too. A raw list that holds a substitution does not ignore fallbacks, so nothing cut it.
     - `t0 = [${r}]` / `t_i = ${t_(i-1)}` ×2 / `o = {x = ${t_n}}`, with `${?o.x.y}` read first: 9.9 s at n = 16, 162 s at n = 18.
     - The same through objects, `s0 = {x = [${r}]}` / `s_i = ${s_(i-1)}` ×2: 13.4 s at n = 22.
   - Stopping the walk at the list instead would skip evaluating the entries below it, which changes errors where Lightbend evaluates them (E16). The fuzz showed 20 such regressions.
   - A document list met as written, returned raw under a restriction, is inert, so it is folded once even when it holds a substitution that stays unresolved (§11 J10). Once resolved under `allowUnresolved`, a list that keeps an unresolved item is a kept form, not inert, and is kept once per copy, as Lightbend writes it: a chain of aliases of such a list still doubles (Lightbend 1.4.10 never deduplicates: `ConfigDelayedMerge.resolveSubstitutions` folds every entry, and its memo is keyed by instance). It is the same class as an acyclic expansion (go.hocon#227), and §10.4 stops it.
   - Probes: `list_alias_chain`, `obj_alias_chain`, and the duplicated-per-level rows `dup_*` (`perf_probes.py --dup`, counting deterministic steps): an inert base, object or list, stays O(N) with the reader first or last, in strict mode and under `allowUnresolved`. An object base with a field that holds a substitution, a look-back or a concatenation is not inert, is folded again at every level, and doubles per level. **A chain of aliases of a non-inert object written twice per level therefore stays exponential: an accepted cost, approved by the user on 2026-11-29** (probe row `dup_alias_obj` below, [#156](https://github.com/o3co/xx.hocon/issues/156); the fix is a structural test of which copies are interchangeable, with #154). The sibling gate (§12) has families for this rule (`i9-self-fold`, `dup-per-level`).
10. **A deep path is looked up once per level.** §3.4 builds the slot that replaces the key on a restricted path from `valueOf(slot_k, view, rest)`. That slot's result for `rest` is that value. `find` (§3.3) descends into the slot and asks for exactly that next, so the answer is recorded (in `memoV`) and not recomputed.
    - Without this, every step of `${a.k.k.…}` re-walks every level below it: O(n²) or worse for one reader of an n-level path. The model measured ×5.4 per doubling, and ts and py measured ×5.5–6.
    - **Only a single-entry result is recorded.** A result with several entries is walked again: recording it handed a second descent the very entries a merged leaf was built from in the first, a look-back view built there applied, and an error became a value (rv161; §3.5, #154). A deep path's levels are single objects, so `deep_path` stays O(n).
    - It also applies during J7's second descent, through that descent's own memo.
    - The restriction of each level is a suffix of the one path. Keying the memo by copied suffixes, as the reference model does, still costs O(n²) memory for one n-level path. An implementation shares the suffix, for example as a cursor into the path.
    - Probe `deep_path`.

**Bounds** (`d` is the length of a stack, `ℓ` the number of overlay layers consulted):

- A restricted lookup of `p1…pn` costs `O(Σ_j (d_j + ℓ_j))` over the levels of the path, plus the memoized resolutions it triggers.
- Each `(slot, stack in the view, mappings at or below, restriction)` is walked at most once. A walk of a stack of length `d` does `O(d)` steps of `O(1)`, besides the entries' own (memoized) resolutions.
- Each `Subst` is resolved once per view in which it is fresh (§5.1), and each `Concat` once per mapping set below its field (§5.2).
- **The field map of an overlay theoretically costs `O(Σ keys written per layer)`**: the sum, over the overlay's layers, of each layer's own key count (a layer that occurs twice counts twice), built once per overlay. No key is looked up in more than a constant number of layers that do not hold it, so it is not `O(keys × layers)`. This holds when no layer is itself an overlay (also under a §5.5 wrapper or a patch). An overlay with such a layer costs `O(keys × ℓ)` (item 1's exception), each nested overlay's own map being built once. The output therefore costs the sum of these over the distinct overlays it reaches, plus `O(1)` per field written. How this composes:
  - **With item 1 (one overlay per walk):** a walk's overlay and a concatenation's overlay are each one overlay. When a walk folds a concatenation's result, that result is one layer, counted by its own key count; it is not unfolded into the walk.
  - **With look-backs and views:** layers are values already resolved in their own views (the look-backs inside a piece were resolved with the piece, §3.3, §6). Building the map folds those values and resolves nothing, so it changes no view, memo key (§5) or look-back.
  - **With restrictions:** a restricted lookup into an overlay folds only the key on its path (item 2). In a concatenation's overlay whose layers are not overlays, that is `O(the layers that hold the key)` once the index is built (or a scan of at most eight layers) (`O(Σ keys written per layer)`, once), not a scan of every layer. Under item 1's exception, and in a walk's overlay, it still consults the `ℓ` layers (the first bound above).
  - **With kept forms and §10.3:** a concatenation kept unresolved (§8.2) builds no overlay, and the joins Lightbend still makes there build one overlay per run of object joins. §10.3 charges a concatenation's pieces before they are joined, so the overlay's shape charges nothing, and the weights are unchanged.

**Perf probes** (`generate/reference-model/perf_probes.py`; not fixtures; CPU time, best of three, on the reference model in Python; all rows measured on one machine):

| shape | bound | N → time |
|---|---|---|
| **fwd**: `N` readers `r_i = ${o.k_i}` before a width-`N` object `o` over `o = ${base}` | `O(N)` | 1000 → 0.10 s, 2000 → 0.20 s, 4000 → 0.45 s |
| **fwd_deep**: the same, `r_i = ${o.k_i.v}` | `O(N)` | 1000 → 0.15 s, 2000 → 0.33 s, 4000 → 0.70 s |
| **fwd_subst**: `N` readers into `o = ${base}`, base a width-`N` object of unresolved fields | `O(N)` | 1000 → 0.10 s, 2000 → 0.21 s, 4000 → 0.45 s |
| **selfcat**: `a = {}` then `a = ${a} {k_i = i}` written `N` times | `O(N²)`: the look-back of the `i`-th assignment walks the `i` live entries below it | 100 → 0.07 s, 200 → 0.29 s, 400 → 1.18 s |
| **pluseq_merged**: `d { x = [] }`, `c = ${d}`, then `c { x += i }` written `N` times | `O(N²)`: each merged-leaf look-back (§3.5) is a new path view, so the leaf of depth `d` is rebuilt, in `O(d)`, at each of `N` levels | 200 → 0.03 s, 400 → 0.11 s, 800 → 0.44 s (re-measured after item 9's identity map; with a scan of `merged` per step, 800 → 2.02 s, ×6.6 per doubling) |
| **subst_patch**: `N` readers `r_i = ${p.k_i.v}`, `p = ${o}`, `o` a width-`N` object with one unresolved field `u = ${?nope}` | `O(N)`: each reader's restricted result is a patch of `o` (item 5) | 1000 → 0.17 s, 2000 → 0.38 s, 4000 → 0.84 s (before item 5: 0.09 s, 0.23 s, 0.70 s; an earlier run) |
| **subst_overlay**: the same readers, `p = ${o}`, `o = ${base}` then `o { u = ${?nope} }`, `base` a width-`N` object | `O(N)`: each reader's restricted result is an overlay with an unresolved layer (item 5) | 1000 → 0.16 s, 2000 → 0.36 s, 4000 → 0.77 s (before item 5: 1.14 s, 4.45 s, 19.1 s; an earlier run) |
| **shared_overlay**: `o_i = ${o_(i-1)}` written twice for `N` levels over `o1 = ${o0}` / `o1 { u = 1 }` with `o0 = { u = ${?nope} }`, read through `t = { w = ${?other}, k { v = 0 } }` / `t = ${o_N}` | `O(N²)`, as without item 5: a resolved layer, or a layer met twice, is not walked again (item 5); walking it again was exponential (×2 per level: N = 20 took 0.5 s) | 100 → 0.02 s, 200 → 0.07 s, 400 → 0.23 s |
| **selfcat_large**: selfcat at larger `N` | `O(N²)`: listing an overlay's keys walks through §5.5 wrappers (item 6) | 400 → 1.21 s, 800 → 5.39 s, 1600 → 20.23 s (before item 6: 400 → 1.52 s, 800 → 7.57 s, 1600 → 41.8 s, ×5.5; an earlier run) |
| **subst_patch_nested**: `N` readers `r_i = ${p.a.k_i.v}`, `p = ${o}`, `o.a` a width-`N` object with one unresolved field | `O(N)`: a patch answers "carries" without a field map (item 7) | 1000 → 0.15 s, 2000 → 0.37 s, 4000 → 0.76 s (before item 7: 0.69 s, 2.57 s, 11.6 s; an earlier run) |
| **many_writes**: `k = [${?u}]` written `N` times | `O(N)`: a parse-time write does not copy the stack (item 8) | 7000 → 0.12 s, 14000 → 0.27 s, 28000 → 0.53 s (before item 8: 0.20 s, 0.64 s, 2.38 s; an earlier run) |
| **chain_override**: `b0 = {x = 0}`, then `b_i = ${b_(i-1)} { x = i }` for `N` levels | `O(N)`: an overlay lists its keys once (item 6) | 1000 → 0.08 s, 2000 → 0.18 s, 4000 → 0.44 s |
| **chain_override_rev**: the same chain written top-down | `O(N)`: a nested overlay's keys are a prefix of the outer list (item 6) | 500 → 0.04 s, 1000 → 0.08 s, 2000 → 0.15 s |
| **subst_overlay_nested**: subst_patch_nested with `o.a` an overlay: `o { a = ${base} }` / `o { a { u = ${?nope} } }` | `O(N)`: an overlay answers "carries" from the widest layer's carrying keys and the other layers' keys (item 7) | 1000 → 0.17 s, 2000 → 0.39 s, 4000 → 0.84 s |
| **nested_writes**: `a.k = [${?u}]` written `N` times | `O(N)`: F5 merges in place at parse time (item 8) | 7000 → 0.17 s, 14000 → 0.35 s, 28000 → 0.69 s |
| **path_widen**: `a.k_i = i` for `N` keys | `O(N)`: F5 merges in place at parse time (item 8) | 4000 → 0.13 s, 8000 → 0.26 s, 16000 → 0.55 s |
| **list_alias_chain**: `${?o.x.y}` read first, `t0 = [${r}]`, `t_i = ${t_(i-1)}` written twice for `N` levels, `o = {x = ${t_N}}` | `O(N²)` at most: a walk does not fold a value under itself (item 9); exponential before (n = 16 → 9.9 s, 18 → 162 s) | 100 → 0.02 s, 200 → 0.05 s, 400 → 0.16 s |
| **obj_alias_chain**: `${?o.x.y}` read first, `s0 = {x = [${r}]}`, `s_i = ${s_(i-1)}` written twice for `N` levels, `o = ${s_N}` | `O(N²)` at most: an overlay does not fold a layer under itself (item 9); exponential before (n = 22 → 13.4 s) | 100 → 0.03 s, 200 → 0.11 s, 400 → 0.46 s |
| **deep_path**: one reader `${a.k.….k}` of an `N`-level object | `O(N)`: each level of the path is looked up once (item 10); before: 400 → 1.82 s, 800 → 9.86 s (×5.4) | 400 → 0.02 s, 800 → 0.06 s, 1600 → 0.15 s (×2.8–3.6 per doubling in the reference model, which keys the memo by copied path suffixes: O(N²) memory, see item 10) |
| **dup_alias_obj** (accepted cost, [#156](https://github.com/o3co/xx.hocon/issues/156), user 2026-11-29): `z = ${?s_N.x.y}`, `s0` an object one of whose fields holds a substitution, a look-back or a concatenation (`s0 = {x = [${r}], w = ${r}}`), `s_i = ${s_(i-1)}` written twice for `N` levels | **O(2^N), accepted.** A value that is not inert is folded again under itself (item 9: its copy is what a look-back below it may see), so each level doubles the stack. There is no cycle, so §10.3 never arms. The round-2 model is exponential here too (also for inert bases); Lightbend 1.4.10 is when its hash order resolves the reader first (a reader named `zz`: 1.14 s at N = 20, 9.1 s at 24; with the row's `z` it is instant). `perf_probes.py --dup` rows `dup_obj_subst_*`, `dup_obj_lookback_*`, `dup_obj_concat_*` print it (×3.9 steps per two levels) and do not assert it | 14 → 0.004 s, 18 → 0.05 s, 22 → 0.79 s, 26 → 12.6 s (strict; the same with the reader last and under allowUnresolved) |

A doubling factor clearly above the bound (about 8 for selfcat, or 4 for fwd) means an implementation copies a merge or a substitute instead of sharing it, or builds a field map to answer "resolved". A §5.5 substituted object is not rewritten again when a substitution returns it (it carries no flag and no child that carries one): a chain of such wrappers makes every access O(depth). The model did that until #143, and `cyclic_chain_n2000` (§10.3) took 615 s there, about ×8 per doubling. py.hocon is O(N²) on it (×4, 2.6 s at N = 2000), which is the floor for its N²/2 output, and so is the model now. Lightbend 1.4.10 itself copies on every merge: selfcat took about 4 s of CPU at N = 200 and about 575 s at N = 800 on the machine that measured the earlier version of this table (machine-relative).

### 10.3 Limits after a cycle break [o3co, §11 J6, E24]

§10.1 bounds how deep lookups nest. It does not bound how many lookups run, or how large a value they build. Two shapes need a bound:
- **A dense web of optional cycles.** With `k` keys, each reading all `k` and written twice, the number of look-back views grows faster than exponentially in `k`, and so does the number of lookups.
- **A doubling ring.** In a ring of optional references written twice, a value can double on every lap: `a_i = ${?a_(i+1)}${?a_(i+1)}x`.

Lightbend 1.4.10 has no bound. It had not finished dense5 after 5 minutes, and it runs out of memory on the string ring. The limits below make every resolve end in bounded work, either with its result or with the error below. They count only inside the region of a cycle break, so a document without a break is never limited.

**Arming.** A **cycle break** arms the limits. A cycle break is a re-entry (§6.2) caught by an optional `Subst` frame under E23 rule 1 (§6.3), which then gives MISSING. That frame is the closing one or one further out on the cycle.
- **A self re-entry does not arm.** This is case (a) when the `(S, V_slots)` needed again is the catching frame itself, and the catching frame is the closing one: the substitution's own lookup reached it again with no other substitution in between (§6.3). Examples: `x = ${?x}`, `a = [${?a}, ${?a}]`, `a = { b = ${?a} }`. Such a cycle has one member. Its result is MISSING, and it can cause no further work.
- **A break that rule 1 makes further out arms**, also when the catching frame is the re-entered one (`d = yes${?c}` / `c = ${d}`: the re-entry passes the required `${d}` and is caught by `${?c}`). Theoretically this is consistent with the interim rule's arming, which armed every break with more than one member. The passed members are unwound and their work is discarded (§5.4), so each is resolved again when next needed, and that repeated work is what the limits bound. A self re-entry has no passed member, and nothing it abandoned is resolved again because of it.
- **Case (b) arms** when an optional frame catches it: a lookup that reached EMPTY with nothing found, §4.4. Under allowUnresolved there is no case (b) (§4.4, §11 J5), so such a lookup never arms.
- **The own-path exception of §4.4 is not a re-entry and never arms.** For example, `z = ${?z} [1]` / `z = {}` (rv144), or `X = ${X}` / `X = {x: 1}` with `X` set in the environment. An ordinary look-back (`a = 1` / `a = ${a}2`) and an environment override (`port = 8080` / `port = ${?PORT}`) are not re-entries either.
- **A cycle that no member catches needs no limit.** It is already an error that aborts the resolve (§6.3).

**Region.** A break opens a region. The region runs from the break until the **outermost active substitution frame** finishes, by returning or by raising. That frame is the `Subst` resolution (§6.1 step 3) with no active enclosing one: the one that a field's walk started.
- Nothing is counted outside a region. A later break opens a new region.
- The region must reach the outermost frame. Ending it when the frame the cycle re-entered finishes loses the bound: a ring grows in the enclosing frames, as they join the results of the frames below them. With that narrower region, the 16-key string ring ran for 170 s in the model and built the whole string.

**What is counted.** Two counts, kept per resolve and summed over all its regions.
- **Lookups.** One for each `Subst` resolution that reaches §6.1 step 3 while armed, that is, one that is neither a memo hit nor active. A memo hit that §5.3's presence rule resolves anyway counts too. The limit is **L = 100,000**.
- **Weight.** A join or a lookup is charged if the limits are armed at the moment it joins or finishes, even if it began before the break. So the frames that enclose the break, up to and including the outermost one, are charged as they finish; that is where a ring grows. While armed, add:
  - For each concatenation that is resolved (not a §5.2 memo hit) and has at least one piece left after §1.3's omissions of MISSING pieces, before it is joined, the sum over its pieces of the following. A whitespace piece that §1.3 rule 3 drops (one that follows a list or an object) counts nothing, so widening that whitespace never changes an outcome.
    - for a scalar, its own weight;
    - for a list, 1 plus its number of items;
    - for an object, 1 (also an object that §1.3 rule 0 converts to a list: pieces are weighed before they are joined).
  - For each unrestricted lookup that finishes with a value (not MISSING, not an error), the written-out weight of that value. **A §5.5 result is weighed as its base wherever the weigher reaches it directly**: as the value itself, an entry of a stack, a list item or a kept concatenation's piece: the base's own entries are counted, so a child that §5.5 rule 1 replaced by a reference is counted by its original entries. A §5.5 result reached through a §3.4 patch's base or an overlay's layer is read through the wrapper, so a rule-1 reference there counts as a substitution, weight 1. (The reference model, py.hocon and ts.hocon all weigh this way; on the published model corpora the replaced-child case is 35 of 15,096 allowUnresolved values.) A restricted lookup's value is not charged (the lookup itself still counts toward L).
  - The limit is **B = 10,000 × V**. It has no cap.

**Weight of a value.**
- **Own weight:**
  - A string, number, boolean or null: 1 + ⌊bytes / 16⌋, where `bytes` is the length in UTF-8 bytes of its text. A string's text is its characters, **after escape decoding**. A high surrogate followed by a low surrogate in the text is the one character they encode (4 bytes), whether they were written as one `\uXXXX\uXXXX` pair or came together through a concatenation. Any other surrogate counts 3 bytes, as U+FFFD would. rv148 and rv149 pin this. A number, boolean or null is counted as written in the source (`1.50`, `true`, `null`). An implementation that normalizes number text keeps the source text for this count.
  - An object: 1. Its keys count nothing: renaming keys must not change an outcome (§11's principle), and a key's length is the same in the document as in every copy.
  - A list: 1.
  - Under `allowUnresolved` (§8.2), an unresolved value is one of three things:
    - a required substitution left as itself;
    - a concatenation that keeps its pieces because one of them is unresolved;
    - a merge stack kept because one of its entries is unresolved.

    It weighs 1 + the written-out weight of each piece or entry it keeps, recursively, the same as its written-out form (except for a §5.5 result met directly, weighed as its base: see the lookup charge above).
  - A kept merge stack weighs 1 + **every entry it keeps**: the unresolved top and the lower entries under it. Held by a field of an object, it adds its entries without the 1: the object adds every entry of every field. Under `allowUnresolved` those entries are part of the value the resolver returns (§8.2).
  - A kept concatenation weighs 1 + **each resolved piece, not joined**, + each unresolved piece. An implementation that joins adjacent resolved pieces for its own representation still weighs them one by one. A type error among adjacent resolved pieces is still raised (E12).
  - When a concatenation is kept is defined in §8.2: only when a piece is an unresolved substitution, a kept stack or a kept concatenation, the last one flattened into it. `x = {k = ${missing}}` / `y = ${x} [1, 2, 3]` is therefore a WrongType error, not a kept concatenation (dr49), and neither 18 nor 23 weight units.
  - A kept concatenation is never joined, so **nothing is charged at a join**, not even for the pieces an implementation joins or checks. It is charged only when a lookup returns it.
  - So a ring that also carries an unresolved required reference is charged as it doubles: `ring_str_unresolved10` / `12` / `16` and `ring_arr_unresolved12` stop on weight, while `ring_str_unresolved8` and `ring_arr_unresolved8` load.
- **Written-out weight:** the own weight, plus the written-out weight of each item (a list) or of each field's value (an object). A value that appears in several places counts once per place. This is the size of the value written out as JSON, not the memory it shares, except for a §5.5 result met directly, weighed as its base (the lookup charge above).
- Not normative: an implementation computes the written-out weight once per value instance and caches it, and may stop counting as soon as the count passes what is left of B.
- Each level of a nested result is charged in full, so a chain of `n` nested lookups inside one region costs about n²/2. The 2,000-level cyclic chain below charges 2,001,000 of its B = 40,020,000.

**V, the number of document values.** V is counted once, after parsing and before resolving, on the object the resolve starts from (§3.1): the parsed document as §1.4 and §2 build it, including the content of included files where §2.2 puts it. After `withFallback` (§8.3), it is the combined root, counted after that merge, so a value the merge drops does not count. A resolve of a sub-config counts that sub-config. `resolveWith(source)` counts the document §8.4 makes of the receiver; the source itself does not count.

| value | counts |
|---|---|
| a scalar: string, number, boolean or null | 1. This includes a whitespace piece that §1.4 keeps between two substitutions. |
| a substitution, `${…}` or `${?…}` | 1 |
| a list | 1 + its items. `[]` counts 1. |
| an object, including the root | 1 + every entry of every slot's stack. `{}` counts 1. Keys count nothing. |
| a concatenation | only its pieces, as §1.4 leaves them. `a = foo bar` is one string: 1. `"x" ${b} "y"` is three pieces: 3. `${a} ${b}` is two substitutions and the whitespace between them: 3. |

The edge cases follow from the §2 desugaring:
- `k += v` is `k = Concat(${?k}, [v])` (§2.2). It counts 2 + the count of `v`.
- Dotted keys create objects (§2.2). Each object counts once after the parse-time merges of §2.1, so two objects that F5 merges count 1. `a.b = 1` / `a.c = 2` gives 4: the root, `a`, and the two numbers.
- A value that F2 or F6 drops at parse time is gone and counts nothing.
- A missing optional include contributes nothing.

rv141 and rv142 pin V. They are the same document with 41 and 40 values, so a cycle region that builds 405,531 units loads with B = 410,000 and fails with B = 400,000. rv146 and rv147 do the same with each edge case above in the document (an `+=`, `[]`, `{}`, a dotted-key F5 merge, an F2 drop, an F6 drop, a kept whitespace piece, an unquoted string with a space, three concatenation pieces, an include): 62 values load and 61 fail.

The arming and the region are pinned by three cases that each read the same weight-405,531 chain from a small document, where any extra arming would fail them: rv143 (a self re-entry does not arm), rv144 (the own-path exception does not arm), rv145 (the region ends with its outermost frame, so a later field reads the chain uncharged).

**The error.** When a count passes its limit, the resolve fails with the error kind **ResolutionLimit**. What is pinned is the kind. The message must contain `resolution limit exceeded after a cycle break`. An implementation may prefix its usual origin (as its other resolve errors do) and add a detail that names the limit (lookups or weight) and the substitution or concatenation at which it was passed.
- No optional substitution catches it, unlike a re-entry. It aborts the whole resolve, like a required cycle (§6.3).
- It must never cut a value short or return a partial result.
- It must never surface as a crash: a stack overflow, an out-of-memory error or a host recursion error.
- It maps into each implementation's existing errors as follows. These are the one error class this document names; §0 leaves the others out of scope.

| impl | error |
|---|---|
| py | `ResolutionLimitError`, a subclass of `ResolveError`, so `except ResolveError` still catches it |
| go | `*ResolveError` whose `Cause` is the new sentinel `ErrResolutionLimit`, so `errors.Is(err, hocon.ErrResolutionLimit)` detects it |
| rs | `HoconError::Resolve(ResolveError)` whose new `kind` is `ResolveErrorKind::ResolutionLimit`. `ResolveErrorKind` is a new `#[non_exhaustive]` enum whose other variant, `Other`, is every other resolve error. `ResolveError` is `#[non_exhaustive]`, so adding the field does not break callers. |
| ts | `ResolutionLimitError extends ResolveError` |

**Host depth is outside this rule.** A guard that fails cleanly with the implementation's own error on deep nesting is per implementation and is not a §10.3 limit. An example is py's `ParseError`, at roughly 250 levels under Python's default recursion limit; the exact depth depends on the call site. A crash (a stack overflow or a host recursion error) is still not allowed. The limit probes measure with such guards lifted.

**One set of values in all four implementations.** The 1.14.x crash guards each protect the old resolver with their own bounds:

| guard | lookups or work after the first cut | value budget |
|---|---|---|
| py.hocon#68 | 100,000 substitution calls | min(10,000 × nodes, 2,000,000) |
| go.hocon#218 | 2,000,000 calls | min(10,000 × nodes, 2,000,000) |
| rs.hocon#199 | 5,000,000 work units, and nesting depth 1,000 | min(10,000 × nodes, 2,000,000) |
| ts.hocon#241 | 200,000 work units, including re-entry snapshots | min(10,000 × nodes, 2,000,000) |

The first cut arms each guard for the rest of the resolve. The window's resolver replaces all four with this section: one arming rule, one region, one set of units, and the values L = 100,000 and B = 10,000 × V. Two changes from the guards matter:
- **The guards arm the whole resolve.** One harmless break, even `x = ${?x}` in a guard that counts it, then limits everything after it.
- **The guards cap the value budget at 2,000,000.** Under that cap, a reader of a large template-based object, written before the object and containing a real cycle, fails at 500 services × 2,000 keys (`copy_first_k500` below).

**What the limits do not reject:**
- a document with no cycle break;
- `x = ${?x}` and any other self re-entry;
- `${?ENV}` overrides;
- the work outside a real cycle's region.

The probes below check large shapes of each kind: 3,000 overrides with 1,000 services over a 2,000-key template, a real cycle inside a large object, a 2,000-level cyclic optional chain, and 60k readers.

**What they reject.**

**L does not grow with the document.** A region that has to start more than 100,000 lookups fails, even when the work after the break is acyclic. An example is `copy = ${app}` written before a large `app` that holds one real cycle and more than 100,000 substitutions. Written after `app`, the same content loads, because the cycle's region then ends before `copy` is read.

**A deliberately tangled web of optional cycles that Lightbend would eventually resolve.**
- dense5 (five keys each reading all five, written twice) resolves to `{}` in about 3 s of CPU in the model without the limits, but its region runs 424,733 lookups, over L (rv140).
- The trade is taken because the next size does not finish in practice. dense6 runs for more than 2 minutes in the model, and Lightbend had not finished dense5 after 5 minutes. The work grows faster than exponentially in `k`, so no fixed L admits every size.

**B grows with the document.** B has no cap, so the most a ring can build before it is stopped grows with the document too: up to about 16·B bytes of strings, which is 160 KB per document value. A small object ring next to a 1,000-item list therefore loads with an output of 2.5 million units (`ring_obj16_pad1000` below), where without the list it is stopped (`ring_obj16`). This is the same class as an acyclic document that copies a shared value exponentially often (go.hocon#227): output size is bounded by the document, not by a constant. §10.4 bounds what either adds to the document.

**Acyclic growth is outside this rule.** Without a cycle break nothing arms, so a document that grows exponentially without a cycle is not bounded here (go.hocon#227's class); §10.4 bounds it. This includes kept stacks under allowUnresolved (§8.2): `a0 = ${U}`, `a0 = {z = 0}`, then `a_i = ${a_(i-1)}` written twice for each `i`, doubles the kept stack at every level. Lightbend 1.4.10 grows the same way: at 22 levels it uses about 71 MB of heap and renders about 210 MB.

**Limit probes** (`generate/reference-model/limit_probes.py`; not fixtures; the reference model in Python; "lookups" and "weight" are the counts while armed):

| shape | V | B | lookups | weight | CPU | outcome |
|---|---|---|---|---|---|---|
| **dense4**: 4 keys each reading all 4, written twice | 33 | 330,000 | 6,472 | 0 | 0.08 s | loads |
| **dense5**: the same with 5 keys (rv140) | 51 | 510,000 | 100,001 | 0 | 1.06 s | limit (lookups) |
| **dense6**: 6 keys | 73 | 730,000 | 100,001 | 0 | 1.14 s | limit (lookups) |
| **wide8**: a two-key cycle, each value reading the other 8 times | 33 | 330,000 | 133 | 0 | 0.01 s | loads |
| **ring_str16**: 16-key string ring `${?next}${?next}x` | 97 | 970,000 | 22 | 1,048,606 | 0.01 s | limit (weight) |
| **ring_str64**: 64-key string ring | 385 | 3,850,000 | 24 | 4,194,336 | 0.03 s | limit (weight) |
| **ring_arr16**: 16-key list ring `[${?next}, ${?next}]` | 97 | 970,000 | 15 | 98,271 | 0.09 s | loads |
| **ring_arr64**: 64-key list ring | 385 | 3,850,000 | 21 | 4,194,260 | 0.69 s | limit (weight) |
| **ring_obj16**: 16-key object ring `{ x = ${?next}, y = ${?next} }` | 81 | 810,000 | 47 | 851,902 | 0.01 s | limit (weight) |
| **ring_obj16_keys64**: the same with 64-byte keys (keys carry no weight) | 81 | 810,000 | 47 | 851,902 | 0.01 s | limit (weight) |
| **ring_obj16_pad1000**: ring_obj16 next to a 1,000-item list | 1,082 | 10,820,000 | 47 | 2,490,250 | 3.36 s | loads |
| **overrides3000_template1000**: 3,000 services with two `${?ENV}` overrides each + 1,000 copies of a 2,000-key template | 20,002 | 200,020,000 | 0 | 0 | 4.19 s | loads |
| **overrides3000_template1000_x_cycle**: the same + `x = ${?x}` + a real cycle written twice | 20,007 | 200,070,000 | 0 | 0 | 4.10 s | loads |
| **copy_first_k500**: `copy = ${app}` written before `app` (3,000 overrides + 500 template copies + a real cycle inside) | 12,508 | 125,080,000 | 505 | 2,010,502 | 4.44 s | loads |
| **copy_first_k1000**: the same with 1,000 copies | 14,008 | 140,080,000 | 1,005 | 4,013,002 | 6.90 s | loads |
| **cyclic_chain_n500**: `c0 = ${?c500}`, `c_i = { v = ${?c_(i-1)} }` | 1,002 | 10,020,000 | 0 | 125,250 | 0.44 s | loads |
| **cyclic_chain_n2000**: the same, 2,000 levels | 4,002 | 40,020,000 | 0 | 2,001,000 | 5.66 s | loads |
| **lookups101k_in_region**: `copy = ${app}` before an `app` with a real cycle and 101,000 `${?U_i}` | 101,005 | 1,010,050,000 | 100,001 | 0 | 0.72 s | limit (lookups) |
| **lookups101k_after_region**: the same with `copy` written after `app` | 101,005 | 1,010,050,000 | 0 | 0 | 0.69 s | loads |
| **ring_str_unresolved8**: allowUnresolved: 8-key ring `${?next}${?next}x${missing}` (round 3: a kept concatenation is flattened into the one that uses it, §8.2, so these weights moved; outcomes did not) | 65 | 650,000 | 30 | 201,300 | 0.00 s | loads |
| **ring_str_unresolved10**: the same with 10 keys | 81 | 810,000 | 35 | 1,055,183 | 0.01 s | limit (weight) |
| **ring_str_unresolved12**: 12 keys | 97 | 970,000 | 35 | 1,049,687 | 0.02 s | limit (weight) |
| **ring_str_unresolved16**: 16 keys | 129 | 1,290,000 | 36 | 1,572,865 | 0.24 s | limit (weight) |
| **ring_arr_unresolved8**: allowUnresolved: 8-key ring `[${?next}, ${?next}, ${missing}]` (a kept merge stack) | 65 | 650,000 | 35 | 63,679 | 0.00 s | loads |
| **ring_arr_unresolved12**: the same with 12 keys | 97 | 970,000 | 45 | 1,019,403 | 0.00 s | limit (weight) |
| **readers60k_home_cycle**: `HOME = ${?HOME}` + a real cycle + 60,000 restricted readers | 180,008 | 1,800,080,000 | 0 | 0 | 5.56 s | loads |

The model runs with Python's recursion limit raised, so no host depth guard applies (see "Host depth" above). Without the limits, in the same model: dense5 gives `{}` in about 3 s (Lightbend 1.4.10 had not finished after 5 minutes); dense6 runs for more than 2 minutes; ring_str16 builds the whole doubled string (170 s with the narrower region of the "Region" paragraph); ring_str64 was killed after 60 s; ring_obj16 runs for 63 s and writes 17 MB. Times are CPU seconds of the reference model in Python, not targets for the implementations; the outcomes are.

### 10.4 The size of a value [o3co, §11 J11, E25]

A short document without a cycle can describe a value no machine can hold: `a0 = [1]`, `a1 = [${a0}, ${a0}]`, `a2 = [${a1}, ${a1}]`, and so on for 40 lines. §10.3 does not see it, because no cycle breaks. The two limits below are always on, with or without a cycle break, and do not change §10.3.

| what | limit |
|---|---|
| the size of the **result** | D + W |
| what the resolve **builds** on the way | D + W + ⌊V² / 8⌋ |

**W = 5,000,000** is what substitutions may add. D is the size of the document itself, so no document is refused for what is written in it. V is the value count of §10.3.

**The result.** Its size is its written-out weight (§10.3), with one addition: each key adds ⌊bytes / 16⌋ of its text, in UTF-8 after escape decoding. Without it, one object with a 100,000-byte key could be copied more than a million times. A key shorter than 16 bytes still counts nothing. This is the one place where renaming a key can change an outcome (§11's principle): when a long key is copied so often that its text matters. This check comes last, so any other error in the document is reported instead. It is needed because values are shared while resolving: the lists above take no memory until they are written out.

**What is built.** Concatenations make new texts and lists, and those take memory at once. So the resolve keeps one sum, from its start to its end, and adds to it:
1. for each concatenation that is resolved (not a §5.2 memo hit) and joins two or more pieces, before it is joined: the weight §10.3 charges for its pieces;
2. for each concatenation kept under `allowUnresolved` (§8.2): 1 + the same weight of the pieces it keeps;
3. for each walk of a field (§3.2) that returns a kept merge stack (§8.2): 1 + the number of its entries. A restricted walk (§3.4) also returns stacks that are only not resolved yet; those count nothing, unless one of their entries is a value kept unresolved.

It is a sum and not a check of each value, because many values just under a limit are as bad as one over it: a document of 62 lines and 942 bytes, whose last 40 lines each join a 32 MB text, needed 1.4 GB in go and py v1.15.0 and 4.2 GB in rs. V² / 8 is for appending line by line: N lines of `a += x` are 3N values and build about N² / 2, which §10.2 accepts as O(N²) (`selfcat`). The room it gives grows with the document: nothing to speak of for 100 values, but 50 million units for 20,000.

**D, the size of the document.** D is counted when V is (§10.3), on the same object and by the same table, but each value counts its own weight instead of 1, and each key adds its text as above. A substitution counts 1. For `resolveWith(source)` (§8.4), D and V are those of the receiver before its substitutions are replaced, plus those of the source: the caller wrote both.

**The error.** Past either limit, the resolve fails with the error kind **ResolutionLimit**, mapped as in §10.3. The message must contain `resolved value too large`. As in §10.3, no optional substitution catches it, and it must not cut a value short, return a partial result or surface as a crash.

**Before the value is written out.** The size of a shared value is computed once per instance, and counting stops at the limit, so the check itself does not expand anything. An implementation that copies values where this model shares them has to check before it copies, but the outcome must stay the one defined above.

**Not covered:**
- **Work with a small output**, such as `dup_alias_obj` of §10.2 ([#156](https://github.com/o3co/xx.hocon/issues/156)).
- **Includes.** Each `include` puts a copy of the file's values into the document, so they count in D. A chain of files that each include the next one twice doubles D at every level.
- **Values expanded before the resolver sees them**, such as the aliases of a YAML document. That is the adapter's to limit.

**Why 5,000,000.** It has to admit large real configs and still stop before memory runs out.
- The largest shape that must load is `copy_first_k1000` (§10.3): 3,000 services and 1,000 copies of a 2,000-key template, written out twice. Its size is 4,020,005.
- Just below the limit, the v1.15.0 packages needed this much peak memory and time for the whole process, including the conversion or printing of the result (one machine, 2027-01-02):

| input of size about 4.9–5.0 M | go | rs | ts | py |
|---|---|---|---|---|
| lists, doubled 17 times | 106 MB, 0.1 s | 641 MB, 0.3 s | 168 MB, 0.1 s | 648 MB, 4.6 s |
| objects, doubled 17 times | 497 MB, 0.3 s | 964 MB, 0.6 s | 174 MB, 0.3 s | 805 MB, 4.4 s |
| a list of 1,200 strings of 15 bytes, doubled 11 times | 169 MB, 0.1 s | 654 MB, 0.4 s | 105 MB, 0.1 s | 561 MB, 1.5 s |
| one string, doubled 17 times | 83 MB, 0.0 s | 229 MB, 0.1 s | 45 MB, 0.1 s | 98 MB, 0.1 s |
| one list, concatenated with itself 17 times | 407 MB, 0.2 s | 507 MB, 0.2 s | 1,292 MB, 0.9 s | 596 MB, 3.2 s |
| `copy_first` with 1,240 copies | 1,819 MB, 1.6 s | 2,063 MB, 1.8 s | 1,451 MB, 2.3 s | 1,224 MB, 4.8 s |

Memory grows with the size, so 10,000,000 would need up to about 4 GB. A process with less memory than the table shows can still run out below the limit.

**Probes** (`limit_probes.py`, rows `size_*`). `size_at_limit` loads with exactly D + W, and `size_past_limit` is one unit more and fails. `size_many40` is the 62-line shape above at half the text length, and `size_rebuilt40` appends to one such text 40 times; both fail on what is built. `size_append4000` and `size_append_text4000` append 4,000 lines to one list and to one text; both load. For each shape below, n is the number of doublings. The model also runs each shape with n = 60, which has to fail without building the value.

| shape | last n that loads | first n that fails |
|---|---|---|
| `size_list`: `a_i = [${a_(i-1)}, ${a_(i-1)}]`, from `[1]` | 19 | 20 |
| `size_obj`: `a_i = { x = ${a_(i-1)}, y = ${a_(i-1)} }`, from `{ v = 1 }` | 19 | 20 |
| `size_text`: `a_i = ${a_(i-1)}${a_(i-1)}`, from a string of 16 bytes | 21 | 22 |
| `size_cat`: `a_i = ${a_(i-1)} ${a_(i-1)}`, from `[1]` | 21 | 22 |
| `size_wide`: as `size_list`, from a list of 2,000 numbers | 10 | 11 |
| `size_key`: as `size_list`, from an object with one key of 100,000 bytes | 8 | 9 |
| `size_kept_concat`: as `size_text`, from `x${missing}`, under `allowUnresolved` | 20 | 21 |
| `size_kept_stack`: `s_i = ${s_(i-1)}` written twice, from `[${missing}]`, under `allowUnresolved` | 20 | 21 |

## 11. Judgement calls ([o3co])

**Principle.** First, the result must not depend on key names: renaming keys while keeping the document order of the assignments must not change the outcome (E23's point). Document order itself is significant (§3.1); swapping two assignments may change the result, as E23's table shows. Within that, match Lightbend. Below, "line order" is the document order of the assignments, and "depends on key names" is what Lightbend's hash order (§3.1) makes a result do. Each call below applies it.

| id | question | decision | alternative |
|---|---|---|---|
| J1 | Lookup through a partial stack (§3.4), e.g. `b = 5` / `b = {k: ${c}}` / reader `${b.k}` | **Lightbend's peek where it gives up on a non-object entry** ("v5"; decided by the user on 2026-11-29, replacing "found"): when the key's stack collected by `child()` does not ignore fallbacks and holds an entry that is not an object, the key is not found, and the not-found is kept for that path in that view (§3.4, §5.3). So `${b.k}` above is not found, and rv117 / rv118 are Lightbend's error. A key whose collected stack holds only objects is still found [o3co] (rv119, `b = {k: {j: ${c}}}`: Lightbend errors). The full peek there lost stable agreements (A_02760, A_04235): the model's restricted result is a partial stack where Lightbend's look-back has already substituted a resolved, flagged object, so Lightbend never peeks. **Why:** the earlier "found" rested on Lightbend's not-found being key-name-dependent. Measured on the sibling gate (Lightbend with 52 renamings per document), "found" changed 782 strict and 771 au outcomes against Lightbend's peek, and Lightbend is stable on most of them: a stable Lightbend error became a value 106 times (#157; still an error under 50 further renamings, 5,300 runs), a stable Lightbend value became a strict error 13 times, and under allowUnresolved 451 documents were cycle errors where Lightbend loads (169 stable). **Scope of the change, measured** (on top of the C2 fixes): sibling gate strict 659 outcomes, stable Lightbend answers +153 −1, name-dependent +6 −1; au 653 pinned outcomes (646 outcome classes or values; the rest are kept forms), stable +239 −1, name-dependent +276 −2; #157 101 of 106 fixed. Strict value → error 114, every one onto a Lightbend answer (12 where Lightbend as written is a value, all name-dependent); error → value 15, one against a stable Lightbend error (C_04542). Fuzz 40k: strict stable +126 −3, name-dependent +45 −3; au stable +182 −8, name-dependent +45 −4. Rename sweep 0. **Accepted costs** (user, 2026-11-29): (1) a new kind of line-order dependence outside cycle breaking. Over 12 line orders per document, each key's own lines in order, it adds 75 and removes 200 order-dependent strict documents (au: adds 16, removes 194). It removes `c = 1` / `c { x += 1 }` / `c { x += 2 }` / `e = ${c.x}` (was `[2]` with `c` first and `[1, 2]` with `e` first; now an error in both, as Lightbend), and it adds `d { x = [] }` / `c += ${d}` / `c { x += 1 }` / `e = {}` / `e = ${c.x}` (`[1]` with `e` last, as Lightbend; an error with `e` first, where Lightbend gives `[1]`). The §12 order-permutation sweep counts this kind as C. (2) Stated losses: C_04542 (strict and au; Lightbend's stable cycle error, a value here: E23 rule 0's view-fresh marker, §6.1, an approved divergence that "found" masked; with rule 0's marker switched off the model gives Lightbend's exact error) and C_00467 (au; the one document where a fresh lookup at a not-found memo hit would find the key and the result is not among Lightbend's answers: unresolved where Lightbend resolves). With this rule, fuzz fzA/017225 (§8.2's pending-merge rule) keeps Lightbend's stable answer. | "Found" (the round-1 decision), rejected: it made the model differ from a stable Lightbend on the scope above. The full peek ("v4", also on all-object stacks): loses the stable agreements above. The peek without the not-found memo ("v5a"): stable +86 −23 strict, and it adds 405 au order-dependent documents. |
| J2 | Presence after the parent is memoized (§5.3), rq29 | judged on the whole raw path: rq29 is an error in every key order; `a.x.y = ${?unset}` / `b = ${?a.x.y}` omits `b` in both line orders (rv127/rv128), also with `a.x.y` set in the environment | Lightbend uses a memoized parent when it happens to be resolved first, so it falls back to the original path (rv115: `z = 1`) or reads the environment (`b = "ENV"` only while `a` hashes before `b`; with the reader named `p` it omits it). Rejected: depends on key names. |
| J3 | Look-back on a merged (synthesized) leaf (§3.5) | the leaf looks back by path, but a path mapping never makes a cycle marker fresh: zig `plus-equals-field-separator/013` gives Lightbend's `[1, 2]` (rv125/rv126), and rv079/rv080 keep Lightbend's cycle error | (v2 before 1.4.10) No view for a merged leaf: terminates, but gives `[2]` on 013. A path view that also makes markers fresh follows E23's field-history reading (`a.x = {m: 1, n: 2}` on rv080), but diverges from Lightbend and needs another termination argument. |
| J4 | `withFallback` key order at nested levels (§8.3) | receiver first at every level (an insertion-ordered map) | Lightbend orders object fields by key hash. `deferred-resolution/dr31` (receiver `o { a = [${?o.b}] }`, fallback `o { b = [${?o.a}] }`) gives `o.a = [[]]` in Lightbend and in this document. `dr32` swaps the names: Lightbend still resolves `a` first, so it keeps the nested value in the *fallback's* field, while this document keeps it in the receiver's. Lightbend's answer depends on the key names: dr31 is Lightbend-generated, dr32 is `lightbendSkip` with the receiver-first value. |
| J5 | EMPTY reached by an alias (§4.4) | aligned with Lightbend: absent for the original-path and environment lookups; in strict mode a re-entry only when nothing is found (E23-am4). **Under allowUnresolved a lookup that finds nothing there is kept by §8.2**, as any other required `Subst` that finds nothing ("j5au"; decided by the user on 2026-11-29): it stays itself, and nothing re-enters (dr57). Measured on the sibling gate (on top of the C2 fixes and §11 J1's peek): strict mode 0 outcomes change, before and after step (b); allowUnresolved 263 outcomes, stable Lightbend answers +79 −2, name-dependent +31 −6. Stated losses: i7-carries_00367 (Lightbend's stable cycle error, kept unresolved here) and i10-deep-path_00273 (Lightbend's stable NotResolved, a cycle error before and kept unresolved now; an interaction with J1's peek). Fuzz 40k (measured after the decision, not in the decision packet): strict 0; allowUnresolved 711 outcomes, stable +273 −27, name-dependent +67 −0. Of the 27 stable losses, 12 are documents where Lightbend crashes as written and its renamings agree on an error; in the other 15 a Lightbend cycle or NotResolved error becomes a TypeError here (8: the kept `Subst` then meets a list or an object in a concatenation, which §8.2 still rejects) or a kept unresolved document (7). | Treat it as a cycle at once (no environment lookup): differs from Lightbend whenever an environment variable named like the field is set. Treat it as fully absent in both modes (an undefined path, "j5"): Lightbend-exact, but then E23 rule 1 cannot break such a cycle in step (b), which contradicts E23 rule 0 ("it does not count as an absent field"); after step (b) it would turn 45 strict values into errors (15 where Lightbend as written gives a value, 2 stable). Keep the re-entry in both modes (the rule before 2026-11-29): under allowUnresolved it gave cycle errors where Lightbend loads (108 #161 documents on the 14eec40 baseline). Checked on the 248-case window corpus: the strict rule changes no result except the env-set case (now Lightbend's `b = "bar"`). |
| J6 | Limits after a cycle break (§10.3) | L = 100,000 lookups and B = 10,000 × V weight units, counted only in the region of an optional cycle break (from the break to the end of the outermost substitution frame; a self re-entry arms nothing); B has no cap; the error ResolutionLimit | Lightbend has no bound: it had not finished dense5 after 5 minutes, and it runs out of memory on a doubling string ring. The 1.14.x guards (py#68, go#218, rs#199, ts#241) arm for the whole resolve on the first cut and cap B at 2,000,000: one harmless break limits everything after it, and `copy_first_k500` fails. A region that ends with the frame the cycle re-entered loses the bound on rings. An uncapped B lets a ring next to a large document build an output that grows with the document (go.hocon#227's class), up to the limit of §10.4. Object keys carry no weight, so renaming keys keeps the outcome (the principle above). |
| J7 | Lookup through a kept stack under allowUnresolved (§3.4, §5.3, §8.2), o3co/xx.hocon#146 | the entries are walked from the top and the key is judged on its stack as the restriction leaves it (**raw** at the path's last segment): found once that stack ignores fallbacks, NotResolved if the walk reaches the kept unresolved value first, for every key name (dr36–dr48; the principle above). Document order is significant (§3.1, E23 document order): where the lookup is part of a cycle, the line order decides where the cycle breaks and so whether the walk runs (J9, dr50–dr52). A path through a kept stack is looked up again from the root with no full result answering (§5.3). | Lightbend's peek (ConfigDelayedMergeObject.attemptPeekWithPartialResolve, :246-325) is the same walk up to the kept value, on whatever value it holds at that moment. (Where an unresolved list or a resolved non-object comes first, Lightbend answers "not found", and so does this document when the key's collected stack holds a non-object entry; it answers "found" only for an all-object stack, §11 J1.) It does not depend on key names on `x = ${?unset}`, on a missing `x` and on `x = {m = 1}` (NotResolved), and on `x = 1` (`1`); this document gives the same. On `a = {x = ${r}}` / `r = 5` it depends on key names: `5` when `a` is resolved before the reader (dr42's names), NotResolved when the reader is resolved first (dr41); the same through `a = ${t}` (dr43) and through a nested copy (dr44). (A) Judge the key on its resolved value: `5` for every key name, Lightbend's other answer. Neither A nor the rule taken depends on key names; the tie-break is J2's precedent: presence is judged on the raw value, so deciding it resolves nothing, meets no cycle and is charged nothing under §10.3. (B) Raw presence as J1 judged it before 2026-11-29 (found when an object entry has the key, otherwise §7.2): independent of key names, but it rejects the NotResolved Lightbend gives for every key name. Before #146 the model walked as in B but let a memoized result answer first, so `${?c.x}` through `c = ${a}` read the environment or was omitted depending on line order. |
| J8 | Marker identity of a reference that §5.5 creates (§6.1, §10.1) | (its origin, its path). The origin is the document `Subst` at the root of the chain, and it is the same marker however often §5.5 creates the reference. This restores §10.1's termination guarantee. **Cost:** the bound can give a cycle error or MISSING where Lightbend returns a value. Example: `p = ${?d.k}` / `d = {k = [1]} ${?p}` / `d { k = ${?ENV_K} }` / `d = ${d}` is a cycle error here, while Lightbend gives `{d: {k: [1]}, p: [1]}` (rv154; rv155 is the optional form and leaves `p` out). Our lazy look-back cannot replace nodes in place as Lightbend does, so it rebuilds the object and creates the same reference again. #149 tracks Lightbend parity (post-window). **Approval note:** J8 was approved as changing no value against Lightbend; the round-3 review narrowed that. It holds on rv150–rv153, the corpus and the other fixtures. In 234 targeted documents that exercise created references, 33 recurse without bound under instance marking, and on 8 of them J8 differs from Lightbend's value. The released 1.14.x silently drops these values today: py v1.14.3 gives `{"d": {}}` on both repros. | Mark by instance, as Lightbend does (`ResolveContext.cycleMarkers` is an identity set). Lightbend avoids the fresh-instance chain because its look-back replaces the node in the partly resolved tree. Our look-back is a lazy overlay with path mappings, which §10.2 requires, so a merged-leaf look-back (J3) rebuilds the object and creates a new reference every round. Marked by instance, that recursed without bound in the model, py and ts (rv150, rv152, rv153; fuzz fzA/013446). Marking by the view as well does not help, because the path mappings grow every round. Resolving the replaced child stack on a self re-entry fixes the required cases but not the optional ones, and it was not taken. Under `allowUnresolved`, fzN/707118 becomes a cycle error where an instance-marked resolver found a value; Lightbend leaves its references unresolved. |
| J9 | A cycle through a kept stack under allowUnresolved (§3.1, §4.4, §8.2), py.hocon#79: `b = {y = ${a.y}} ${U}` / `b.y = 1` / `a = ${U} ${?b.x}` | document order decides where the cycle breaks (§3.1, E23 document order), never key names. With `b` written first, resolving `b` reaches `a`, whose `${?b.x}` re-enters `b` (§6.2 case (b), §4.4) and is dropped: the document loads with `a` and `b` kept (dr50). With `a` written first, `${?b.x}` walks the kept stack `b` (J7) and reaches the kept concatenation: NotResolved (dr51). Renaming the keys (b → q, a → c) changes neither (dr52). | **Divergence from Lightbend 1.4.10**, which is order-stable here (the same answer in both line orders) but key-name-dependent: "${a.y} was part of a cycle" as written, in both line orders; NotResolved q.x with b → q, a → c, in both (dr52 is Lightbend-generated and agrees). We choose key-name independence (the principle above). Lightbend also reports the first error in its own hash order (§3.1). (a) Refuse to reuse a §5.2 concatenation memo computed in a look-back view where a case-(b) break gave MISSING: it makes these two orders agree, but rq37 then gives `b = "foofoo"` (E23-am2). (b) The same refusal under `allowUnresolved` only: no corpus or fixture changes, 81 fuzz documents change, and line order still matters elsewhere. Neither removes the dependence on document order, which E23 makes significant. |
| J10 | A document list returned raw under a restriction (§3.4) and met twice in one fold (§10.2 item 9, §3.5) | it is folded once, also when it holds a substitution, in both modes: such a list is inert (§10.2 item 9). Once resolved under `allowUnresolved`, a list that keeps an unresolved item is not inert and is kept per copy, as in Lightbend (dr53's `c.y.x`). The copy count decides whether a field is a merged leaf or a document slot (§3.5), so this changes more than the kept form: strict values, strict error categories, and resolvedness under `allowUnresolved`. `d = ${a.x}` / `c.y.x = [${?a.x}]` / `a = ${c.y}` / `c = ${?c}` / `a.x = {y = 1}` gives `c.y.x = [{y: 1}]` (rv163; Lightbend `[]`); with `d = ${a}` it gives `[]` (rv164, Lightbend agrees); rv165 is Lightbend's error category where folding both copies gave a cycle error; in dr53 (allowUnresolved) `a.x` is resolved where Lightbend leaves it unresolved, which the runner's string-getter probe does not see (TypeError on an object either way), so dr53 is Lightbend-generated and `limit_probes.py` row `j10_document_list_folded_once` pins the copy count through the kept form's weight (11). **Scope, measured:** none of the 40k fuzz and none of the `ts249` sibling family. In a 60,020-document search around the shape (a scratch search, not reproducible from the repository; the `j10-document-list` family below is), 2,373 strict outcomes differ from the round-2 model; on those, this document agrees with Lightbend on 2,223 and round-2 on 137 (neither: 13). Sibling family `j10-document-list` (1,004): 162 strict and 278 allowUnresolved outcomes differ from round-2; strict agreement with Lightbend 804 (round-2 728). **Strict flags against Lightbend:** of the 150 search documents where this document differs from Lightbend (on 54 of them Lightbend's own answer depends on key names), a Lightbend value becomes an error 0 times, a Lightbend error becomes a value 14 times, and the error category changes once; in the family, value → error 9 (round-2 22), error → value 14 (round-2 11). **Approved by the user at this scope on 2026-11-29** (#67 window); the structural identity of §3.5 that would remove the dependence on the copy count is #154, post-window. | Lightbend 1.4.10 never deduplicates: it keeps both copies (weight 17 on the probe), and it is itself exponential on a chain of such aliases: in strict mode when its hash order resolves the reader first (with a reader named `zz`, `list_alias_chain` takes 0.99 s at n = 24, 4.86 s at 26, over 10 s at 28; with the probe's `z` it is instant), and under allowUnresolved with `t0 = [${m}]` for every name tried (0.23 s, 0.53 s, 1.57 s at n = 16, 18, 20; 37 s at 24). Folding both copies, as the round-2 model does, breaks §10.2's bound in strict mode too (9.9 s at n = 16, 162 s at 18). Skipping only resolved lists under allowUnresolved: 0.83 s at n = 12, 11.8 s at n = 14. A cut at a list returned unresolved under a restriction (identity-free and within the bound) agrees with Lightbend on 55,088 of the 60,020 strict outcomes (this document 54,975), but on the 40k fuzz it turns Lightbend's value into a WrongType (fz/002970): rejected. The structural fix of §3.5 is #154 (post-window). |
| J11 | The size of a value (§10.4) | always on: the result may be at most D + W, the document's own size plus W = 5,000,000, in the written-out weight of §10.3 with the text of long keys, and concatenations may build at most D + W + V² / 8; the error ResolutionLimit ([#156](https://github.com/o3co/xx.hocon/issues/156), the size rule, key text, `resolveWith` and no option decided by the user on 2027-01-02) | Lightbend has no bound and runs until memory is gone. The larger of D and W, instead of their sum: a document larger than W could then not add a single reference. A cap on the number of objects and lists (ts, 5,000,000): scalars, text and keys get past it. W = 10,000,000: up to about 4 GB. Keys count nothing, as in §10.3: one long key gets past it. A check of each built value on its own instead of their sum: 40 values just under the limit get past it. |

## 12. Acceptance

The fixtures that pin this document:

- **`testdata/hocon/resolution-model/` (`rv001`–`rv173`)** has 173 o3co cases. See [fixture-conventions.md "Resolution-model fixtures"](fixture-conventions.md#resolution-model-fixtures).
  - 154 are Lightbend-aligned (1.4.10): 123 json and 31 `.error`. rv132–rv138 pin the merged-leaf alias of §3.4, and rv150–rv153 the marker of a created reference (§6.1). All but rv151, which guards the reader-last order, recursed without bound before. rv156–rv158 pin object concatenations joined while parsing (§10.2 item 8). rv159–rv162 pin that §10.2 items 8–10 change no outcome: rv159 and rv160 an object folded under itself whose field holds a look-back (item 9), rv161 a multi-entry restricted result (item 10), rv162 an in-place write after a parse-time "resolved" answer (item 8). rv164 and rv165 are J10's shape where Lightbend agrees; rv165 pins an error category (ResolveError, where folding both copies gave a cycle error), which only the sibling gate's `j10-document-list` seeds check until `.error` runners compare categories (#153). rv117 and rv118 are §11 J1's Lightbend peek (o3co-J1 "found" until 2026-11-29), and rv169 its not-found kept per (path, view). rv166–rv168 pin fixes of the C2 root-cause round (#67): rv166 and rv167 a raw restricted leaf that carries the look-back view's mappings below it (§3.4, #158), with the reader first and last; rv168 an EMPTY-mapped key absent from a restricted result (§4.3). rv139, rv141, rv143–rv146 and rv148 load under the limits of §10.3, and rv171 under §10.4's, which it meets exactly.
  - 19 are E23 / o3co. Each has an `.expectation.md` and a model-written expected file:
    - `e23-order`: rv113, rv120;
    - `e23-cycle-break`: rv121 (E23 rule 1 drops the optional `${?b}` further out than the required closing `${a.y}`, §6.3);
    - `e23-view-reentry`: rv114, rv116, rv131;
    - `o3co-J1`: rv119 (the key's collected stack holds only objects, so it is found);
    - `o3co-J2`: rv115, rv122 (rv123 is its key-renamed variant, where Lightbend agrees);
    - `o3co-limit` (§10.3): rv140 (the lookup limit), rv142 and rv147 (the weight limit; with rv141 and rv146 they pin the value count `V`), rv149 (with rv148 it pins weighing after escape decoding);
    - `o3co-limit` (§10.4): rv170 (a list doubled 40 times), rv172 (what is built, one unit past the limit; with rv171 it pins W, D and V² / 8), rv173 (the result, one unit past the limit);
    - `o3co-J8`: rv154 (a cycle error) and rv155 (`p` absent), where Lightbend returns a value: J8's cost, tracked by #149. rv155 also pins §6.3's self re-entry: the created `${?d.k}` is answered by rule 0 through a merged leaf, meets its own marker, and is caught by its own frame;
    - `o3co-J10`: rv163 (`c.y.x = [{y: 1}]` where Lightbend gives `[]`).
- **`generate/reference-model/limit_probes.py`** checks the §10.3 shapes too large or too slow for a fixture (§10.3 table), and six kept-form weights a scenario does not see: `kept_duplicate_object` (24, §10.2 item 9), `kept_guard_after_kept_value` (26) and `kept_guard_overlay_field` (37) (item 9's "already met", in a walk and in a field fold), `j10_document_list_folded_once` (11, J10), `kept_reference_carries` (5, §8.2: a substitution whose target is a kept stack that carries ignored fallbacks stays itself) and `kept_shadow_skip` (24, §3.2 W2 over a kept stack).
- **`testdata/hocon/deferred-resolution/` dr31 / dr32** pin J4.
- **`testdata/hocon/deferred-resolution/` dr33–dr35** pin the resolved-Config rule of §8.3 (ignoresFallbacks and quotedness kept). All three are Lightbend-generated.
- **`testdata/hocon/deferred-resolution/` dr49** pins the §8.2 kept-concatenation rule: an unresolved object next to a list is a WrongType error under `allowUnresolved` (Lightbend-generated).
- **`testdata/hocon/deferred-resolution/` dr36–dr48** pin J7 and the NotResolved of §8.2, with the reader resolved first and last once each. dr36–dr41, dr45, dr46 and dr48 are Lightbend-generated. dr42 (`${r}`, the reader resolved last), dr43 (the same through `a = ${t}`), dr44 (through a nested copy `d = {c = ${a}}`) and dr47 (`x = ${s}`, `s = [${r}]`) are `lightbendSkip`, each with an `o3co-J7` `.expectation.md`; `make generate-model-check` checks that the reference model gives their outcome.
- **`testdata/hocon/deferred-resolution/` dr50–dr52** pin J9: py.hocon#79's document in both line orders (dr50 loads with `a` and `b` kept, dr51 is NotResolved), each `lightbendSkip` with an `e23-order` `.expectation.md` checked by `make generate-model-check`, and dr51 with the keys renamed (dr52, Lightbend-generated: the same NotResolved).
- **`testdata/hocon/deferred-resolution/` dr73–dr84** pin §8.4. They are Lightbend-generated, but for dr78, dr79, dr83 and dr84, where Lightbend throws BugOrBroken.
- **`testdata/hocon/deferred-resolution/` dr53** is J10's shape under `allowUnresolved`, Lightbend-generated: what a scenario checks agrees with Lightbend, and the copy count J10 decides is pinned by the `limit_probes.py` weight above.
- **`testdata/hocon/deferred-resolution/` dr54–dr56** pin the kept-stack rules of the C2 round under `allowUnresolved`, Lightbend-generated: dr54 a substitution whose target is a kept stack that carries ignored fallbacks stays itself, dr55 such a merge that does not carry them, with an object on top, next to a list is NotResolved (§8.2, one rule), and dr56 the W2 skip over a kept stack (§3.2); dr58–dr61 that the pending-merge rule's joins are checked left to right (§1.3: whitespace dropped, the first failing join reported, an object merged into the pending merge).
- **`testdata/hocon/deferred-resolution/` dr57** pins §11 J5 under `allowUnresolved` (Lightbend-generated): rv095's alias that reaches EMPTY and finds nothing stays unresolved (§4.4, §8.2).
- **The sibling gate** (`generate/reference-model/sibling_gate.py`, run by `make generate-model-check` through `make sibling-gate`, with `make limit-probes-quick`) resolves 11,075 generated documents in strict mode and under `allowUnresolved` and fails unless every outcome equals the one pinned in `sibling-gate.json`: 5,000 mutations of rv159–rv162 and `kept_duplicate_object` (`ts249`), a family of about 500 per §10.2 item 1–10, 1,004 around the document-list shape of item 9 (`j10-document-list`), and 50 duplicated-per-level alias chains (`dup-per-level`). `sibling-gate.json` records, per family, how the pin compares with the round-2 model and Lightbend 1.4.10. The gate checks outcomes, not growth; `perf_probes.py` checks growth.
- **zig-hocon conformance rows**, which arrive with the suite vendoring (#132), referenced by ID. Rows where Lightbend 1.4.10 differs from the suite are marked †.

| expectation | rows |
| --- | --- |
| Lightbend's value | `include-substitution/010`, `015`; `self-referential-examples/003`, `031`, `033`, `034`, `037`, `038`, `041`, `047`, `048`, `049`, `054`, `061`, `062`; `duplicate-keys-and-object-merging/010`, `011`, `012`, `013`, `016`, `020`, `029`; `array-and-object-concatenation/023`; `include-merging/012`, `013`, `015`; `plus-equals-field-separator/013`, `015` (parse error), `022`, `023`; `self-referential-substitutions/007` |
| Lightbend's error, where the suite expects a value † | `self-referential-examples/030` (`top = ${x} { n = 2, seen = ${top.n} }`: a re-entry with no optional; the suite expects `2`; also rv011 / rv067); `self-referential-examples/051` and `067` (text after a list or object is an error, §1.3, and the entry below the object winner is evaluated, E16); `duplicate-keys-and-object-merging/015` (the receiver's earlier value is evaluated once merged, §5.5) |
| E23 (rule 2) | `self-referential-examples/063` → `{d: []}` |
| E23 (rule 1), the values in §6.3's table | `plus-equals-field-separator/024`, `025`, `026`, `027`; `self-referential-examples/039`, `045`, `046`, `057`, `064`, `065`, `066` |

Rules for the implementations:
- Every case must give its expected value in all four implementations.
- Every existing test that does not pin a known-wrong value stays green. Tests that pin a known-wrong value are re-pinned, citing the issue (for example ts `s13a12-prefix-self-ref.test.ts:161`, py `test_s13a12` L133 / L229).
- Today's prior / reset-key / fold code is replaced by §2–§3 and must not remain as a second path.
- The perf probes of §10.2 stay within their bounds.

The reference model was checked against Lightbend **1.4.10** on a 295-case window corpus: these fixtures (except rv122–rv124, which `make generate-model-check` and their Lightbend expected files cover), the zig rows above, `stack-override`, `resolve-memo`, `subst-removed-target`, `include-optional-prior`, and key-renamed variants.
- 264 cases agree with Lightbend.
- The other 31 are classified: `e23-order` 5, `e23-view-reentry` 6, `e23-memo` 2, `e23-cycle-break` 11 (E23 rule 1: rv121 and its file-order twin, 024, 025, 065, 066, and the key-renamed 024, 039, 045, 046, 065), Lightbend artefacts (J1, J2) 4, `o3co-J8` 2 (rv154, rv155: J8's cost, #149), and `o3co-J10` 1 (rv163).
- None is unclassified. The per-case list is [`generate/reference-model/window-corpus.json`](../generate/reference-model/window-corpus.json).

**The fuzz corpus is not enough: the sibling set is part of the gate.** Before the fix, round 3's §10.2 items 8–10 changed 799 strict and 1,167 `allowUnresolved` outcomes of the `ts249` family, and outcomes in other families too (item 3: 0 / 1, item 5: 1 / 1, item 8: 2 / 6, item 9: 40 / 111, item 10: 41 / 41, `j10-document-list`: 1 / 220; measured against the pins before the §8.2 re-pin of `REPINS`; against today's pins the same model gives `ts249` 799 / 1,268, item 9 40 / 127, item 5 1 / 186, `j10-document-list` 1 / 223, item 10 41 / 42, item 8 2 / 7, item 7 0 / 3, item 2 0 / 2, item 3 0 / 1, item 6 0 / 1, and no other differences), against none of the 40,000 fuzz documents. The fuzz never builds an object folded under itself whose field holds a look-back, a multi-entry restricted result read again, or a parse-time answer followed by an in-place write. Only a mutation search around ts#249's repros found them. These counts are reproducible: `sibling_gate.py --compare MODEL.py` counts, per family, the outcomes a model file gives differently from the pin (here the model at f186b42; the round-2 model differs in strict mode only in `j10-document-list` (162), and under `allowUnresolved` in `i6-overlay-keys` (12 kept forms), `j10-document-list` (279) and the §8.2 re-pin (`ts249` 106, item 5 185, item 9 17, others 8: item 7 3, item 2 2, items 6, 8 and 10 1 each)). So every implementation runs the sibling set too: `sibling_gate.py --dump DIR` writes each document with its expected outcome, per mode: whether it is a value or an error, an error's category, the strict value as JSON, and under `allowUnresolved` whether the result is resolved, the getter result at every path (as the scenario runners probe), the kept form and its §10.3 written-out weight. Every field present must match; none is an alternative to another. The kept form's encoding: a scalar is itself; a list is its items; an object maps each key to its value, or to `{"$stack": [entries, top first]}` when the field keeps several entries; a merge stack kept as a value of its own (a list item, a concatenation piece, a field's one entry) is `{"$merge": [entries, top first]}`; a substitution kept unresolved is `{"$subst": "${a.b}"}`; a kept concatenation is `{"$concat": [pieces]}`; a key that itself starts with `$` is written with one more `$`. The `allowUnresolved` fields are the reference model's expectations: they are not compared with Lightbend (its kept forms differ by design; on 1,129 of the 11,075 documents its outcome kind differs, and on 18 it crashes), as `sibling-gate.json` notes per family; `lbStatus` labels each of them. The pinned `allowUnresolved` digests are of the reference model's own kept form, which the implementations do not share. And a complexity change (§10.2) must change none of its outcomes. A change that does move one updates `sibling-gate.json` in the same PR and says why.

**lbStatus: how each pinned outcome relates to Lightbend.** The sibling gate pins the reference model's outcomes; they are the regression gate, and every implementation must match them on every document. `generate/reference-model/sibling_lbstatus.py` also labels each document and mode with what Lightbend 1.4.10 does there, and `sibling_gate.py --dump` writes the labels into each `.expected.json` as a top-level `lbStatus` object, next to (not inside) the two outcome objects:

```json
{
  "strict":          {"outcome": "value", "value": {...}}  or  {"outcome": "error", "category": "..."},
  "allowUnresolved": {"outcome": "value", "isResolved": true|false, "getters": {...}, "keptForm": {...}, "keptWeight": N}
                     or  {"outcome": "error", "category": "..."},
  "lbStatus":        {"strict": "<label>", "allowUnresolved": "<label>"}
}
```

`lbStatus` is metadata and is never compared: every field of `strict` and `allowUnresolved` must match, **whatever the document's lbStatus**. Lightbend is *stable* on a document when all its variants of the document give one outcome (crashes and timeouts aside). Otherwise it is *unstable*: its answer depends on key names. The variants are 40 random renamings of every name, and each name renamed alone to `aa` and to `zz`. A label is assigned by the first of these that applies:
- `agrees`: Lightbend is stable, and the values agree. In strict mode, the same value; under `allowUnresolved`, the same kind (resolved or unresolved), and, when both resolve, the same value. For an error, both error with the same category. An unresolved result is not compared further, because Lightbend's kept forms differ by design.
- `agrees-except-category:#153`: Lightbend is stable, and both error, one with a cycle, an unresolved substitution or NotResolved, and the other with another of these three. These are the categories Lightbend does not reliably tell apart. Any other pair of categories is a real difference.
- `explained:<rule>`: the model's outcome differs from Lightbend's for the document as written, and rerunning the model with that rule switched off (for J1, its [o3co] all-object exception together with a full result answering a restricted request; for E23-r2+r0, both E23 rules) gives Lightbend's outcome. Only such a rule-off rerun attributes a difference to a rule, whether Lightbend is stable or not. The rules tried are listed in `ATTRIBUTIONS` in `sibling_lbstatus.py`, in this order, each a variant in `sibling_variants.py` (counted text replacements of the model's source), and the first that reproduces Lightbend gives the label: `explained:J10` (a document list is not inert), `explained:J1` (Lightbend's full peek, and no full result answering a restricted request), `explained:J5` (EMPTY reached by an alias is undefined in both modes), `explained:E23-r2` (a cycle break is not remembered), `explained:E23-r0` (cycle markers ignore the view), `explained:J3` (a path mapping makes a marker fresh), `explained:E23-r2+r0` (both E23 rules off) and `explained:E23-r1` (Lightbend's innermost-reference rule instead of E23 rule 1, §6.3). An `explained` outcome can still be one of Lightbend's answers when Lightbend is unstable: the label says only that the rule-off rerun reproduces Lightbend's answer for the document as written. J8 is not attributed this way. With the created-reference marker switched off, the model re-enters without bound on J8's own shapes (rv150–rv153), and it changes no sibling outcome, so such a rerun could never explain one.
- `lb-unstable:in-set`: Lightbend is unstable, the model's outcome is one of its answers, and no rule attribution applies. This is consistent with Lightbend. It claims nothing about which rule picks that answer: whether E23's rules pick it is what #163 samples.
- `no-oracle:lb-crash`: Lightbend does not finish with a result or a `ConfigException`. It throws `ConfigException.BugOrBroken`, or a Throwable that is not a `ConfigException` (a `StackOverflowError`, for example).
- `no-oracle:lb-timeout`: Lightbend runs longer than 10 s. No document has this label today.
- `no-oracle:lb-name-dependent`: Lightbend is unstable, at least one of its answers is in the model's class, the model's outcome is none of its answers, and no rule attribution applies. The classes are: it loads, a soft error (the three categories above), or one other category. #163 samples these too. When every Lightbend answer is in another class than the model's, the difference is real whatever the names, and the document is `unexplained` unless a rule attribution applies. `lb-unstable:in-set` and this label do not overlap: the model's outcome is either among Lightbend's answers or not.
- `unexplained:#NNN`: none of the above. **Such an outcome is not contract:** the pin may move in that issue's fix, and the move is tracked there; until then implementations match it like any other pin (#157–#162, #165, the root-cause round of #67). `sibling-lbstatus.json` lists each group's documents per mode under `groups`, with the group's issue.

The labels are reproducible. `make sibling-lightbend` (needs a JVM) runs Lightbend on every document and its variants, through `generate/src/main/java/SiblingLightbend.java`, stores the outcomes in `sibling-lightbend.json`, with the digest of each document's text as Lightbend ran it, and writes `sibling-lbstatus.json` and the table below. The attributions rerun the model with a rule switched off, as above. `make sibling-lbstatus-check` (not part of `make generate-model-check`; on request only, as it needs more than 2 GB, see generate/reference-model/README.md) rebuilds `sibling-lbstatus.json` and this table from the committed Lightbend outcomes and the current model, and fails unless both are byte for byte as committed. A few attribution reruns are not run, by name (`SKIPPED_ATTRIBUTIONS`: four `noJ3` runs, both modes of two `j10-document-list` documents, whose memory no step cap bounds). A rerun that cannot finish within the check's bounds is not an explanation, as a capped run is not, so a skipped rerun counts as not explaining. The label stays the same unless it was `explained:` by that very rule: `label()` returns at the first variant, in `ATTRIBUTIONS` order, that reproduces Lightbend, so an earlier rule's `explained:` returns before the skipped rerun, a later rule's needs the skipped variant not to explain, and every other label needs no variant to explain. The check fails a skip whose committed label is `explained:` by its own variant. It also fails when the committed Lightbend outcomes do not cover exactly the gate's documents, or were collected from other document texts.

<!-- lbstatus-table: generated by sibling_lbstatus.py --write -->
| label | strict | allowUnresolved |
|---|---|---|
| agrees | 8,355 | 8,243 |
| agrees-except-category:#153 | 151 | 6 |
| explained:J10 | 40 | 40 |
| explained:J1 | 18 | 17 |
| explained:J5 | 41 | 0 |
| explained:E23-r2 | 101 | 104 |
| explained:E23-r0 | 43 | 68 |
| explained:J3 | 28 | 25 |
| explained:E23-r2+r0 | 1 | 1 |
| explained:E23-r1 | 201 | 210 |
| lb-unstable:in-set | 1,980 | 2,225 |
| no-oracle:lb-crash | 15 | 18 |
| no-oracle:lb-name-dependent | 76 | 98 |
| unexplained | 25 (#158: 4, #159: 14, #160: 7) | 20 (#158: 4, #161: 1, #162: 15) |
<!-- /lbstatus-table -->

**The parity gate.** For each pinned document (a fixture, a corpus case, a fuzz document), the outcome must be the same in all four implementations: the value, or, when the document errors, the error's category (§0). §3.1 fixes the visit order, so when several fields fail, every implementation must report the same first error, and the gate compares its category exactly. Today's tooling is weaker: a conformance runner of a `.error` fixture checks only that the document errors (fixture-conventions.md), and `DifferentialDriver` / `FuzzRunner` count any two errors as agreeing. Deferred-resolution scenarios compare `errorCategory`. Comparing the category in the `.error` fixtures and the differential harness is a follow-up (#153); until then, the round-3 gate compared categories with a harness around the reference model that is not in the repository.

**The order-permutation sweep.** A separate check permutes the lines of each sweep document while keeping each key's own lines in order, and compares the result with the document's. Renaming keys must change nothing. A permutation may change the result, because document order is significant (§3.1, E23 document order), but only in one of three ways, each found mechanically:
- **A. A cycle broken in visit order.** Resolving the root fields in visit order on one resolver gives a field a different result from resolving that field alone, and a re-entry (§6.2) happened before that point: the field visited first started the cycle, and its break was reused.
- **B. The first error reported.** Both orders error, every root field resolved alone gives the same result in both orders, and no state is carried between fields: only which field's error is reported first differs (§3.1).
- **C. A path that Lightbend's peek gave up on** (§3.4, §11 J1, accepted 2026-11-29). A lookup through a partial stack is not found while the key's collected stack holds a non-object entry, and that not-found is kept for the path in its view, so whether a reader runs before or after the value it reads is resolved can decide whether the path is found, as in Lightbend. Found mechanically: the model with J1's peek switched off gives the same result in both orders.

The round-3 counts below predate C. Any other change, in particular state carried between fields with no re-entry before it, is a memo artifact and fails the sweep. "Both orders error" (B) is a rule of this sweep only. It does not loosen the parity gate: for any single document, every implementation must report the same first error. On 2,000 fuzz documents (round 3), renaming keys changed nothing in either mode. Permuting lines changed 125 documents in parse mode (A 50, B 75) and 67 under `allowUnresolved` (A 26, B 41), with no memo artifact. The sweep and its 2,000 documents are not in the repository. Six of the parse-mode B cases have no re-entry at all: fzA/010512, fzA/010538, fzA/010836, fzB/030179, fzB/030365, fzB/030748.

## 13. E23 amendments

1. **E23-am1** (in E23, xx.hocon#138). A rule-1 drop is remembered only when the cycle closed on a substitution that is still being resolved. Reaching EMPTY is not remembered, and neither is an undefined lookup (§5.1, §6.3). Without it, 061/062 (#126) lose `a`.
2. **E23-am2** (in E23, xx.hocon#138). Rule 2 applies to every substitution and to every concatenation containing one (§5.2). Without it, rq37 gives `b = "foofoo"`.
3. **E23-am3** (in E23, xx.hocon#138). The own-path environment exception applies only to the bottom entry of a field with several assignments. A single `a = ${a}` is a cycle (Lightbend errors even with `a` set); a single `a = ${?a}` is missing (§4.4).
4. **E23-am4** (proposed, from J5). When a field with nothing to look back at is reached by any other substitution, it is first looked up as absent (original path, then environment), as Lightbend does. Only if nothing is found is it a cycle under rule 1. This narrows rule 0's "It does not count as an absent field" to that last case (§4.4).
