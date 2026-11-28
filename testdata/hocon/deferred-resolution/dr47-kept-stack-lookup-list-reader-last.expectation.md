kind: o3co-J7
lightbend-1.4.10: succeeds (isResolved false: `a` and `c` stay kept), with `z` omitted, for these key names (with the reader named `p`, dr48: NotResolved)

# dr47 — a memoized list does not answer the second descent (resolution-model §5.3, §11 J7)

`a = ${__HOCON_DR_ABSENT__}` / `a = {x = ${s}}` / `s = [${r}]` / `r = 5` / `c = ${a}` / `z = ${?c.x.y}`. The resolved
`s`, `[5]`, ignores fallbacks; the raw list `[${r}]` that a restriction leaves (§3.4) does not, because it holds a
substitution. With the reader last, `${s}` is memoized as `[5]`. If it answered the second descent, `x` would be cut
there, `c.x.y` would be not found, and `z` would be omitted; with the reader first it is NotResolved. So during the
second descent a memoized list never answers (only a scalar or a value kept unresolved does), and `x` is judged on its
raw stack: NotResolved in every order.

Lightbend 1.4.10 gives the key-name-dependent pair (`p`: NotResolved, `z`: omitted). The tie-break is J2's precedent
(see dr42's sidecar). The expectation (outcome error, NotResolved) is in the scenario YAML; `make
generate-model-check` checks that the reference model gives it.
