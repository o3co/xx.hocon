kind: e23-order
lightbend-1.4.10: ERR (UnresolvedSubstitution: ${a.y} was part of a cycle, in both line orders; NotResolved q.x with b -> q, a -> c)

# dr51 — a cycle through a kept stack is broken in document order (resolution-model §3.1, §11)

dr50 with `a = ${__HOCON_DR_ABSENT__} ${?b.x}` written first. Root fields are resolved in document order
(§3.1, E23 document order: document order is significant), so `a` is resolved first and `${?b.x}` looks `x` up
through the kept stack `b`. The walk (§3.4, J7) finds no `x` in `b.y = 1` and reaches the kept
concatenation `{y = ${a.y}} ${__HOCON_DR_ABSENT__}`, which may still hold or hide `x`: NotResolved
(§8.2). dr50 (stack first) loads. dr52 is this document with b → q, a → c and gives the same result.

Lightbend 1.4.10 is order-stable here but key-name-dependent: with these names it reports "${a.y} was
part of a cycle" in both line orders, and with b → q, a → c it gives NotResolved q.x in both (dr52,
Lightbend-generated). We choose key-name independence (§11 J9), so Lightbend is not the oracle for this document. The expectation (outcome error,
NotResolved) is in the scenario YAML; `make generate-model-check` checks that the reference model gives it.
