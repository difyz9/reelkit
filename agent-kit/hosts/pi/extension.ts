// SPDX-License-Identifier: Elastic-2.0
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type, type TObject } from "typebox";
import { spawn } from "node:child_process";
import { delimiter, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../../", import.meta.url));
const python = process.env.REELKIT_AGENT_PYTHON || "python3";
const pythonPath = [join(root, "src"), process.env.PYTHONPATH].filter(Boolean).join(delimiter);

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function invoke(request: Record<string, unknown>, signal?: AbortSignal): Promise<unknown> {
  if (signal?.aborted) return Promise.reject(new Error("Operation aborted"));
  return new Promise((resolve, reject) => {
    const child = spawn(python, ["-m", "reelkit.agent", "--root", root], {
      cwd: root,
      env: { ...process.env, PYTHONPATH: pythonPath },
      shell: false,
      stdio: ["pipe", "pipe", "pipe"],
    });
    let stdout = "";
    let outputBytes = 0;
    let stderr = "";
    let timedOut = false;
    const abort = () => child.kill("SIGTERM");
    const timer = setTimeout(() => { timedOut = true; abort(); }, 1_900_000);
    signal?.addEventListener("abort", abort, { once: true });
    const cleanup = () => {
      clearTimeout(timer);
      signal?.removeEventListener("abort", abort);
    };
    child.stdout.setEncoding("utf8");
    child.stderr.setEncoding("utf8");
    child.stdout.on("data", (chunk: string) => {
      stdout += chunk;
      outputBytes += Buffer.byteLength(chunk, "utf8");
      if (outputBytes > 4 * 1024 * 1024) {
        abort();
        reject(new Error("Python adapter output exceeds 4 MiB"));
      }
    });
    child.stderr.on("data", (chunk: string) => {
      stderr = (stderr + chunk).slice(-8192);
    });
    child.on("error", (error) => {
      cleanup();
      reject(error);
    });
    child.stdin.on("error", (error) => {
      abort();
      cleanup();
      reject(error);
    });
    child.on("close", (code) => {
      cleanup();
      if (signal?.aborted) return reject(new Error("Operation aborted; check jobs before retrying"));
      if (timedOut) return reject(new Error("Python adapter timed out; check jobs before retrying"));
      try {
        const response: unknown = JSON.parse(stdout);
        if (!isObject(response) || typeof response.ok !== "boolean") {
          throw new Error("Python adapter returned an invalid envelope");
        }
        if (code !== 0 || response.ok !== true) {
          throw new Error(typeof response.error === "string" ? response.error : "Python adapter failed");
        }
        if (!("data" in response)) throw new Error("Python adapter response is missing data");
        resolve(response.data);
      } catch (error) {
        reject(error instanceof SyntaxError
          ? new Error(`Python adapter did not return JSON (${code}): ${stderr}`)
          : error);
      }
    });
    child.stdin.end(JSON.stringify(request));
  });
}

function toolResult(data: unknown) {
  return { content: [{ type: "text" as const, text: JSON.stringify(data, null, 2) }], details: data };
}

const provider = Type.Union([Type.Literal("metaso"), Type.Literal("kie")]);
const requestId = Type.Object({ request_id: Type.String({ minLength: 1 }) }, { additionalProperties: false });
const empty = Type.Object({}, { additionalProperties: false });

export default function (pi: ExtensionAPI) {
  function register<T extends TObject>(name: string, description: string, parameters: T, operation: string) {
    pi.registerTool({
      name, label: name, description, parameters,
      async execute(_id, params, signal) {
        return toolResult(await invoke(Object.assign({}, params, { operation }), signal));
      },
    });
  }

  register("media_prepare", "Validate and save an immutable media request offline. Does not generate or charge.", Type.Object({
    provider,
    command: Type.Union([
      Type.Literal("create"), Type.Literal("image-create"),
      Type.Literal("optimize"), Type.Literal("regenerate"),
    ]),
    payload: Type.Record(Type.String(), Type.Unknown()),
  }, { additionalProperties: false }), "prepare");

  register("media_preflight", "Read current pricing/balance for a prepared request. Does not submit.", requestId, "preflight");

  pi.registerTool({
    name: "media_submit", label: "Submit approved media request",
    description: "Submit a prepared request only after an interactive human fee/parameter confirmation. Forbidden headlessly. Never automatically retry.",
    parameters: requestId,
    async execute(_id, params, signal, _onUpdate, ctx) {
      if (!ctx.hasUI) throw new Error("Paid generation is disabled without an interactive Pi approval UI");
      const checked = await invoke({ operation: "preflight", request_id: params.request_id }, signal);
      const approved = await ctx.ui.confirm(
        "Confirm paid generation",
        `Review the exact request and current pricing below. Provider billing applies; no hard spending cap is enforced.\n\n${JSON.stringify(checked, null, 2)}`,
      );
      if (!approved) return toolResult({ cancelled: true, request_id: params.request_id });
      return toolResult(await invoke({
        operation: "submit", request_id: params.request_id, approved: true,
      }, signal));
    },
  });

  register("media_query", "Query a saved request's task. Waiting never resubmits the generation.", Type.Object({
    request_id: Type.String({ minLength: 1 }),
    wait: Type.Optional(Type.Boolean()),
    interval: Type.Optional(Type.Number({ exclusiveMinimum: 0, maximum: 60 })),
    wait_timeout: Type.Optional(Type.Number({ exclusiveMinimum: 0, maximum: 1800 })),
  }, { additionalProperties: false }), "query");

  register("media_download", "Download a saved request's completed task under outputs/. Never overwrites.", Type.Object({
    request_id: Type.String({ minLength: 1 }),
    path: Type.Optional(Type.String()),
    wait: Type.Optional(Type.Boolean()),
    result_index: Type.Optional(Type.Integer({ minimum: 0 })),
  }, { additionalProperties: false }), "download");

  register("media_prompt", "Compile an existing H3 structured creative brief offline.", Type.Object({
    spec: Type.Record(Type.String(), Type.Unknown()),
  }, { additionalProperties: false }), "prompt");
  register("media_balance", "Read provider credits; KIE and Metaso units are not interchangeable.", Type.Object({
    provider,
  }, { additionalProperties: false }), "balance");
  register("media_models", "Read the current KIE catalog. Only bundled GPT Image models can be submitted.", empty, "models");
  register("media_schema", "Read the live schema of a supported KIE model.", Type.Object({
    model: Type.String({ minLength: 1 }),
  }, { additionalProperties: false }), "schema");
  register("media_inspect", "Inspect a local outputs/ media file, including exact duration and SHA-256.", Type.Object({
    path: Type.String({ minLength: 1 }),
  }, { additionalProperties: false }), "inspect");
  register("media_jobs", "List the last 100 saved requests. Submitting/unknown means reconcile, never retry POST.", empty, "jobs");
  register("media_doctor", "Check this kit's local Python bridge and media tooling without network or credentials.", empty, "doctor");

  pi.registerCommand("media-status", {
    description: "Show local saved media requests without a model call",
    handler: async () => {
      pi.sendMessage({
        customType: "media-status", content: JSON.stringify(await invoke({ operation: "jobs" }), null, 2),
        display: true,
      });
    },
  });
}
