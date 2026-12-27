// List the live OpenCode catalog, probe each model once, and sync profile-level
// disabled flags in the local OpenCode profile config.
//
//   node scripts/probe-models.mjs --apply
//   node scripts/probe-models.mjs --apply --provider opencode-go
//   node scripts/probe-models.mjs --dry-run --from results.json

import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const args = process.argv.slice(2);

function flag(name, fallback) {
  const index = args.indexOf(name);
  if (index === -1) return fallback;
  const value = args[index + 1];
  if (value === undefined || value.startsWith("--")) return true;
  return value;
}

const apply = flag("--apply", false) === true;
const dryRun = flag("--dry-run", false) === true;
const listOnly = flag("--list", false) === true;
const enableOk = flag("--enable-ok", false) === true;
const includeDisabled = flag("--include-disabled", false) === true;
const concurrency = Number(flag("--concurrency", 4));
const timeoutMs = Number(flag("--timeout", 60)) * 1000;
const prompt = String(flag("--prompt", "Reply with the single word ok."));
const fromFile = flag("--from", "");
const providers = String(flag("--provider", "opencode,opencode-go"))
  .split(",")
  .map((item) => item.trim())
  .filter(Boolean);
const only = String(flag("--model", ""))
  .split(",")
  .map((item) => item.trim())
  .filter(Boolean);
const keep = new Set(
  String(flag("--keep", ""))
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean),
);

const configHome = process.env.XDG_CONFIG_HOME || path.join(os.homedir(), ".config");
const configDirectory = path.join(configHome, "opencode");
const stateDirectory = path.join(os.homedir(), ".local", "state", "opencode");
const configPath = flag("--config", "") || findConfigPath();
const statePath = flag("--state", "") || path.join(stateDirectory, "probe-models.json");
const reportPath = flag("--report", "") || path.join(stateDirectory, "probe-models-last.json");

function findConfigPath() {
  const jsonc = path.join(configDirectory, "opencode.jsonc");
  const json = path.join(configDirectory, "opencode.json");
  if (fs.existsSync(jsonc)) return jsonc;
  if (fs.existsSync(json)) return json;
  return jsonc;
}

function loadServer() {
  const stateFile = path.join(stateDirectory, "service.json");
  const configFile = path.join(configDirectory, "service.json");
  const state = fs.existsSync(stateFile) ? JSON.parse(fs.readFileSync(stateFile, "utf8")) : {};
  const config = fs.existsSync(configFile) ? JSON.parse(fs.readFileSync(configFile, "utf8")) : {};
  const url = process.env.OPENCODE_SERVER || state.url;
  const password = process.env.OPENCODE_PASSWORD || state.password || config.password;
  if (!url || !password) throw new Error("找不到本地 OpenCode 服务。先运行 opencode service status");
  return { url: String(url).replace(/\/$/, ""), password };
}

function authHeader(password) {
  return "Basic " + Buffer.from(`opencode:${password}`).toString("base64");
}

function parseJsonc(text) {
  let out = "";
  let inString = false;
  let escaped = false;
  for (let i = 0; i < text.length; i++) {
    const char = text[i];
    const next = text[i + 1];
    if (inString) {
      out += char;
      if (escaped) escaped = false;
      else if (char === "\\") escaped = true;
      else if (char === '"') inString = false;
      continue;
    }
    if (char === '"') {
      inString = true;
      out += char;
      continue;
    }
    if (char === "/" && next === "/") {
      while (i < text.length && text[i] !== "\n") i++;
      out += "\n";
      continue;
    }
    if (char === "/" && next === "*") {
      i += 2;
      while (i < text.length && !(text[i] === "*" && text[i + 1] === "/")) i++;
      i++;
      continue;
    }
    out += char;
  }
  return JSON.parse(out.replace(/,\s*([}\]])/g, "$1"));
}

function readJson(file, fallback) {
  if (!file || !fs.existsSync(file)) return fallback;
  return parseJsonc(fs.readFileSync(file, "utf8"));
}

function writeJson(file, value, header) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const body = JSON.stringify(value, null, 2) + "\n";
  fs.writeFileSync(file, header ? `${header}\n${body}` : body);
}

function pickVariant(model) {
  const ids = (model.variants || []).map((variant) => variant.id);
  return ["none", "minimal", "low"].find((id) => ids.includes(id));
}

function keyOf(providerID, id) {
  return `${providerID}/${id}`;
}

function consoleIds(id) {
  const ids = [id];
  if (id.endsWith("-contributor")) ids.push(id.slice(0, -"-contributor".length));
  return ids;
}

function blobOf(row) {
  return `${row.kind || ""} ${row.detail || ""} ${row.message || ""}`.toLowerCase();
}

