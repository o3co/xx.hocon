# rv173-size-result-one-past-the-limit — expectation from the reference model, not from Lightbend

kind: o3co-limit
lightbend-1.4.10: a value (47,001,012 characters of JSON)

resolution-model §10.4 [o3co], the size of the result. The document has no concatenation, so nothing is built on the way and only the result's size can fail.

- The document weighs D = **73**, so the result may weigh 5,000,073. It weighs **5,000,074**, one unit more, so the resolve fails with "resolved value too large".
- `a0`'s key is 31 bytes of text, or 1 unit at every place, and its value 16 bytes of escaped surrogate pairs, or 2 units. Counting keys as nothing, or the escapes as written, gives another size.
- The document at the limit itself is no fixture, because its expected file would hold the 5,000,000 units. The implementations test that pair themselves, and `generate/reference-model/limit_probes.py` has it (`size_at_limit`, `size_past_limit`).

See docs/resolution-model.md (§10.4, §12) and docs/fixture-conventions.md "Resolution-model fixtures".
