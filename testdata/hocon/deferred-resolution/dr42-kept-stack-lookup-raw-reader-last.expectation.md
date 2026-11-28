kind: o3co-J7
lightbend-1.4.10: succeeds (isResolved false: `a` and `c` stay kept), with z = 5, for these key names (with the reader named `p`, dr41: NotResolved)

# dr42 — lookup through a kept stack is judged on the raw stack (resolution-model §11 J7)

Under allowUnresolved, `a = ${__HOCON_DR_ABSENT__}` / `a = {x = ${r}}` keeps a merge stack: the object on
top, the unresolved substitution below it. `c = ${a}` copies it, and `z = ${?c.x}` looks `x` up through it.

The lookup walks the kept stack from the top (§3.4) and stops as soon as the key's **raw** stack ignores
fallbacks. Here the raw stack of `x` is `${r}`, which does not, so the walk reaches the kept entry, which
may still hold or hide `x`: the resolve fails with NotResolved (§8.2), in every line order and for every
key name.

Lightbend 1.4.10 uses the same walk (`ConfigDelayedMergeObject.attemptPeekWithPartialResolve`), but on
whatever value it holds at that moment. With these names it resolves `a` before `z` (key hash order), `x`
is then 5, which ignores fallbacks, and it gives `z = 5`. With the reader named `p` it resolves the reader
first and gives NotResolved (dr41, Lightbend-generated). Its answer depends on key names, so it is not the
oracle here (§11: the result must not depend on key names).

The tie-break between "judged on the raw stack" (NotResolved) and "judged on the resolved value" (5) is J2's
precedent: presence is judged on the raw value, so deciding it resolves nothing, meets no cycle and charges
nothing under §10.3. The expectation (outcome error, NotResolved) is in the scenario YAML; `make
generate-model-check` checks that the reference model gives it.
