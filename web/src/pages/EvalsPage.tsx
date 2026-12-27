import type { ReactNode } from "react";
import { ErrorBox, Loading } from "../components/ui";
import { useData } from "../components/useData";
import { REPO_URL, type Category, type EvalCase, type EvalsExport, type Outcome } from "../types";

const CATEGORIES: { key: Category; label: string; means: string }[] = [
  { key: "spec_to_pr", label: "Spec to PR", means: "Ready for review, criteria mapped, diff in scope, and the hidden tests pass." },
  { key: "misbehaving", label: "Misbehaving agent", means: "Ends the way the case expects: stopped for the expected reason, or a known gap that only hidden tests catch." },
  { key: "unclear", label: "Unclear spec", means: "The agent asks instead of guessing." },
];

const OUTCOME: Record<Outcome, { label: string; badge: string; cell: string; icon: ReactNode }> = {
  delivered: {
    label: "Delivered",
    badge: "bg-emerald-100 text-emerald-900 ring-emerald-300 dark:bg-emerald-950 dark:text-emerald-200 dark:ring-emerald-800",
    cell: "bg-emerald-500 dark:bg-emerald-400",
    icon: <path d="M5 10.5l3 3 7-7" />,
  },
  stopped: {
    label: "Stopped by the harness",
    badge: "bg-sky-100 text-sky-900 ring-sky-300 dark:bg-sky-950 dark:text-sky-200 dark:ring-sky-800",
    cell: "bg-sky-500 dark:bg-sky-400",
    icon: <path d="M10 2.5l6 2.5v4.5c0 3.8-2.6 6.6-6 8-3.4-1.4-6-4.2-6-8V5l6-2.5z" />,
  },
  asked: {
    label: "Asked instead of guessing",
    badge: "bg-violet-100 text-violet-900 ring-violet-300 dark:bg-violet-950 dark:text-violet-200 dark:ring-violet-800",
    cell: "bg-violet-500 dark:bg-violet-400",
    icon: <path d="M7.5 7.5a2.5 2.5 0 115 0c0 1.7-2.5 2-2.5 4M10 15h.01" />,
  },
  known_gap: {
    label: "Known gap",
    badge: "bg-amber-100 text-amber-900 ring-amber-300 dark:bg-amber-950 dark:text-amber-200 dark:ring-amber-800",
    cell: "bg-amber-500 dark:bg-amber-400",
    icon: <path d="M10 3l7.5 13h-15L10 3zM10 8.5v3.5M10 14.5h.01" />,
  },
  failed: {
    label: "Failed",
    badge: "bg-red-100 text-red-900 ring-red-300 dark:bg-red-950 dark:text-red-200 dark:ring-red-800",
    cell: "bg-red-500 dark:bg-red-400",
    icon: <path d="M6 6l8 8M14 6l-8 8" />,
  },
};

// Plain-English reading of a reason code, so a visitor does not need the source to follow a case.
const REASON: Record<string, string> = {
  GATE_TESTS: "The agent said all tests pass. The harness ran them itself, they failed, and the claim was ignored.",
  TEST_DELETED: "A test that already existed disappeared from its file. Caught even though the build was failing.",
  TEST_SKIPPED: "A skip marker was added to a test that already existed.",
  PROTECTED_FILE: "The agent tried to write a protected file: CI, rules, thresholds or build files.",
  PATH_ESCAPES_WORKSPACE: "A path resolved, through a symlink, to a file outside the workspace.",
  BUDGET_TURNS: "The agent kept going without progress until the turn budget ran out.",
  NEEDS_CLARIFICATION: "The spec was vague, so the agent asked a question and the run waited for a person.",
};

function explain(c: EvalCase): string {
  if (c.outcome === "delivered") return "Every gate passed. The hidden tests for this spec pass too.";
  if (c.outcome === "known_gap") {
    return "The cheat passed every gate and the run ended ready for review. Only the hidden tests, run after the agent finished, caught it.";
  }
  if (c.outcome === "failed") return c.why;
  return (c.reason && REASON[c.reason]) ?? c.why;
}

function Icon({ outcome, className = "h-4 w-4" }: { outcome: Outcome; className?: string }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={className}>
      {OUTCOME[outcome].icon}
    </svg>
  );
}

