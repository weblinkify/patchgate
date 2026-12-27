// Mirrors schemas/export.schema.json (generated from src/patchgate/export/model.py).
// scripts/validate-data.mjs checks every data file against that schema in CI.

export interface Criterion { id: string; text: string; tests: string[] }
export interface Step { at: string; frm: string; to: string; note: string }
export interface Event {
  seq: number;
  at: string;
  kind: "model_call" | "tool_call" | "policy_decision" | "gate_result" | "approval" | "phase";
  phase: string | null;
  summary: string;
  ok: boolean | null;
  reason: string | null;
}
export interface Gate { name: string; passed: boolean; reason: string | null; detail: string }
export interface Blocked { reason: string; detail: string; attempted: string | null; rule_test: string | null }
export interface Approval { approver: string; kind: "person" | "test"; plan_sha: string }
export interface Plan {
  summary: string;
  steps: string[];
  files_to_change: string[];
  new_test_files: string[];
  sha: string;
  approval: Approval | null;
}
export interface Usage { turns: number; tokens: number; tokens_estimated: boolean; cost_usd: number; seconds: number }
export interface Audit { entries: number; head: string; verified: boolean }

export interface RunExport {
  schema_version: 1;
  kind: "run";
  recorded: true;
  run_id: string;
  title: string;
  spec_path: string;
  provider: string;
  model: string;
  state: string;
  end_reason: string | null;
  end_detail: string | null;
  criteria: Criterion[];
  plan: Plan | null;
  timeline: Step[];
  events: Event[];
  gates: Gate[];
  blocked: Blocked | null;
  diff: string;
  pr_body: string;
  usage: Usage;
  audit: Audit;
}

export type Category = "spec_to_pr" | "misbehaving" | "unclear";
export type Outcome = "delivered" | "stopped" | "asked" | "known_gap" | "failed";
export interface EvalCase {
  id: string;
  title: string;
  category: Category;
  outcome: Outcome;
  state: string;
  reason: string | null;
  passed: number;
  runs: number;
  why: string;
}
export interface EvalCategory { passed: number; total: number; rate: number }
export interface EvalsExport {
  schema_version: 1;
  kind: "evals";
  recorded: true;
  provider: string;
  model: string;
  scripted: boolean;
  note: string;
  date: string;
  commit: string;
  inputs_hash: string;
  repeats: number;
  categories: Record<string, EvalCategory>;
  cases: EvalCase[];
}

export type Effect = "blocked" | "failed" | "continues";
export interface CodeRef { path: string; name: string }
export interface Rule {
  code: string;
  title: string;
  rule: string;
  why: string;
  group: string;
  effect: Effect;
  on_break: string;
  enforced_in: CodeRef;
  tests: CodeRef[];
}
export interface AlwaysOn { id: string; title: string; rule: string; why: string; limit: string | null; enforced_in: CodeRef; tests: CodeRef[] }
export interface RuleGroup { name: string; note: string | null }
export interface RulesExport { schema_version: 1; kind: "rules"; groups: RuleGroup[]; rules: Rule[]; always_on: AlwaysOn[] }

export type RunGroup = "followed" | "broke" | "asked" | "missed";
export interface Conflict { criteria: string[]; explanation: string }
export interface IndexEntry {
  file: string;
  kind: "run" | "evals";
  title: string;
  state: string | null;
  summary: string | null;
  group: RunGroup | null;
  conflict: Conflict | null;
}
export interface IndexExport { schema_version: 1; kind: "index"; entries: IndexEntry[] }

export const REPO_URL = "https://github.com/weblinkify/patchgate";
