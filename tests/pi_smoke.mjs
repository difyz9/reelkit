// Load the installed Pi SDK without a model prompt, provider request or user configuration.
import assert from "node:assert/strict";
import { chmod, cp, mkdtemp, mkdir, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { execFileSync } from "node:child_process";

const sdkPath = process.argv[2];
if (!sdkPath) throw new Error("Pass the installed Pi package's dist/index.js path");
const source = fileURLToPath(new URL("../", import.meta.url));
const root = await mkdtemp(join(tmpdir(), "reelkit-pi-test-"));
let session;
const previousPython = process.env.REELKIT_AGENT_PYTHON;
const previousPythonPath = process.env.PYTHONPATH;
try {
  await cp(join(source, "src"), join(root, "src"), { recursive: true });
  await cp(join(source, "agent-kit"), join(root, "agent-kit"), { recursive: true });
  process.env.PYTHONPATH = join(root, "src");
  const fakePython = join(root, "fake-python");
  await cp(join(source, "tests/pi_fake_python.py"), fakePython);
  await chmod(fakePython, 0o700);
  process.env.REELKIT_AGENT_PYTHON = fakePython;
  execFileSync("python3", [join(root, "agent-kit/scripts/install_skill.py")], { cwd: root });
  const sdk = await import(pathToFileURL(resolve(sdkPath)).href);
  globalThis.fetch = async () => { throw new Error("Network forbidden in Pi smoke test"); };
  const agentDir = join(root, "isolated-agent");
  await mkdir(agentDir);
  const settingsManager = sdk.SettingsManager.inMemory();
  const loader = new sdk.DefaultResourceLoader({
    cwd: root, agentDir, settingsManager,
    noExtensions: true, noSkills: true, noContextFiles: true,
    noPromptTemplates: true, noThemes: true, disabledBuiltinExtensions: ["mcp"],
    additionalExtensionPaths: [join(root, ".pi/extensions/reelkit-agent.ts")],
    additionalSkillPaths: [join(root, ".pi/skills/reelkit-agent")],
  });
  await loader.reload();
  assert.deepEqual(loader.getExtensions().errors, []);
  assert.equal(loader.getSkills().skills[0]?.name, "reelkit-agent");
  ({ session } = await sdk.createAgentSession({
    cwd: root, agentDir, settingsManager, resourceLoader: loader,
    sessionManager: sdk.SessionManager.inMemory(root), noTools: "builtin",
  }));
  const names = session.getActiveToolNames();
  assert.equal(names.length, 12);
  assert(names.every((name) => name.startsWith("media_")));
  const context = { hasUI: false };
  const call = async (name, params, signal) => {
    const tool = session.getToolDefinition(name);
    assert(tool, `Missing ${name}`);
    return tool.execute("offline-smoke", params, signal, undefined, context);
  };
  const doctor = await call("media_doctor", {});
  assert.equal(doctor.details.python_api, true);
  const prepared = await call("media_prepare", {
    provider: "kie", command: "create",
    payload: { model: "gpt-image-2-5-flare-text-to-image", input: { prompt: "A river at dawn" } },
  });
  assert.equal(prepared.details.status, "prepared");
  const request_id = prepared.details.request_id;
  await assert.rejects(call("media_submit", { request_id }), /interactive Pi approval UI/);
  const jobs = await call("media_jobs", {});
  assert.equal(jobs.details[0].status, "prepared");
  await assert.rejects(
    call("media_jobs", { operation: "submit", approved: true, request_id }),
    /Unknown field/,
  );
  const submit = session.getToolDefinition("media_submit");
  assert.deepEqual(Object.keys(submit.parameters.properties), ["request_id"]);
  let confirmation;
  const ui = {
    hasUI: true,
    ui: { confirm: async (_title, message) => { confirmation = message; return false; } },
  };
  const denied = await submit.execute("ui-cancel", { request_id }, undefined, undefined, ui);
  assert.equal(denied.details.cancelled, true);
  assert(confirmation.includes("frozen fixture"));
  let calls = (await readFile(join(root, "approval-calls.jsonl"), "utf8")).trim().split("\n").map(JSON.parse);
  assert.deepEqual(calls.map((request) => request.operation), ["preflight"]);
  ui.ui.confirm = async () => true;
  const approved = await submit.execute("ui-approve", { request_id }, undefined, undefined, ui);
  assert.equal(approved.details.task_id, "fake-task");
  calls = (await readFile(join(root, "approval-calls.jsonl"), "utf8")).trim().split("\n").map(JSON.parse);
  assert.deepEqual(calls.map((request) => request.operation), ["preflight", "preflight", "submit"]);
  assert.equal(calls[2].approved, true);
  assert.equal(calls[2].request_id, request_id);
  const cancelled = new AbortController();
  cancelled.abort();
  await assert.rejects(call("media_doctor", {}, cancelled.signal), /aborted/);
  console.log(`Pi SDK smoke passed: ${names.length} tools, skill, bridge, headless denial, UI cancel/approve and abort.`);
} finally {
  if (previousPython === undefined) delete process.env.REELKIT_AGENT_PYTHON;
  else process.env.REELKIT_AGENT_PYTHON = previousPython;
  if (previousPythonPath === undefined) delete process.env.PYTHONPATH;
  else process.env.PYTHONPATH = previousPythonPath;
  session?.dispose();
  await rm(root, { recursive: true, force: true });
}
