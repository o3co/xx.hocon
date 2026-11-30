# sibling-set/: the reference model's sibling set, published for the implementations

**Generated, never edited.** `generate/reference-model/publish_corpora.py` writes these files from the pinned
seeds of generate/reference-model/sibling_gate.py (docs/resolution-model.md §12); `make corpora-check` (also part of `make generate-model-check`) fails if any line differs
from what it generates. The documents are the gate's own; the expected outcomes are the reference model's.

## Files

- `<family>.jsonl`: one JSON object per line, one document per line (13 families: ts249 (5,000 mutations of ts#249's repros), one per §10.2 item 1-10 (i1-... to i10-...), j10-document-list, dup-per-level).
- `excluded.json`: the records not published (name, family, bytes).

## Record

```
{"name": ..., "family": ..., "document": "<HOCON text>", ["lbStatus": {...},] "strict": {...}, "allowUnresolved": {...}}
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
- `keptForm` (allowUnresolved value): the kept form, entry by entry (an object field that keeps several entries
  is `{"$stack": [top first]}`; a kept substitution `{"$subst": "${a.b}"}`; a kept concatenation
  `{"$concat": [...]}`; a key starting with `$` is written with one more `$`).
- `keptWeight` (allowUnresolved value): its written-out weight (docs/resolution-model.md §10.3).

The exact definitions are `plain()`, `canonical()` and `getter()` in generate/reference-model/sibling_gate.py.

## Exclusions (theory)

A record whose JSON line is longer than 16 KiB is not published. Theoretically those records are the accepted
exponential kept-value class (docs/resolution-model.md §10.2 item 9, xx#156: a non-inert value folded again
at every level of a duplicate-join ring), whose size grows without bound with the ring. They are listed in
`excluded.json`; the gate keeps all of them.