function failureKind(row) {
  const blob = blobOf(row);
  if (row.kind === "region" || /country|region|territor|not available in your country|geographic/.test(blob)) return "region";
  if (/train on request data|privacy setting/.test(blob)) return "privacy";
  // Quota and billing failures say nothing about the model itself. Never disable on these.
  if (/usage limit|free usage limit|insufficient (account )?funds|quota|billing|out of credits/.test(blob)) return "quota";
  if (/unsupported model|no such model|model not found/.test(blob)) return "unsupported";
  if (/model is unavailable|model unavailable/.test(blob)) return "unavailable";
  if (row.kind === "timeout" || /timeout|timed out|rate limit|too many requests/.test(blob)) return "timeout";
  if (row.kind === "ok") return "ok";
  return "error";
}

function decide(row, managed) {
  const kind = failureKind(row);
  const ref = keyOf(row.providerID, row.id);
  if (keep.has(ref) || keep.has(row.id)) return { action: "skip", kind, reason: "kept" };
  if (kind === "ok") {
    if (managed[ref] || enableOk) return { action: "enable", kind, reason: managed[ref] ? "recovered" : "enable-ok" };
    return { action: "keep", kind, reason: "ok" };
  }
  if (kind === "region" || kind === "unsupported") return { action: "disable", kind, reason: kind };
  return { action: "skip", kind, reason: kind };
}

function quotaHint(results) {
  const quota = results.filter((row) => failureKind(row) === "quota");
  if (!quota.length) return "";
  const go = quota.filter((row) => row.providerID === "opencode-go").length;
  const paid = quota.filter((row) => row.providerID === "opencode").length;
  const parts = [];
  if (go) parts.push(`Go 额度 ${go}`);
  if (paid) parts.push(`opencode 账户余额/额度 ${paid}`);
  return `\n额度问题：${parts.join("，")}。这些模型这次没测出结论，等额度恢复后重跑。`;
}

function setDisabled(config, providerID, id, disabled) {
  config.providers ??= {};
  const provider = (config.providers[providerID] ??= {});
  const models = (provider.models ??= {});
  const entry = models[id] ?? {};
  if (disabled) {
    if (entry.disabled === true) return false;
    entry.disabled = true;
    models[id] = entry;
    return true;
  }
  if (entry.disabled !== true) return false;
  delete entry.disabled;
  if (Object.keys(entry).length === 0) delete models[id];
  else models[id] = entry;
  if (Object.keys(models).length === 0) delete provider.models;
  if (Object.keys(provider).length === 0) delete config.providers[providerID];
  if (Object.keys(config.providers).length === 0) delete config.providers;
  return true;
}

async function request(server, route, options = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), options.timeoutMs || 30000);
  try {
    const response = await fetch(server.url + route, {
      method: options.method || "GET",
      headers: {
        authorization: authHeader(server.password),
        "content-type": "application/json",
      },
      body: options.body ? JSON.stringify(options.body) : undefined,
      signal: ctrl.signal,
    });
    const raw = await response.text();
    let json = null;
    try {
      json = raw ? JSON.parse(raw) : null;
    } catch {
      json = { message: raw };
    }
    return { status: response.status, json, raw };
  } finally {
    clearTimeout(timer);
  }
}

async function probeOne(server, model) {
  const variant = pickVariant(model);
  const started = Date.now();
  const ref = { providerID: model.providerID, id: model.id };
  if (variant) ref.variant = variant;
  try {
    const response = await request(server, "/api/experimental/generate", {
      method: "POST",
      timeoutMs,
      body: { prompt, model: ref },
    });
    const text = response.json?.data?.text;
    const detail = typeof text === "string" && text.trim()
      ? text.replace(/\s+/g, " ").slice(0, 80)
      : response.json?.message || response.raw.slice(0, 180);
    const kind = response.status === 200 && typeof text === "string" && text.trim() ? "ok" : failureKind({ detail, status: response.status });
    return {
      providerID: model.providerID,
      id: model.id,
      name: model.name,
      variant: variant || "",
      free: isFree(model),
      kind,
      status: response.status,
      ms: Date.now() - started,
      detail,
    };
  } catch (error) {
    return {
      providerID: model.providerID,
      id: model.id,
      name: model.name,
      variant: variant || "",
      free: isFree(model),
      kind: error.name === "AbortError" ? "timeout" : "error",
      status: 0,
      ms: Date.now() - started,
      detail: error.name === "AbortError" ? `timeout ${timeoutMs}ms` : error.message,
    };
  }
}

async function pool(items, limit, fn) {
  const out = new Array(items.length);
  let cursor = 0;
  async function worker() {
    while (cursor < items.length) {
      const index = cursor++;
      out[index] = await fn(items[index], index);
      const row = out[index];
      console.log(`${String(index + 1).padStart(2)}/${items.length}  ${row.kind.padEnd(12)} ${row.free ? "[free] " : ""}${row.providerID}/${row.id}  ${row.ms}ms  ${row.detail}`);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, () => worker()));
  return out;
}

function isFree(model) {
  const costs = Array.isArray(model.cost) ? model.cost : [];
  return costs.length > 0 && costs.every((tier) => (tier.input ?? 0) === 0 && (tier.output ?? 0) === 0);
}

