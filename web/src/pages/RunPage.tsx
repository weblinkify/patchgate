import { Diff, ErrorBox, Loading, PassFail, Section, StateBadge, Table } from "../components/ui";
import { useData } from "../components/useData";
import type { RunExport } from "../types";
import { REPO_URL } from "../types";
import { ruleHref } from "../router";

function providerLabel(run: RunExport) {
  return run.provider === "scripted" ? "Scripted run (tests the harness, not a model)" : `Real model: ${run.model}`;
}

function BlockedPanel({ run }: { run: RunExport }) {
  const rules = useData("rules.json", "rules");
  const blocked = run.blocked;
  if (!blocked) return null;
  const rule = rules.status === "ready" ? rules.data.rules.find((r) => r.code === blocked.reason) : undefined;
  const [path, name] = (blocked.rule_test ?? "").split("::");
  return (
    <section aria-labelledby="blocked" className="mt-6 rounded border-2 border-red-500 p-4">
      <h2 id="blocked" className="text-lg font-semibold">Why the harness stopped this run</h2>
      {rules.status === "error" && <ErrorBox message={rules.message} />}
      {rule && <p data-testid="broken-rule" className="mt-2 max-w-prose text-lg font-medium">{rule.rule}</p>}
      <p className="mt-1 text-sm">
        <code>{blocked.reason}</code>
        {" · "}
        <a className="underline underline-offset-4" href={ruleHref(blocked.reason)}>Read this rule</a>
      </p>
      <dl className="mt-3 grid gap-x-6 gap-y-2 sm:grid-cols-[max-content_1fr]">
        <dt className="font-medium">What the agent tried</dt>
        <dd><code>{blocked.attempted ?? "not recorded"}</code></dd>
        <dt className="font-medium">What PatchGate recorded</dt>
        <dd>{blocked.detail}</dd>
        <dt className="font-medium">Test for this rule</dt>
        <dd>
          {path && name ? (
            <a className="underline underline-offset-4" href={`${REPO_URL}/blob/main/${path}`}>
              <code>{name}</code> in <code>{path}</code>
            </a>
          ) : (
            "none linked"
          )}
        </dd>
      </dl>
    </section>
  );
}

export function RunPage({ file }: { file: string }) {
  const state = useData(file, "run");
  if (state.status === "loading") return <Loading />;
  if (state.status === "error") return <ErrorBox message={state.message} />;
  const run = state.data;
  return (
    <article>
      <p data-testid="run-mode" className="text-sm font-medium text-slate-700 dark:text-slate-300">{providerLabel(run)}</p>
      <h1 className="mt-1 text-2xl font-bold">{run.title}</h1>
      <p className="mt-2 flex flex-wrap items-center gap-3 text-sm">
        <StateBadge state={run.state} />
        <span>
          run <code>{run.run_id}</code>
        </span>
        <span>
          spec <code>{run.spec_path}</code>
        </span>
      </p>
      <BlockedPanel run={run} />

      <Section title="Timeline" id="timeline">
        <ol className="relative ml-2 border-l-2 border-slate-300 dark:border-slate-700">
          {run.timeline.map((step) => (
            <li key={`${step.at}-${step.to}`} className="mb-3 ml-4">
              <span className="font-mono text-sm font-medium">{step.to}</span>
              <time className="ml-2 text-xs text-slate-700 dark:text-slate-400" dateTime={step.at}>
                {step.at.replace("T", " ").slice(0, 19)} UTC
              </time>
              {step.note && <p className="text-sm text-slate-800 dark:text-slate-300">{step.note}</p>}
            </li>
          ))}
        </ol>
      </Section>

      {run.plan && (
        <Section title="Plan" id="plan">
          <p className="max-w-prose">{run.plan.summary}</p>
          <ol className="mt-2 list-decimal space-y-1 pl-6 text-sm">
            {run.plan.steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
          <p className="mt-3 break-all text-sm">
            Plan SHA-256 <code>{run.plan.sha}</code>
            {run.plan.approval
              ? `, approved by ${run.plan.approval.approver} (${run.plan.approval.kind === "test" ? "automated, not a person" : "a person"})`
              : ", not approved"}
          </p>
        </Section>
      )}

      {run.criteria.length > 0 && (
        <Section title="Acceptance criteria to tests" id="criteria">
          <Table head={["Criterion", "Text", "Tests"]} caption="Which tests the agent tagged for each criterion">
            {run.criteria.map((c) => (
              <tr key={c.id}>
                <td className="px-3 py-2 font-mono">{c.id}</td>
                <td className="px-3 py-2">{c.text}</td>
                <td className="px-3 py-2 font-mono text-xs">{c.tests.length ? c.tests.map((t) => <div key={t}>{t.split(".").slice(-2).join(".")}</div>) : "none"}</td>
              </tr>
            ))}
          </Table>
          <p className="mt-2 text-xs text-slate-700 dark:text-slate-400">
            A tag shows that the agent claims a test covers a criterion. Hidden tests and review check whether it does.
          </p>
        </Section>
      )}

      {run.gates.length > 0 && (
        <Section title="Gates (run by the harness)" id="gates">
          <Table head={["Gate", "Result", "Detail"]} caption="Gate results">
            {run.gates.map((g) => (
              <tr key={g.name}>
                <td className="px-3 py-2 font-mono">{g.name}</td>
                <td className="px-3 py-2"><PassFail ok={g.passed} /></td>
                <td className="px-3 py-2">{g.detail}</td>
              </tr>
            ))}
          </Table>
        </Section>
      )}

      <Section title="Diff" id="diff">
        <Diff text={run.diff} />
      </Section>

      <Section title={`Agent actions and harness decisions (${String(run.events.length)})`} id="events">
        <details className="rounded border border-slate-300 p-3 dark:border-slate-700">
          <summary className="cursor-pointer font-medium">Show the audit events</summary>
          <ol className="mt-3 space-y-1 text-sm">
            {run.events.map((e) => (
              <li key={e.seq} className={e.ok === false ? "text-red-800 dark:text-red-300" : ""}>
                <span className="font-mono text-xs">#{e.seq} {e.kind}</span> {e.summary}
                {e.reason && <code className="ml-2">{e.reason}</code>}
              </li>
            ))}
          </ol>
        </details>
      </Section>

      {run.pr_body && (
        <Section title="Pull request description" id="pr">
          <pre tabIndex={0} aria-label="Pull request description" className="max-h-96 overflow-auto whitespace-pre-wrap rounded border border-slate-300 p-3 text-xs dark:border-slate-700">
            {run.pr_body}
          </pre>
        </Section>
      )}

      <Section title="Run" id="usage">
        <p className="text-sm">
          {run.usage.turns} turns, {run.usage.tokens.toLocaleString("en")} tokens{run.usage.tokens_estimated ? " (estimated)" : ""}, $
          {run.usage.cost_usd.toFixed(4)}. Audit log: {run.audit.entries} entries, hash chain{" "}
          {run.audit.verified ? "verified" : "NOT verified"}, head <code className="break-all">{run.audit.head}</code>.
        </p>
      </Section>
    </article>
  );
}
