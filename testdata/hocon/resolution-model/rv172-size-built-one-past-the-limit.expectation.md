# rv172-size-built-one-past-the-limit — expectation from the reference model, not from Lightbend

kind: o3co-limit
lightbend-1.4.10: a value (7,894 characters of JSON, rv171's with one 16-byte step more in `last`)

resolution-model §10.4 [o3co], what is built on the way. rv171 and rv172 pin it together.

- The two documents differ in one substitution (`last = ${u}${u}${u}` and `last = ${u}${u}${v}`) and have the same D = **582** and V = **328**. So both may build D + W + ⌊V² / 8⌋ = 582 + 5,000,000 + 13,448 = **5,014,030** units.
- rv171 builds exactly **5,014,030** and loads. rv172 builds **5,014,031** and fails with "resolved value too large". A limit that is one unit off, in W, in D or in V² / 8, flips one of them.
- Most of the sum is `s1`–`s6`, texts doubled line by line under a final `{}`, so the output stays small. No single text is over the limit: the sum is.
- The other fields hold the counting rules: a key's text and escaped surrogate pairs in D; whitespace dropped after a list, which weighs nothing (`lists`); a concatenation with one piece left, which is not counted (`one`); objects, which weigh 1 (`objs`); a concatenation read twice and resolved once (`twice`); `+=` (`more`); and the values of an included file, which count in D and V.

See docs/resolution-model.md (§10.4, §12) and docs/fixture-conventions.md "Resolution-model fixtures".
