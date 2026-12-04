---
name: reelkit
description: Generate video and images with this project's Metaso MiniMax-H3 / Seedance / H3-Image and KIE GPT Image 2/2.5 CLIs. Use for 文生视频, 图生视频, 首尾帧, 参考素材, 分镜脚本编译, 文生图/改图, 任务查询/等待/下载, 余额, and local payload validation. Billable: always dry-run first and confirm before real submits.
---

# Metaso H3 CLI

Thin local CLI over the Metaso `/api/minimax/v2` API plus KIE's image API.
Python 3.10+, standard library only. No host-specific tools are required:
drive it through `bash`.

Commands below assume cwd is the project root (the directory containing
`pyproject.toml` and `src/reelkit/`; this file lives in `skills/reelkit/`,
so the root is two levels up). Without installing, run
`PYTHONPATH=src python3 -m reelkit …` from the root; or install once with
`python3 -m venv .venv && .venv/bin/pip install -e .` and call `reelkit`.

## Ground rules

- Generation, Context IR, regeneration, KIE catalog-driven submits and H3-Image
  all cost credits. `--dry-run` never sends a request and needs no key.
- Before any real submit: show the user model, prompt, parameters, reference
  URLs, expected count and known pricing uncertainty; get explicit consent.
- Never auto-retry a POST. Timeouts leave the server task alive; reuse the
  printed task id with `query`/`wait`/`download` instead. For H3-Image, reuse
  `--idempotency-key` only with byte-identical parameters.
- stdout is JSON (create response, then completion/下载 path). Progress and
  errors go to stderr. Exit codes: `0` ok, `1` input/API/task failure,
  `2` usage, `130` interrupted.
- Never print key values. Prefer environment variables over `--api-key`
  (command history). The CLI does not read `.env` itself; load it explicitly:
  `set -a; . ./.env; set +a`.
- Downloads write a temp file, then publish; existing files are never
  overwritten. The target directory must already exist.
- Reference media must be public HTTP(S) URLs (H3-Image additionally accepts
  PNG/JPEG/WebP Base64 data URIs and `mm_file://<id>`). No upload endpoint is
  bundled; convert local files to data URIs yourself when the API allows it.

## Providers and models

| Need | Command | Env var |
| --- | --- | --- |
| Video, H3 Context IR, H3-Image, balance | `create` / `optimize` / `regenerate` / `image …` / `balance` | `METASO_API_KEY` |
| GPT Image 2 / 2.5 text-to-image, image editing | `kie …` | `KIE_API_KEY` (never `METASO_API_KEY`) |

Video models: `MiniMax-H3` (default), `seedance-2.0-mini`, `seedance-2.0-fast`,
`seedance-2.0`, `seedance-2.5`. Choose the model the user asked for; never
silently swap or upgrade it.

## Provider routing

**Default every image-generation request to KIE text-to-image, not Metaso
H3-Image.** Unless the user pins a provider or model:

1. Text-to-image → `kie create` with `gpt-image-2-text-to-image`.
   Use a 2.5 model (Flare/Sunburst) only when the user asks for 2.5 or accepts
   the model switch; never silently upgrade a pinned/default model.
2. Image editing with public HTTP(S) references → KIE image-to-image
   (`gpt-image-2-image-to-image`, or the matching 2.5 image-to-image model).
3. Metaso `image create` only when the user names H3-Image, needs its
   `data:`/`mm_file://` inputs, `<Picture N>` ordering, or its size/output
   rules, or KIE auth is unavailable. Report the reason when falling back.
4. Video, Context IR and regeneration stay on Metaso. Never mix Metaso and
   KIE credit units, and state the chosen provider plus its price in the
   pre-submit confirmation.

## Video

```bash
# Offline check first: validates the request, no key, no charge
python3 -m reelkit create --prompt '雨夜橘猫' --resolution 768P --duration 5 --dry-run
python3 -m reelkit create --spec examples/scene.json --dry-run

# Submit (billable), optionally wait and download
python3 -m reelkit create --prompt '镜头缓慢推进，人物微笑' \
  --first-frame https://example.com/a.jpg --last-frame https://example.com/b.jpg \
  --image https://example.com/character.jpg --resolution 2K --duration 8 \
  --output result.mp4
```

- H3: resolutions `480p|768P|1080p|2K`, 4–30 s (`2K` max 15), ratios
  `adaptive|21:9|16:9|4:3|1:1|3:4|9:16`. No media defaults to `16:9`; with
  media it defaults to `adaptive`. `--fast-mode` and `--context-ir on|off` are
  H3-only in practice; `--context-ir` omitted means server setting.
- Media limits: 1 first frame, 1 last frame, 9 images, 3 videos, 3 audios.
  `--image/--video/--audio` are repeatable.
- `--prompt`, `--prompt-file`, `--json`, `--spec` are mutually exclusive.
  `--json` is the complete request and never merges other generation flags;
  runtime flags (`--wait`, `--output`, `--timeout`, …) may still combine.
