.PHONY: generate generate-harvested generate-model generate-model-check sibling-gate concat-join-gate corpora-check limit-probes-quick refusal-probes sibling-lightbend sibling-lbstatus-check lbstatus-skip-guard clean differential differential-corpus differential-adapters differential-fuzz

generate:
	cd generate && ./gradlew run

generate-harvested:
	cd generate && ./gradlew generateHarvested

# Expected files for E23 / o3co fixtures only (those with a <name>.expectation.md).
# Everything else comes from Lightbend via `make generate`; see
# generate/reference-model/README.md. Needs python3 (stdlib only).
generate-model:
	python3 generate/reference-model/generate_model.py

generate-model-check: sibling-gate concat-join-gate corpora-check limit-probes-quick refusal-probes
	python3 generate/reference-model/generate_model.py --check

# The sibling gate (docs/resolution-model.md §12): 11,075 generated documents in 13 families (ts#249's
# repros, one per §10.2 item 1-10, the duplicated-per-level alias chains, item 9's document-list shape),
# each resolved in strict mode and with allowUnresolved; every outcome must equal the one pinned in
# generate/reference-model/sibling-gate.json. limit-probes-quick checks the §10.3 outcomes and the six
# kept-form weights (§10.2 item 9, §11 J10, §8.2, §3.2 W2). Both are part of generate-model-check.
sibling-gate:
	python3 generate/reference-model/sibling_gate.py

# §10.2 item 1: a concatenation's object joins build one overlay, folded join by join. 8,000 generated documents
# in 8 families (precedence, look-backs, restrictions, kept forms, rule 0, a duplicate join, joins charged while
# §10.3 is armed, a flagged copy), each in both modes; every outcome (value, kept form, error text, §10.3 lookups and weight)
# must equal the one pinned in generate/reference-model/concat-join-gate.json, pinned from the model before the
# change (9e4eac9, one nested overlay per join).
concat-join-gate:
	python3 generate/reference-model/concat_join_gate.py

# The sibling set and the concatenation-join set published under testdata/model-corpora/sibling-set/ and
# testdata/model-corpora/concat-join-set/ (docs/fixture-conventions.md "Model corpora"): fails if any published line or
# exclusion list differs from what generate/reference-model/publish_corpora.py generates (streamed, peak RSS about 210 MB).
# Regenerate with `python3 generate/reference-model/publish_corpora.py`.
corpora-check:
	python3 generate/reference-model/publish_corpora.py --check

# lbStatus of the sibling documents against Lightbend 1.4.10 (needs a JVM; not part of generate-model-check;
# `make sibling-lbstatus-check`, on request only, checks the committed labels against the committed Lightbend outcomes).
SIBLING_LB_DIR := generate/build/sibling-lightbend
sibling-lightbend:
	rm -rf $(SIBLING_LB_DIR) && mkdir -p $(SIBLING_LB_DIR)
	python3 generate/reference-model/sibling_lbstatus.py --docs $(SIBLING_LB_DIR)
	cd generate && ./gradlew -q siblingLightbend -Dsibling.list=$(CURDIR)/$(SIBLING_LB_DIR)/list.txt -Dsibling.out=$(CURDIR)/$(SIBLING_LB_DIR)/strict.tsv -Dsibling.au=0
	cd generate && ./gradlew -q siblingLightbend -Dsibling.list=$(CURDIR)/$(SIBLING_LB_DIR)/list.txt -Dsibling.out=$(CURDIR)/$(SIBLING_LB_DIR)/au.tsv -Dsibling.au=1
	python3 generate/reference-model/sibling_lbstatus.py --collect $(SIBLING_LB_DIR)
	python3 generate/reference-model/sibling_lbstatus.py --write

# The lbStatus labels (sibling-lbstatus.json and the §12 table) rebuilt and compared byte for byte. Not part of
# generate-model-check, and run only on request: it needs more than 2 GB. Attribution reruns of the noJ3 variant
# on j10-document-list documents (a variant, not contract) use about 18 KB per counted step, so the variants'
# 5,000,000-step cap does not bound their memory. SKIPPED_ATTRIBUTIONS (sibling_lbstatus.py) names the heavy
# reruns a capped pass found (per run, except documents 10000-10926 under one 1 GB cap), and does not change any label (check_skips(); lbstatus-skip-guard tests
# that). Even with them skipped, the check passed 2 GB, so it stays on request. A model PR states in its body
# why the labels cannot move (a label-theory argument, as #178 and #179 did) instead of running it. A model PR that does move labels needs them regenerated (--write): that run, and this
# check, are a specific heavy run that goes to the coordinator first. See generate/reference-model/README.md.
sibling-lbstatus-check:
	python3 generate/reference-model/sibling_lbstatus.py --check

