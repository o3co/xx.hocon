kind: e23-order
lightbend-1.4.10: ERR (UnresolvedSubstitution: ${a.y} was part of a cycle, in both line orders; NotResolved q.x with b -> q, a -> c)

# dr50 — a cycle through a kept stack is broken in document order (resolution-model §3.1, §11)

Under allowUnresolved, `b` is a kept merge stack (`b.y = 1` on top of the kept concatenation
`{y = ${a.y}} ${__HOCON_DR_ABSENT__}`), and `a = ${__HOCON_DR_ABSENT__} ${?b.x}` reads it: a cycle
`b.y` → `a.y` → `${?b.x}` (py.hocon#79).

Root fields are resolved in document order (§3.1), and E23 breaks a cycle by that order (E23 document
order: document order is significant). With `b` written first, resolving `b` reaches `a`, whose `${?b.x}`
re-enters `b` (resolution-model §6.2 case (b)) and is dropped; the document loads with `a` and `b` kept. With `a`
written first (dr51) the lookup `${?b.x}` reaches the kept concatenation below `b.y = 1` and fails with
NotResolved. Renaming the keys (dr52: b → q, a → c) does not change either result.

Lightbend 1.4.10 is order-stable here but key-name-dependent: with these names it reports "${a.y} was
part of a cycle" in both line orders, and with b → q, a → c it gives NotResolved q.x in both. We choose
key-name independence (§11 J9), so Lightbend is not the oracle. The expectation (success, isResolved false; the getter on `a`, a kept concatenation, is NotResolved, and on `b`, a kept stack
whose top entry is an object, TypeError, as the runner's string-getter probe reads them) is in the scenario
YAML; `make generate-model-check` checks that the reference model gives it.
