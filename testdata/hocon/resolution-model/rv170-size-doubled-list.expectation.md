# rv170-size-doubled-list — expectation from the reference model, not from Lightbend

kind: o3co-limit
lightbend-1.4.10: none (out of memory with a 3 GB heap)

resolution-model §10.4 [o3co], the size of the result: 40 lines that each double a list. The document weighs D = 124, so the result may weigh 5,000,124; `a40` alone weighs about 3.3 × 10^12. The resolve fails with "resolved value too large", before the value is written out.

The lists are shared while resolving, so an implementation that checks only after writing the value out runs out of memory or time here instead of failing.

See docs/resolution-model.md (§10.4, §12) and docs/fixture-conventions.md "Resolution-model fixtures".
