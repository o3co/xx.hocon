kind: o3co-J10
lightbend-1.4.10: resolves with isResolved false; a.x keeps {y = 1} over two copies of [${m}], so a getter on a.x raises NotResolved (a.x.y is 1, c.y.x NotResolved)

# dr53 — a document list folded under itself is kept once (resolution-model §11 J10)

`c : ${?c}` folds c's object under itself and `a = ${c.y}` reads it through a restricted lookup, so the
document list `[${m}]` is one written occurrence met twice. §10.2 item 9 folds it once, even though `${m}`
stays unresolved. With `a.x = {y = 1}` written over it, `a.x` resolves to `{y = 1}` here, while Lightbend
1.4.10 keeps `{y = 1}` over both copies of the list and leaves `a.x` unresolved: its getter raises NotResolved
there and reads an object here. `c.y.x` is NotResolved in both.

The fold is forced by the §10.2 bound (a chain of aliases of such a list doubles at every level otherwise),
and which slot results depend on the copy count is §3.5's open question (#154). The expectation is in the
scenario YAML; `make generate-model-check` checks that the reference model gives it.