function selectModels(catalog, managed) {
  const wanted = new Set(providers);
  let models = catalog.filter((model) => model.type === undefined || model.type === "chat");
  // Free models are always in scope: they cost nothing to probe, and a disabled
  // one may have recovered since the last run.
  models = models.filter((model) => wanted.has(model.providerID) || isFree(model));
  if (!includeDisabled) {
    models = models.filter((model) => model.enabled !== false || managed[keyOf(model.providerID, model.id)] || isFree(model));
  }
  if (only.length) {
    models = models.filter((model) => only.includes(model.id) || only.includes(keyOf(model.providerID, model.id)));
  }
  const seen = new Set(models.map((model) => keyOf(model.providerID, model.id)));
  for (const ref of Object.keys(managed)) {
    if (seen.has(ref)) continue;
    const [providerID, ...rest] = ref.split("/");
    const id = rest.join("/");
    if (!wanted.has(providerID)) continue;
    if (only.length && !only.includes(id) && !only.includes(ref)) continue;
    // Disabled models drop out of the catalog, so their variants are unknown.
    // Send no variant and let the provider use its default.
    models.push({ providerID, id, name: id, variants: [], enabled: false, managed: true });
  }
  models.sort((a, b) => keyOf(a.providerID, a.id).localeCompare(keyOf(b.providerID, b.id)));
  return models;
}

const server = fromFile ? null : loadServer();
const catalogResponse = fromFile ? null : await request(server, "/api/model?types=chat");
if (!fromFile && catalogResponse.status !== 200) {
  console.error("列出模型失败", catalogResponse.status, catalogResponse.raw.slice(0, 300));
  process.exit(1);
}
const catalog = fromFile ? [] : catalogResponse.json.data || [];
const state = readJson(statePath, { managed: {} });
state.managed ??= {};

if (listOnly) {
  const models = selectModels(catalog, {});
  for (const model of models) console.log(`${model.enabled === false ? "off" : "on "}  ${model.providerID}/${model.id}  ${model.name}`);
  console.log(`catalog ${models.length}`);
  process.exit(0);
}

let results;
if (fromFile) {
  const saved = readJson(fromFile, null);
  results = Array.isArray(saved) ? saved : saved?.results;
  if (!results) throw new Error(`无法从 ${fromFile} 读取 results`);
} else {
  const models = selectModels(catalog, state.managed);
  if (!models.length) {
    console.error("没有匹配的模型");
    process.exit(1);
  }
  console.log(`server ${server.url}`);
  console.log(`probe ${models.length}  concurrency ${concurrency}  timeout ${timeoutMs / 1000}s`);
  console.log("");
  results = await pool(models, concurrency, (model) => probeOne(server, model));
}

const changes = [];
for (const row of results) {
  const decision = decide(row, state.managed);
  changes.push({
    providerID: row.providerID,
    id: row.id,
    name: row.name,
    action: decision.action,
    kind: decision.kind,
    reason: decision.reason,
    detail: row.detail,
    consoleModelIDs: consoleIds(row.id),
  });
}

const config = readJson(configPath, { $schema: "https://opencode.ai/config.json" });
if (!config.$schema) config.$schema = "https://opencode.ai/config.json";
let configDirty = false;
let stateDirty = false;
for (const change of changes) {
  const ref = keyOf(change.providerID, change.id);
  if (change.action === "disable") {
    configDirty = setDisabled(config, change.providerID, change.id, true) || configDirty;
    const previous = state.managed[ref];
    if (!previous || previous.kind !== change.kind || previous.detail !== change.detail) {
      state.managed[ref] = { disabled: true, kind: change.kind, detail: change.detail, at: new Date().toISOString() };
      stateDirty = true;
    }
  } else if (change.action === "enable") {
    configDirty = setDisabled(config, change.providerID, change.id, false) || configDirty;
    if (state.managed[ref]) {
      delete state.managed[ref];
      stateDirty = true;
    }
  }
}

if (apply && !dryRun && configDirty) {
  writeJson(configPath, config, "// Model availability flags are maintained by the probe-models command.");
}
if (apply && !dryRun && stateDirty) writeJson(statePath, state);
if (!dryRun) {
  writeJson(reportPath, {
    at: new Date().toISOString(),
    applied: apply && configDirty,
    configPath,
    changes,
    results,
  });
}

const counts = changes.reduce((acc, change) => {
  const bucket = change.action === "keep" ? "ok" : change.action;
  acc[bucket] = (acc[bucket] || 0) + 1;
  return acc;
}, {});
console.log("");
for (const change of changes.filter((change) => change.action !== "keep")) {
  console.log(`${change.action.padEnd(8)} ${change.kind.padEnd(12)} ${change.providerID}/${change.id}  ${change.detail}`);
}
console.log("");
console.log(Object.entries(counts).map(([name, count]) => `${name}=${count}`).join("  ") || "no changes");
console.log(apply && !dryRun && configDirty ? `updated ${configPath}` : dryRun ? "dry-run" : "no config changes");
console.log(quotaHint(results));
if (!dryRun) console.log(`report ${reportPath}`);
