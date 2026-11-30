# model-corpora/sibling-set/: the reference model's sibling set, published for the implementations

**Generated, never edited.** `generate/reference-model/publish_corpora.py` writes these files from the pinned
seeds of generate/reference-model/sibling_gate.py (docs/resolution-model.md §12); `make corpora-check` (also part of `make generate-model-check`) fails if any line differs
from what it generates. It lives outside `testdata/hocon/` so that no existing `.conf` group runner reads it;
an implementation fetches `testdata/model-corpora/` and runs it with a runner of its own. The documents are the gate's own; the expected outcomes are the reference model's.

## Files

- `<family>.jsonl`: one JSON object per line, one document per line (13 families: ts249 (5,000 mutations of ts#249's repros), one per §10.2 item 1-10 (i1-... to i10-...), j10-document-list, dup-per-level).
- `excluded.json`: the records not published (name, family, bytes).

## Record

```
{"name": ..., "family": ..., "document": "<HOCON text>", "lbStatus": {...}, "strict": {...}, "allowUnresolved": {...}}
```

Keys keep the model's order: the order of a value's keys is an outcome (docs/resolution-model.md §8.3), so read
the JSON with an order-preserving parser. Each record also carries `lbStatus` ({"strict": label, "allowUnresolved": label}, sibling_lbstatus.py): what Lightbend 1.4.10 does there. It is metadata and **never compared**: an implementation matches every outcome field whatever the label.

## What a runner must compare

Resolve `document` as a single file with the system environment off, once in strict mode and once with
`allowUnresolved`, and compare with that mode's object. Every field present must match ("and", never "or"):

- `outcome`: `"value"` or `"error"`.
- `category` (error): the error category of docs/resolution-model.md §0 (`parse`, `ResolveError`,
  `CycleError`, `NotResolved`, `TypeError`, `ResolutionLimit`).
- `value` (strict value): the resolved document as JSON, keys in order.
- `isResolved` (allowUnresolved value): whether the result is resolved.
- `getters` (allowUnresolved value): for each dotted path, what the string-getter probe gives
  (docs/fixture-conventions.md "Getter assertions"): `{"value": v}`, `{"error": "TypeError" | "NotResolved"}`
  or `{"missing": true}`.
- `keptForm` (allowUnresolved value): the kept form, entry by entry:
  - an object field that keeps several entries is `{"$stack": [top first]}`;
  - a merge stack kept as a value of its own (a list item, a concatenation piece, a field's one entry) is
    `{"$merge": [top first]}`;
  - a substitution kept unresolved is `{"$subst": "${a.b}"}`, a kept concatenation `{"$concat": [pieces]}`;
  - a key that starts with `$` is written with one more `$`.
- `keptWeight` (allowUnresolved value): its written-out weight (docs/resolution-model.md §10.3), which follows
  from `keptForm`: a scalar 1 + ⌊UTF-8 bytes of its source text / 16⌋ (a string's decoded characters; a number, boolean or null as written); a list 1 + its items; an object 1 + its fields
  (a field's `$stack` adds only its entries); `$merge` and `$concat` 1 + their entries or pieces; `$subst` 1.
  Not visible in `keptForm`: an object a substitution returned (§5.5) weighs what the object it wraps
  weighs (the model's rule; its §10.3 wording is a separate docs PR), so where §5.5 replaced a child by a reference, `keptWeight` counts the child's original entries,
  not the `$subst` that `keptForm` shows (35 published records).

The exact definitions are `plain()`, `canonical()` and `getter()` in generate/reference-model/sibling_gate.py.

## Exclusions (theory)

A record whose JSON line is longer than 16 KiB is not published. Theoretically those records are the accepted
exponential kept-value class (docs/resolution-model.md §10.2 item 9, xx#156: a non-inert value folded again
at every level of a duplicate-join ring), whose size grows without bound with the ring. They are listed in
`excluded.json`; the gate keeps all of them.
