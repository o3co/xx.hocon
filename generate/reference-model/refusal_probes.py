#!/usr/bin/env python3
"""Inputs the reference model must refuse with a parse error, and their neighbours it must still read.

The lexer is out of scope for docs/resolution-model.md (§0), and the model only lexes the subset its
fixtures use. Where its plain reading could differ from Lightbend 1.4.10, it refuses the input loudly
(`ERR parse ... not modelled`) instead of giving a value, so a sidecar case that needs such an input
fails `make generate-model` rather than getting a wrong expectation. Each refused class has a minimal
input here, with the model's own message for it, so a later change cannot start accepting the class
without failing this check. The READS rows are the nearest inputs the model reads like Lightbend
(the fixture named; a row without one keeps the model's reading from before the refusals), so the
refusals cannot quietly grow either.

Usage: python3 generate/reference-model/refusal_probes.py      (part of make generate-model-check)
"""
import importlib.util, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = '@' + os.path.join(HERE, '..', '..', 'testdata', 'hocon') + os.sep   # a row that runs a file, not text
DOC = os.path.join(HERE, 'refusal.conf')      # a text row is parsed as if it were this file (no such file exists)
spec = importlib.util.spec_from_file_location('resolution_model', os.path.join(HERE, 'resolution_model.py'))
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)

# (class, document, the parse error's message, or the value the model gives)
REFUSES = [
    # unquoted-starts: '+' outside quotes, which Lightbend reserves or reads in a number run Java rejects
    ('plus', 'a = 1+2\n', model.PLUS),                                  # us31
    ('plus', 'a = 1e+x\n', model.PLUS),                                 # us15
    ('plus', 'a = x1e+5\n', model.PLUS),                                # us47
    ('plus', 'a = 1e+5.5\n', model.PLUS),                               # us49
    # unquoted-starts: a number Lightbend lexes otherwise, when it can be the whole value
    ('number', 'a = 1e+5\n', model.NUMBER_LEX),                         # us35: Lightbend writes 100000
    ('number', 'a = 1.\n', model.NUMBER_LEX),                           # us60: Lightbend reads 1
    ('number', 'a = 1.e+5\n', model.NUMBER_LEX),                        # us53
    ('number', 'a = ${?b}1.\n', model.NUMBER_LEX),                      # the optional piece may be missing
    # path-empty-segment: a leading, trailing or doubled '.' in a key or a substitution path
    ('empty-element', 'a..b = 1\n', model.EMPTY_SEGMENT),               # pe01
    ('empty-element', '.a = 1\n', model.EMPTY_SEGMENT),                 # pe02
    ('empty-element', 'a. = 1\n', model.EMPTY_SEGMENT),                 # pe03, with a space
    ('empty-element', 'x = 1\ny = ${?a..b}\n', model.EMPTY_SEGMENT),    # pe08
    ('empty-element', 'x = ${.foo}\n', model.EMPTY_SEGMENT),            # st-err09
    # unquoted-forbidden: a backtick outside quotes
    ('backtick', 'a = `t`\n', model.BACKTICK),                          # uf01
    ('backtick', '`k` = 1\n', model.BACKTICK),                          # uf02
    # an unterminated substitution (subst-tokenize st-err05) or triple-quoted string: each was a ValueError
    ('unterminated', 'x = ${foo\n', 'unterminated substitution'),       # st-err05
    ('unterminated', 'x = """foo\n', 'unterminated triple-quoted string'),   # was a ValueError from str.index
    # include targets the model cannot parse, and a digit run past Python 3.11+'s int() limit (each was a crash)
    ('include-cycle', FIXTURE + 'cycle.conf', 'include cycle'),           # was a RecursionError while parsing
    ('include-dir', 'include ""\n', "include target '' is not a file"),  # the directory itself: IsADirectoryError
    ('long-int', 'a = %s\n' % ('9' * 4301), "invalid float '%s' (E19)" % ('9' * 4301)),   # ValueError on 3.11+
    # refused before this script: ${X[]} and whitespace inside a key (S12.4)
    ('env-list', 'a = ${X[]}\n', '${X[]} list expansion is not modelled'),
    ('key-whitespace', 'a. b = 1\n', 'expected separator'),
]
READS = [
    ('plus', 'a = 1e+5ms\n', {'a': '1e+5ms'}),                          # us40
    ('plus', 'a = 1e+5 ms\n', {'a': '1e+5 ms'}),                        # us41
    ('plus', 'x = [1]\nx += 2\n', {'x': [1, 2]}),                       # us58
    ('plus', 'a = 1.e+5ms\n', {'a': '1.e+5ms'}),                        # parseDouble("1.e+5"), then text
    ('plus', 'a = true1e+5\n', {'a': 'true1e+5'}),                      # `true` is a token of its own
    ('plus', 'a = truetrue1e+5\n', {'a': 'truetrue1e+5'}),
    ('number', 'a = 1.5e+0\n', {'a': 1.5}),                              # not whole: Lightbend's 1.5 too
    ('number', 'a = 1e+19\n', {'a': 1e+19}),                             # beyond long: Lightbend's double too
    ('number', 'a = 9.223372036854775807e+18\n', {'a': 2.0 ** 63}),      # +2^63: a double in Lightbend
    ('number', 'a = 1.x\n', {'a': '1.x'}),                              # us11
    ('number', 'a = -.5\n', {'a': '-.5'}),                              # us63
    ('number', 'a = 1.5.\n', {'a': '1.5.'}),                            # us64
    ('number', 'a = foo\nb = ${a}1.\n', {'a': 'foo', 'b': 'foo1.'}),    # a required piece: text
    ('number', 'a = ${?b} 1.\n', {'a': ' 1.'}),                         # the whitespace stays: text
    ('empty-element', 'a."".b = 1\n', {'a': {'': {'b': 1}}}),           # pe07
    ('empty-element', 'x = 1\ny = ${?a."".b}\n', {'x': 1}),
    ('backtick', 'a = "x`y"\n', {'a': 'x`y'}),                          # uf04
    ('long-int', 'a = %s1\n' % ('0' * 4301), {'a': 1}),                 # leading zeros are not significant digits
]


def main():
    bad = 0
    for cls, doc, want in REFUSES + READS:
        try: got, _ = model.run_file(doc[1:]) if doc.startswith('@') else model.run_file(DOC, text=doc)
        except Exception as e: got = 'CRASH %s: %s' % (type(e).__name__, e)   # a crash is never a refusal
        if isinstance(want, str): ok = isinstance(got, str) and got.startswith('ERR parse ' + want)
        else: ok = got == want
        bad += not ok
        print('%-6s %-14s %-28s %s' % ('ok' if ok else 'WRONG', cls, json.dumps(os.path.basename(doc) if doc.startswith('@') else doc)[:28], str(got)[:150] if ok else '%s (want %s)' % (str(got)[:150], str(want)[:80])))
    if bad: sys.exit('refusal probes: %d of %d wrong' % (bad, len(REFUSES) + len(READS)))
    print('refusal probes: %d refused, %d read, all as expected' % (len(REFUSES), len(READS)))


if __name__ == '__main__':
    main()
