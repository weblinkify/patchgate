import type { EvalsExport, IndexExport, RulesExport, RunExport } from "./types";

type Kind = "run" | "evals" | "index" | "rules";
type ByKind = { run: RunExport; evals: EvalsExport; index: IndexExport; rules: RulesExport };

const SAFE_FILE = /^[a-z0-9][a-z0-9/_.-]*\.json$/;

export class DataError extends Error {}

// Full schema validation runs in CI (scripts/validate-data.mjs). In the browser, check the
// document kind and version so a wrong or stale file fails loudly instead of rendering half.
export async function load<K extends Kind>(file: string, kind: K): Promise<ByKind[K]> {
  if (!SAFE_FILE.test(file) || file.includes("..")) throw new DataError(`Not a data file: ${file}`);
  const response = await fetch(`/data/${file}`, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new DataError(`Could not load ${file} (HTTP ${String(response.status)})`);
  const doc: unknown = await response.json();
  if (typeof doc !== "object" || doc === null) throw new DataError(`${file} is not a JSON object`);
  const { kind: actual, schema_version: version } = doc as { kind?: unknown; schema_version?: unknown };
  if (actual !== kind || version !== 1) throw new DataError(`${file}: expected a ${kind} document, version 1`);
  return doc as ByKind[K];
}
