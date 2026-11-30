// Copyright 2026 1o1 Co. Ltd.
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0

// Command hocon-json is the go.hocon adapter for the cross-impl differential
// harness (xx.hocon/generate), built against the released go.hocon that go.mod
// pins (vendored from go.hocon's cmd/hocon-json at that tag, plus the
// provisional category below). It parses+resolves a HOCON file and prints the
// resolved tree as canonical JSON to stdout. On any parse/resolve error it
// prints a single-line {"__error__":{"type":..,"message":..,"category":..}}
// record to stdout and exits 3, so the differential driver can compare
// error-vs-success behaviour uniformly across go/rs/ts and the Lightbend oracle.
// category is the error category of resolution-model §0 (null when the error
// has none), which the driver compares exactly.
//
// Usage: hocon-json <conf-file>
//
// Environment substitutions resolve against the process environment, so the
// driver controls hermeticity by clearing/setting the subprocess env.
package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"strings"

	hocon "github.com/o3co/go.hocon"
)

const exitError = 3

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "usage: hocon-json <conf-file>")
		os.Exit(2)
	}
	cfg, err := hocon.ParseFile(os.Args[1])
	if err != nil {
		emitError(err)
		os.Exit(exitError)
	}
	out, err := cfg.RenderJSONForTest()
	if err != nil {
		emitError(err)
		os.Exit(exitError)
	}
	fmt.Println(out)
}

// errorRecord serializes to {"__error__":{"type":..,"message":..}} with a
// deterministic field order (a struct, unlike a map, preserves order and lets
// us check the marshal error).
type errorRecord struct {
	Error struct {
		Type     string  `json:"type"`
		Message  string  `json:"message"`
		Category *string `json:"category"` // null: the error has no category
	} `json:"__error__"`
}

func emitError(err error) {
	var rec errorRecord
	rec.Error.Type = fmt.Sprintf("%T", err)
	rec.Error.Message = err.Error()
	if c := category(err); c != "" {
		rec.Error.Category = &c
	}
	b, mErr := json.Marshal(rec)
	if mErr != nil {
		// Last resort: still emit a single-line __error__ object (never a blank
		// line) so the harness can classify this as an error rather than broken.
		fmt.Printf("{\"__error__\":{\"type\":%q,\"message\":\"json marshal failed\"}}\n", rec.Error.Type)
		return
	}
	fmt.Println(string(b))
}

// ---- PROVISIONAL: error category (xx.hocon#153) -----------------------------
// The released go.hocon exposes no error category, so this adapter maps the
// types and messages of the version it pins (go.mod) itself. It is
// provisional: it goes away when the library exposes a public category API
// (xx.hocon#192), and it holds the type/message -> category table and nothing
// else. go.hocon's own mapping for its develop branch is internal/errcategory.

// loadTime are ResolveErrors raised while loading an include: §0's parse-error
// category covers load-time failures.
var loadTime = []string{"circular include: ", "cannot read include file: ", "cannot parse include file: "}

// category is err's §0 category, "" when it has none.
func category(err error) string {
	var pe *hocon.ParseError
	var re *hocon.ResolveError
	var ce *hocon.ConfigError
	switch {
	case errors.Is(err, hocon.ErrNotResolved):
		return "NotResolved"
	case errors.As(err, &pe):
		return "ParseError"
	case errors.As(err, &re):
		m := re.Message
		switch {
		case m == "unresolved substitution", m == "unresolved self-referential substitution",
			strings.HasPrefix(m, "required env-var list "):
			return "ResolveError"
		case m == "circular reference detected":
			return "CycleError"
		case strings.HasPrefix(m, "cannot concatenate "), strings.HasPrefix(m, "included file has array at file root"):
			return "TypeError"
		case m == "substitution cycle too complex to resolve", strings.HasPrefix(m, "resolved value too large: "):
			return "ResolutionLimit"
		}
		for _, p := range loadTime {
			if strings.HasPrefix(m, p) {
				return "ParseError"
			}
		}
	case errors.As(err, &ce):
		if strings.Contains(ce.Error(), "rather than object at file root") {
			return "TypeError"
		}
	}
	return ""
}

// ---- end PROVISIONAL --------------------------------------------------------