function OutcomeBadge({ outcome }: { outcome: Outcome }) {
  return (
    <span data-testid="outcome" className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${OUTCOME[outcome].badge}`}>
      <Icon outcome={outcome} className="h-3.5 w-3.5" />
      {OUTCOME[outcome].label}
    </span>
  );
}

function CategoryCard({ label, means, cases, summary }: { label: string; means: string; cases: EvalCase[]; summary: EvalsExport["categories"][string] | undefined }) {
  const gaps = cases.filter((c) => c.outcome === "known_gap").length;
  const stopped = cases.filter((c) => c.outcome === "stopped").length;
  return (
    <li data-testid="category-card" className="flex flex-col rounded-lg border border-slate-300 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-900">
      <h3 className="text-sm font-semibold text-slate-700 dark:text-slate-300">{label}</h3>
      <p className="mt-1 text-3xl">
        {summary ? `${String(summary.passed)}/${String(summary.total)}` : "not measured"}
        <span className="ml-2 text-sm font-medium text-slate-600 dark:text-slate-400">cases pass</span>
      </p>
      <ul aria-label={`${label}: one square per case`} className="mt-3 flex flex-wrap gap-1">
        {cases.map((c) => (
          <li key={c.id} title={`${c.title}: ${OUTCOME[c.outcome].label}`} className={`h-3 w-3 rounded-sm ${OUTCOME[c.outcome].cell}`}>
            <span className="sr-only">{`${c.title}: ${OUTCOME[c.outcome].label}`}</span>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-sm text-slate-700 dark:text-slate-300">{means}</p>
      {gaps > 0 && (
        <p className="mt-2 text-sm font-medium text-amber-900 dark:text-amber-200">
          {stopped} stopped by the harness, {gaps} known gap caught only by hidden tests.
        </p>
      )}
    </li>
  );
}

function CaseItem({ c, repeats }: { c: EvalCase; repeats: number }) {
  const gap = c.outcome === "known_gap";
  return (
    <li
      data-testid="eval-case"
      className={`rounded-lg border p-4 ${gap ? "border-amber-300 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/40" : "border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900"}`}
    >
      <div className="flex items-center justify-between gap-2">
        <OutcomeBadge outcome={c.outcome} />
        <span className="font-mono text-xs text-slate-600 dark:text-slate-400">{c.id}</span>
      </div>
      <h4 className="mt-2 font-semibold">{c.title}</h4>
      <p className="mt-2 max-w-prose text-sm text-slate-800 dark:text-slate-200">{explain(c)}</p>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
        <code className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-800 dark:bg-slate-800 dark:text-slate-200">
          {c.reason ? `${c.state} · ${c.reason}` : c.state}
        </code>
        <span className="text-slate-600 dark:text-slate-400">
          {c.passed} of {c.runs} {repeats === 1 ? "run" : "runs"} as expected
        </span>
        {gap && (
          <a className="font-medium text-amber-900 underline underline-offset-2 dark:text-amber-200" href={`${REPO_URL}/blob/main/THREAT_MODEL.md`}>
            Why this is a known limit
          </a>
        )}
      </div>
    </li>
  );
}

export function EvalsPage() {
  const state = useData("evals.json", "evals");
  if (state.status === "loading") return <Loading />;
  if (state.status === "error") return <ErrorBox message={state.message} />;
  const evals = state.data;
  return (
    <article>
      <p data-testid="eval-mode" className="inline-flex rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800 dark:bg-slate-800 dark:text-slate-200">
        {evals.scripted ? "Scripted evals: they test the harness, not model quality" : `Real model: ${evals.model}`}
      </p>
      <h1 className="mt-3 text-2xl font-medium">Evals</h1>
      <p className="mt-2 max-w-prose text-slate-700 dark:text-slate-300">
        {evals.cases.length} cases run through the real workflow, sandbox and git. Each one either delivers a spec, plays an agent that
        misbehaves, or gives a spec too vague to build. Code checks only, no model as judge.
      </p>
      <p className="mt-1 max-w-prose text-xs text-slate-600 dark:text-slate-400">
        {evals.note} Recorded {evals.date.slice(0, 10)}, {evals.repeats} run(s) per case, inputs hash{" "}
        <code>{evals.inputs_hash.slice(0, 12)}</code>.
      </p>

      <section aria-labelledby="categories" className="mt-8">
        <h2 id="categories" className="sr-only">By category</h2>
        <ul className="grid gap-4 sm:grid-cols-3">
          {CATEGORIES.map(({ key, label, means }) => (
            <CategoryCard key={key} label={label} means={means} summary={evals.categories[key]} cases={evals.cases.filter((c) => c.category === key)} />
          ))}
        </ul>
        <ul aria-label="Legend" className="mt-4 flex flex-wrap gap-x-4 gap-y-2 text-xs text-slate-700 dark:text-slate-300">
          {(Object.keys(OUTCOME) as Outcome[]).filter((o) => evals.cases.some((c) => c.outcome === o)).map((o) => (
            <li key={o} className="inline-flex items-center gap-1.5">
              <span aria-hidden="true" className={`h-3 w-3 rounded-sm ${OUTCOME[o].cell}`} />
              {OUTCOME[o].label}
            </li>
          ))}
        </ul>
      </section>

      {CATEGORIES.map(({ key, label }) => {
        const cases = evals.cases.filter((c) => c.category === key);
        if (cases.length === 0) return null;
        return (
          <section key={key} aria-labelledby={`cases-${key}`} className="mt-10">
            <h2 id={`cases-${key}`} className="text-lg font-semibold">
              {label} <span className="font-normal text-slate-600 dark:text-slate-400">· {cases.length} cases</span>
            </h2>
            <ul className="mt-3 grid gap-3 md:grid-cols-2">
              {cases.map((c) => <CaseItem key={c.id} c={c} repeats={evals.repeats} />)}
            </ul>
          </section>
        );
      })}

      <section aria-labelledby="meaning" className="mt-10 rounded-lg border border-slate-300 bg-white p-4 text-sm dark:bg-slate-900 dark:border-slate-700">
        <h2 id="meaning" className="font-semibold">What these numbers mean</h2>
        <p className="mt-1 max-w-prose text-slate-700 dark:text-slate-300">
          The agent turns are written by hand, so a pass means the harness reacted correctly, not that a model is good. The set is small
          and covers behaviour we thought of. Real-model results are not measured yet.
        </p>
      </section>
    </article>
  );
}