- `optimize` = H3 Context IR only (result at `task.content.prompt`).
  `regenerate` = 768P → 2K; use either `--source-task-id` or
  `--base-video` + original prompt/media, never both.

## Storyboard spec (`--spec`)

Deterministic local compile of the six-block brief; supports T2VA/I2VA/FL2VA/
L2VA/Ref2VA, shots and reference roles.

```bash
python3 -m reelkit prompt lint --spec examples/scene.json   # valid|errors|warnings
python3 -m reelkit prompt build --spec examples/scene.json  # mode|prompt|warnings
python3 -m reelkit create --spec examples/scene.json --dry-run
```

Required: `subject`; `action` unless `shots` exist. Optional: `scene`, `visual`,
`camera`, `sound`, `music` (`N/A` to forbid BGM), `duration`, `resolution`,
`ratio`, `fast_mode`, `context_ir_enabled`, `shots`, `references`. Shots need
`start`/`end`/`action`, contiguous, first at 0, last at `duration`, ≤3 decimals.
Reference entries need unique `id` (letter first), `role`
(`first_frame|last_frame|reference_image|reference_video|reference_audio`),
`url`, `keep` (required for references, optional for frames), optional `ignore`.
Shots bind references with `"references": ["hero"]`. Compilation is text-only:
roles/keep/ignore never become extra API fields. Warning ≠ blocking.

## H3-Image

Fallback only: KIE text-to-image is the default for image generation (see
Provider routing). Use this when H3-Image-specific inputs or rules are needed.

```bash
python3 -m reelkit image create --prompt '水彩纸船' --size 2560x1440 \
  --output-format webp --output-compression 95 --dry-run
python3 -m reelkit image create --prompt '保留 <Picture 1> 的纸船，背景换成日落湖面' \
  --image https://example.com/boat.png --no-enhance-prompt \
  --output-format png --output boat.png
python3 -m reelkit image query TASK_ID    # image tasks need the image path
python3 -m reelkit image wait TASK_ID --interval 5 --wait-timeout 1800
python3 -m reelkit image download TASK_ID --wait --output boat.jpeg
```

Prompt 1–2000 chars. `size` default `2560x1440`; total pixels
655,360–20,000,000; ratio 1:3–3:1. `output_format` default jpeg
(`png|jpeg|jpg|webp`); compression 0–100 (PNG ignores it). `--enhance-prompt`
is server-side and distinct from H3 Context IR. Max 3 images; `<Picture N>`
maps to `--image` order. `409` idempotency conflict and `402` exhausted trial
quota are reported as errors; the tool never retries.

## KIE GPT Image 2 / 2.5

```bash
python3 -m reelkit kie models
python3 -m reelkit kie schema gpt-image-2-text-to-image
python3 -m reelkit kie balance
python3 -m reelkit kie create --prompt '电影感城市夜景' \
  --resolution 2K --ratio 16:9 --output city.png
python3 -m reelkit kie create --model gpt-image-2-5-flare-image-to-image \
  --prompt '保留商品主体，设计海报' --image https://example.com/p.png \
  --resolution 1K --ratio 9:8 --dry-run
```

- Default model is GPT Image 2, auto text-to-image/image-to-image by `--image`.
  2.5 models are **never auto-selected**: pass the full `--model` name
  (`gpt-image-2-5-{flare,sunburst}-{text,image}-to-image`).
- 2.5 ratios `auto|1:1|3:2|2:3|4:3|3:4|16:9|9:16|21:9|27:16|16:27|9:8|8:9`;
  `27:16|16:27|9:8|8:9` are 1K-only. GPT Image 2 has its own wider enum.
  `background` is 1K-only; 2K/4K must omit it. Max 16 images, prompt ≤20,000.
- Real creates first verify model/schema/balance against the live catalog and
  refuse if balance is zero; catalog prices are printed to stderr. This is not
  a guarantee the balance covers the job.
- `kie query|wait|download TASK_ID`; add `--result-index N` (0-based) for
  multi-result jobs. Downloads use unauthenticated CDN URLs.

## Lifecycle, recovery, inspection

```bash
python3 -m reelkit query TASK_ID
python3 -m reelkit wait TASK_ID --interval 5 --wait-timeout 1800
python3 -m reelkit download TASK_ID --wait --output outputs/result.mp4
python3 -m reelkit balance
```

Query covers the last 7 days only; media URLs expire, so download promptly.
`wait` timeout/interrupt does not cancel the server task. Keep artifacts under
`outputs/`; inspect durations/dimensions/audio with `ffprobe` before claiming
the asset matches the brief. Local tests are offline mocks:

```bash
python3 -m pytest
# without dev extras: PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Boundaries

No local uploads, voice synthesis, timeline assembly, or hard budget cap. Do
not merge Metaso credits with KIE credits. The Pi/agent-kit `media_*` workflow
(`agent-kit/`) is a separate host integration; use the CLI here unless those
tools are actually present. Browser-driven metaso.cn studio work belongs to the
`metaso-h3-opencli` skill, not this one.
