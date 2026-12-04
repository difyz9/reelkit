# reelkit

[![CI](https://github.com/difyz9/reelkit/actions/workflows/ci.yml/badge.svg)](https://github.com/difyz9/reelkit/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/reelkit.svg)](https://pypi.org/project/reelkit/)
[![Python](https://img.shields.io/pypi/pyversions/reelkit.svg)](https://pypi.org/project/reelkit/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Command-line client for the [Metaso](https://metaso.cn/minimax-h3) MiniMax H3 and
[KIE](https://docs.kie.ai) media APIs: video (H3 / Seedance), Context IR prompt
optimisation, 2K regeneration, H3-Image, GPT Image 2 / 2.5, Sounds, and an
offline storyboard compiler. Python 3.10+, **standard library only** at runtime.

[中文说明](README.md)

## What it does

- One `create` command covers text-to-video, image-to-video, first/last frames and
  multimodal references across H3, Seedance 2.0 Mini/Fast/standard and Seedance 2.5.
- `image …` manages H3-Image generation and reference-image editing, including
  idempotency-key submits.
- `kie …` talks to GPT Image 2 / 2.5 (Flare, Sunburst) and Sounds with a separate
  credential; it checks the live catalog, schema and credit balance before submitting.
- `prompt build` / `prompt lint` compile a structured creative brief into an H3
  prompt offline, validating the timeline and reference roles.
- Every command supports `--dry-run`: no request, no key, no charge.
- stdout is JSON only; progress and errors go to stderr; exit codes are
  `0` ok, `1` failure, `2` usage, `130` interrupted.
- Downloads are atomic, never overwrite existing files, and never send the API key
  to the CDN.
- `reelkit-agent` is a one-JSON-in / one-JSON-out subprocess protocol for agent
  hosts, with immutable request snapshots and single-claim submits so a retry can
  never double-charge.

## Install

```bash
pipx install reelkit
```

From source:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
# without installing:
PYTHONPATH=src python3 -m reelkit --help
```

## Quick start

```bash
export METASO_API_KEY='your Metaso API key'
export KIE_API_KEY='your KIE API key'      # only for `kie`; the two never mix

# 1. Inspect the request body offline — no charge
reelkit create --prompt 'An orange cat in a rainy street' --resolution 768P --duration 5 --dry-run

# 2. Submit, wait and download (billable)
reelkit create --prompt 'An orange cat in a rainy street' \
  --resolution 768P --duration 5 --ratio 16:9 --output cat.mp4

# 3. Recover after a timeout instead of resubmitting
reelkit wait TASK_ID --interval 5 --wait-timeout 1800
reelkit download TASK_ID --wait --output cat.mp4
```

## Commands

| Command | Purpose |
| --- | --- |
| `create` / `optimize` / `regenerate` | video generation, Context IR optimisation, 2K regeneration |
| `image create/query/wait/download` | H3-Image generation and editing |
| `kie create/sounds/query/wait/download/balance/models/schema` | KIE image and sound tasks |
| `prompt build/lint` | offline storyboard compilation and validation |
| `query` / `wait` / `download` / `balance` | task lookup, polling, download, credits |

## Documentation

The reference documentation is written in Chinese; the tables and command
signatures are language-neutral.

| Document | Content |
| --- | --- |
| [docs/cli.md](docs/cli.md) | commands, options, output, exit codes, endpoint map |
| [docs/providers/metaso.md](docs/providers/metaso.md) | Metaso video, Seedance, H3-Image, regeneration |
| [docs/providers/kie.md](docs/providers/kie.md) | KIE GPT Image 2 / 2.5, Sounds, preflight checks |
| [docs/storyboard.md](docs/storyboard.md) | `--spec` brief format and compilation rules |
| [docs/architecture.md](docs/architecture.md) | layering, project layout, lifecycle invariants |
| [docs/agent-bridge.md](docs/agent-bridge.md) | agent subprocess protocol and request ledger |
| [docs/agent-quickstart.md](docs/agent-quickstart.md) | **copy-paste prompt** that installs and guards the CLI for an agent |
| [docs/for-agents.md](docs/for-agents.md) | full agent reference: contract, failures, protocol |
| [agent-kit/README.md](agent-kit/README.md) | Pi host integration (12 `media_*` tools, approval gate) |
| [examples/](examples/) | payloads you can run with `--dry-run` |

## Costs and safety

- Generation, Context IR, regeneration, H3-Image and KIE submits are billable.
  `--dry-run`, `prompt build/lint`, `models`, `schema` and `balance` are not.
- There is no hard spending cap and no automatic credit or price conversion.
- POST requests are never retried automatically: a timed-out task still runs on the
  server, so reuse its task id with `query` / `wait` / `download`.
- Known API keys are redacted from error output; see [SECURITY.md](SECURITY.md).

## Development

```bash
.venv/bin/python -m pytest        # offline suite against local HTTP mocks, no charges
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the layering rules.

## License

MIT for the Python package, tests, docs and examples; [agent-kit/](agent-kit/) is
adapted from the DramaClaw Agent Kit and stays under the Elastic License 2.0.
See [NOTICE](NOTICE) for the per-directory split.
