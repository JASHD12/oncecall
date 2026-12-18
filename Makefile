.PHONY: tour-video draft-numbers guide-examples readme-trial check-remote check lint types test matrix proxy-e2e overhead bench-dry proxy-observe-e2e web-e2e clean-install replication-report publish-check upstream-adapters-dry public-export dataset dataset-check rephrase-eval

check: lint types test  ## lint, types, unit tests and a short simulated run
	uv run oncecall matrix --seeds 5 > /dev/null
	python3 scripts/draft_numbers.py

draft-numbers:  ## every number in the private drafts equals web/data/site.json (T178, T179)
	python3 scripts/draft_numbers.py

lint:
	uv run ruff check .
	uv run ruff format --check .

types:
	uv run mypy

test:
	uv run pytest -q

matrix:
	uv run oncecall matrix --seeds 20

proxy-e2e:  ## the proxy stops repeats that the bare service shows (starts local servers)
	bash scripts/proxy_e2e.sh

overhead:  ## latency through the proxy against a direct call (starts local servers)
	uv run oncecall overhead --calls 300 --out docs/OVERHEAD.md --json audit/results/overhead.json

bench-dry:  ## eight replication episodes with the scripted stub model (needs network once)
	rm -rf .bench-dry && uv run oncecall bench run --dry-run --out .bench-dry --limit 8
	uv run oncecall bench report --runs .bench-dry

proxy-observe-e2e:  ## observe mode logs what it would stop and changes nothing
	PROXY_MODE=observe bash scripts/proxy_e2e.sh

web-e2e:  ## browser journeys against the built site and a local API (no Docker)
	bash scripts/web_e2e.sh

clean-install:  ## build the wheel, install it in a fresh venv, run `oncecall check` on the world
	bash scripts/clean_install.sh

replication-report:  ## docs/REPLICATION.md from the stored results of the real run
	{ cat bench/results/2026-12-16/NOTES.md; echo; uv run oncecall bench report \
	  --runs bench/results/2026-12-16 --title "Tables"; echo; \
	  uv run oncecall bench explore --runs bench/results/2026-12-16; } > docs/REPLICATION.md

publish-check:  ## exit 1 while anything blocks making the repository public (H11)
	uv run python scripts/publish_check.py

upstream-adapters-dry:  ## standalone IdempotencyBench adapters, fresh envs, stub model (needs network once)
	uv run python scripts/upstream_adapters_dry.py

PUBLIC ?= ../oncecall-public
public-export:  ## the public copy in $(PUBLIC) (new directory) and its report; exit 1 if anything may not be public
	uv run python scripts/public_export.py --out $(PUBLIC)

DATASET ?= ../oncecall-dataset
dataset:  ## the results as a Hub dataset (JSON lines and a card) in $(DATASET)
	uv run oncecall dataset build --out $(DATASET)

dataset-check:  ## recompute the README numbers from the dataset on the Hub (network; DATASET_ID=owner/name)
	uv run python scripts/dataset_check.py --dataset $(DATASET_ID)

rephrase-eval:  ## M16: rebuild the call pairs and evaluate the methods of docs/REPHRASE.md (offline)
	uv run oncecall rephrase pairs
	uv run oncecall rephrase eval

check-remote:  ## refuse to push the private tree anywhere but oncecall-dev (T187)
	python3 scripts/check_remote.py

readme-trial:  ## the README's first commands in a clean container, timed (needs Docker; T174)
	python3 scripts/readme_trial.py

guide-examples:  ## the field guide's example servers give their declared results (T175)
	uv run python scripts/guide_examples.py

tour-video:  ## the tour as a 60-second video, recorded by a Playwright journey (T179; private copy in launch/)
	TOUR_VIDEO=1 TOUR_VIDEO_OUT=$(CURDIR)/launch/media/tour.webm E2E_GREP="tour video" bash scripts/web_e2e.sh