# The guard of SKIPPED_ATTRIBUTIONS: the committed list passes check_skips(), and a skip of a variant that
# explains a document's committed label fails it. No model runs (only the committed labels are read).
lbstatus-skip-guard:
	python3 generate/reference-model/lbstatus_skip_guard.py

limit-probes-quick:
	python3 generate/reference-model/limit_probes.py --quick

# The inputs the model refuses with a parse error (lexing it does not model), and the nearest ones it reads.
refusal-probes:
	python3 generate/reference-model/refusal_probes.py

# Deletes every expected JSON, including the reference model's: run both
# `make generate` and `make generate-model` afterwards.
clean:
	find expected/hocon -name '*.json' -delete

# ---- Cross-impl differential harness (the in-house "cgordon") ----
# Runs the Lightbend oracle (typesafe-config) against the go/rs/ts/py adapters
# over the seed corpus and reports divergences from the reference implementation.
#
# Adapters are installed from each language's package registry (PyPI / npm /
# crates.io / Go module proxy), pinned to the sibling release, so the harness
# reproduces from a clean xx.hocon checkout with NO sibling repos present. The
# vendored adapter sources (which import the registry-installed library) live
# under differential/adapters/; `make differential-adapters` builds them.
# Override a path on the command line, e.g.
#   make differential PY_SCRIPT=/abs/path/to/hocon_json.py
# Requires: JDK 21 (gradle oracle) + the toolchains for whichever adapters you
# build (python3, node/npm, cargo, go).
ADAPTERS        := differential/adapters
# Sibling release the go adapter is pinned to. Bump together with the
# per-language manifests (requirements.txt / package.json / Cargo.toml) on the
# next lockstep (minor) release; a solo patch release by go alone bumps only this.
# See differential/adapters/README.md "Version bumps".
GO_IMPL_VERSION ?= v1.14.0
# The py adapter needs Python >= 3.11 (hocon-parser's requires-python). Override
# if `python3` on your PATH is older, e.g. `make differential-adapters PYTHON=python3.11`.
PYTHON          ?= python3

GO_ADAPTER ?= $(ADAPTERS)/go/bin/hocon-json
RS_ADAPTER ?= $(ADAPTERS)/rs/target/release/hocon-json
TS_SCRIPT  ?= $(ADAPTERS)/ts/hocon-json.mjs
PY_PYTHON  ?= $(ADAPTERS)/py/.venv/bin/python
PY_SCRIPT  ?= $(ADAPTERS)/py/hocon_json.py

differential-adapters:
	# py — hocon-parser from PyPI into a local venv
	$(PYTHON) -m venv $(ADAPTERS)/py/.venv
	$(ADAPTERS)/py/.venv/bin/pip install --quiet --upgrade pip
	$(ADAPTERS)/py/.venv/bin/pip install --quiet -r $(ADAPTERS)/py/requirements.txt
	# ts — @o3co/ts.hocon from npm
	cd $(ADAPTERS)/ts && npm install
	# rs — hocon-parser from crates.io (the vendored bin depends on it)
	cd $(ADAPTERS)/rs && cargo build --release
	# go — cmd/hocon-json from the module proxy
	GOBIN=$(abspath $(ADAPTERS)/go/bin) go install github.com/o3co/go.hocon/cmd/hocon-json@$(GO_IMPL_VERSION)

differential-corpus:
	cd generate && ./gradlew differentialCorpus

differential:
	cd generate && ./gradlew differential \
	  -Dadapter.go="$(abspath $(GO_ADAPTER))" \
	  -Dadapter.rs="$(abspath $(RS_ADAPTER))" \
	  -Dadapter.ts="node $(abspath $(TS_SCRIPT))" \
	  -Dadapter.py="$(abspath $(PY_PYTHON)) $(abspath $(PY_SCRIPT))"

# Grammar fuzz: generate FUZZ_COUNT seeded docs (reproducible from FUZZ_SEED),
# diff each against the oracle, shrink divergences to minimal repros under
# differential/fuzz-findings/ + differential/report/fuzz-summary.md.
FUZZ_SEED  ?= 1
FUZZ_COUNT ?= 200

differential-fuzz:
	cd generate && ./gradlew differentialFuzz \
	  -Dadapter.go="$(abspath $(GO_ADAPTER))" \
	  -Dadapter.rs="$(abspath $(RS_ADAPTER))" \
	  -Dadapter.ts="node $(abspath $(TS_SCRIPT))" \
	  -Dadapter.py="$(abspath $(PY_PYTHON)) $(abspath $(PY_SCRIPT))" \
	  -Dfuzz.seed=$(FUZZ_SEED) -Dfuzz.count=$(FUZZ_COUNT)
