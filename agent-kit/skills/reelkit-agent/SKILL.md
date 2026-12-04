---
name: reelkit-agent
description: Plan and produce short-drama image/video assets using this project's KIE and Metaso APIs. Use for creative briefs, reference consistency, generation, task recovery and local media inspection.
---

# Local media production

This is a lightweight adaptation of DramaClaw Agent Kit, not a DramaClaw canvas
client. Use only the advertised `media_*` tools. No DramaClaw MCP server, canvas
API, voice synthesis, workflow DAG scheduler or full timeline renderer is bundled.

## Production order

1. Preserve the user's story facts, character identities, wardrobe, locations and
   requested deliverable counts. Plan the script and shots before buying media.
2. Keep stable character/location reference assets. Assign reference roles in each
   shot; a URL alone does not establish first-frame or reference-image semantics.
3. For H3, use `media_prompt` to compile a structured spec when appropriate.
   Otherwise prepare the exact documented API payload.
4. Call `media_prepare` for each intended image/video task. It validates locally
   and returns a persistent request_id without network or billing.
5. Show the user the intended count, parameters and pricing. `media_preflight` is
   read-only; KIE prices come from its current catalog. Metaso has no quote API in
   this adapter, so consult official pricing and explain the uncertainty.
6. Call `media_submit` only when the user requested generation. It presents the
   interactive approval UI; never bypass it through bash or a fabricated receipt.
   Cancellation or missing UI must not trigger another submission method.
7. Query/wait and download using the SAME request_id. Do not recreate a prepared
   request just to retry a timeout. Use `media_jobs` after interruption.
8. Inspect the downloaded asset with `media_inspect`. Check actual duration,
   dimensions and audio, not only the server's declared parameters.
9. Review visual identity, wardrobe, action and adjacent-shot continuity. Missing
   evidence means "not reviewed", not a passing quality score.

## API payloads

- Default image generation to KIE text-to-image (`gpt-image-2-text-to-image`;
  use 2.5 Flare/Sunburst only on explicit request). Use Metaso `image-create`
  only when the user names H3-Image, needs its data-URI/`mm_file://` inputs or
  size rules, or KIE is unavailable. Video, Context IR and regeneration stay on
  Metaso; never mix credit units.

- KIE: provider `kie`, command `create`; exact model plus nested `input`. Supports
  GPT Image 2 and 2.5 Flare/Sunburst; do not silently change an explicit model.
- Metaso: provider `metaso`; commands `create`, `image-create`, `optimize`,
  `regenerate`. Video media lives in `content` with explicit roles. Image-create
  uses its own prompt/images shape.
- Select model-dependent ratios/resolutions/durations. Default CLI values are not
  automatically added to raw payloads by this bridge.
- Never include keys, authorization headers or credential values in payloads.
  The Python adapter loads named environment variables or the project's .env.
- No upload operation is bundled. Use existing public reference URLs; embedded
  files that exceed the bridge size limit must not be silently dropped.

## Recovery and boundaries

`prepared` has not been submitted. `submitting` or `unknown` without task_id is
ambiguous: report the request_id and ask the user to reconcile with the provider;
do not automatically try again. A recorded task_id allows query and download,
even after restart. A failed generation needs a new explicit approval.

Never combine KIE and Metaso credit units or promise a hard budget cap. The
approval is tied to the stored request, not a mutable prompt supplied at submit.
The Python receipt is a trusted-host boundary, not a sandbox or cryptographic
proof against a user or extension with arbitrary local execution.

Downloads and inspection are restricted to outputs/. Preserve original media.
The adapter does not auto-trim, synthesize voices or assemble an episode. Report
these gaps rather than claiming the whole short drama is complete.
