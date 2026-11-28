kind: o3co-J7
lightbend-1.4.10: succeeds (isResolved false: `a` and `c` stay kept), with z = 5, for these key names (with the reader named `p`: NotResolved)

# dr43 — a path through a kept stack is looked up again with no memoized result answering (resolution-model §5.3, §11 J7)

dr42 with the object entry written through a substitution: `a = ${__HOCON_DR_ABSENT__}` / `a = ${t}` /
`t = {x = ${r}}` / `r = 5` / `c = ${a}` / `z = ${?c.x}`. When the reader runs last, `${t}` is memoized as
`{x: 5}`, and `5` ignores fallbacks. If that memoized result answered the walk of the kept stack, `z` would be 5;
with the reader first it is NotResolved. That is the order dependence J7 rules out: while `find` looks a path through a kept stack
up again, no full result answers a restricted request on the way, so `x` is judged on its raw stack `${r}`, which does
not ignore fallbacks, and the walk reaches the kept substitution: NotResolved in every order.

Lightbend 1.4.10 gives the same key-name-dependent pair as on dr41 / dr42 (`p`: NotResolved, `z`: 5). The tie-break
is J2's precedent (see dr42's sidecar). The expectation (outcome error, NotResolved) is in the scenario YAML; `make
generate-model-check` checks that the reference model gives it.
