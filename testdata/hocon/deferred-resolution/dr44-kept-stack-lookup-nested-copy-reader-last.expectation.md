kind: o3co-J7
lightbend-1.4.10: succeeds (isResolved false: `a` and `d.c` stay kept), with z = 5, for these key names (with the reader named `p`: NotResolved)

# dr44 — a path through a kept stack is looked up again from the root (resolution-model §5.3, §11 J7)

dr43 with the copy nested in an object: `a = ${__HOCON_DR_ABSENT__}` / `a = ${t}` / `t = {x = ${r}}` / `r = 5` /
`d = {c = ${a}}` / `z = ${?d.c.x}`. With the reader last, the first descent takes `d.c` from the memoized `${a}`,
whose object entry is the memoized `{x: 5}`. Re-walking only the slot `d.c` would see those resolved entries again
and find 5. `find` therefore starts again from the root when it meets a kept stack, and no full result answers at any
level of that second descent, so `x` is judged on its raw stack `${r}`: NotResolved in every order.

Lightbend 1.4.10 gives the same key-name-dependent pair as on dr41–dr43 (`p`: NotResolved, `z`: 5). The tie-break is
J2's precedent (see dr42's sidecar). The expectation (outcome error, NotResolved) is in the scenario YAML; `make
generate-model-check` checks that the reference model gives it.
