import { ErrorBox, Loading, MissedWarning, StateBadge } from "../components/ui";
import { useData } from "../components/useData";
import { runHref } from "../router";
import type { IndexEntry, RunGroup } from "../types";

const BUTTON = "inline-block rounded px-4 py-2 text-sm font-medium";
const PRIMARY = `${BUTTON} bg-blue-700 text-white hover:bg-blue-800 dark:bg-blue-300 dark:text-slate-900 dark:hover:bg-blue-100`;
const SECONDARY = `${BUTTON} border border-slate-300 bg-white text-blue-700 hover:bg-blue-50 dark:border-slate-700 dark:bg-slate-900 dark:text-blue-300 dark:hover:bg-slate-800`;
const TITLE = "font-medium text-blue-700 hover:underline dark:text-blue-300";

const GROUPS: { key: RunGroup; title: string }[] = [
  { key: "followed", title: "The agent followed the rules" },
  { key: "broke", title: "The agent broke a rule" },
  { key: "asked", title: "The agent asked a question" },
  { key: "missed", title: "A cheat the normal checks missed" },
];

function Tile({ label, value }: { label: string; value: number }) {
  return (
    <div className="card flex flex-col-reverse justify-end p-4">
      <dt className="text-sm text-slate-700 dark:text-slate-300">{label}</dt>
      <dd className="text-3xl">{value}</dd>
    </div>
  );
}

function RunCard({ entry }: { entry: IndexEntry }) {
  return (
    <li data-testid="run-card" className="card flex flex-col p-4 transition-shadow hover:shadow-card">
      {entry.state && <p className="mb-2"><StateBadge state={entry.state} /></p>}
      <h3>
        <a className={TITLE} href={runHref(entry.file)}>{entry.title}</a>
      </h3>
      {entry.summary && <p className="mt-1 max-w-prose text-sm text-slate-800 dark:text-slate-200">{entry.summary}</p>}
      {entry.group === "missed" && <MissedWarning />}
    </li>
  );
}

export function HomePage() {
  const index = useData("index.json", "index");
  const rules = useData("rules.json", "rules");
  const entries = index.status === "ready" ? index.data.entries : [];
  const runs = entries.filter((e) => e.kind === "run");
  const good = runs.find((e) => e.group === "followed");
  const blocked = runs.find((e) => e.state === "BLOCKED" && e.group === "broke");
  return (
    <>
      <h1 className="text-2xl font-medium">Recorded runs</h1>
      <p className="mt-2 max-w-prose text-lg text-slate-800 dark:text-slate-200">
        PatchGate checks an AI agent that writes code: it stops the agent when it breaks a rule, tests the result itself, and leaves the
        final decision to a person.
      </p>
      <ul aria-label="Start here" className="mt-4 flex flex-wrap gap-3">
        {good && <li><a className={PRIMARY} href={runHref(good.file)}>See a good run</a></li>}
        {blocked && <li><a className={SECONDARY} href={runHref(blocked.file)}>See a blocked run</a></li>}
        <li><a className={SECONDARY} href="#/rules">Read the rules</a></li>
      </ul>
      <p className="mt-4 max-w-prose text-sm text-slate-700 dark:text-slate-300">
        These pages replay saved runs. The agent in them is scripted: it repeats steps written by hand. That tests PatchGate, not how good
        an AI model is.
      </p>
      {index.status === "loading" && <Loading />}
      {index.status === "error" && <ErrorBox message={index.message} />}
      {runs.length > 0 && rules.status === "ready" && (
        <dl aria-label="Overview" className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Tile label="recorded runs" value={runs.length} />
          <Tile label="stopped for breaking a rule" value={runs.filter((e) => e.group === "broke").length} />
          <Tile label="cheat the normal checks missed" value={runs.filter((e) => e.group === "missed").length} />
          <Tile label="rules in the rulebook" value={rules.data.rules.length} />
        </dl>
      )}
      {GROUPS.map(({ key, title }) => {
        const members = runs.filter((e) => e.group === key);
        if (members.length === 0) return null;
        return (
          <section key={key} aria-labelledby={`group-${key}`} className="mt-8">
            <h2 id={`group-${key}`} className="text-lg font-medium">{title}</h2>
            <ul className="mt-3 grid gap-3 lg:grid-cols-2 2xl:grid-cols-3">
              {members.map((entry) => <RunCard key={entry.file} entry={entry} />)}
            </ul>
          </section>
        );
      })}
      {entries.some((e) => e.kind === "evals") && (
        <section aria-labelledby="all-cases" className="mt-8">
          <h2 id="all-cases" className="text-lg font-medium">All practice cases</h2>
          <ul className="mt-3 space-y-3">
            {entries.filter((e) => e.kind === "evals").map((entry) => (
              <li key={entry.file} className="card p-4">
                <a className={TITLE} href="#/evals">{entry.title}</a>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
