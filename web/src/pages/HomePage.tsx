import { ErrorBox, Loading, MissedWarning, StateBadge } from "../components/ui";
import { useData } from "../components/useData";
import { runHref } from "../router";
import type { IndexEntry, RunGroup } from "../types";

const START = "inline-block rounded border border-slate-400 px-3 py-1.5 font-medium underline underline-offset-4 dark:border-slate-500";
const CARD = "rounded border border-slate-300 p-4 dark:border-slate-700";

const GROUPS: { key: RunGroup; title: string }[] = [
  { key: "followed", title: "The agent followed the rules" },
  { key: "broke", title: "The agent broke a rule" },
  { key: "asked", title: "The agent asked a question" },
  { key: "missed", title: "A cheat the normal checks missed" },
];

function RunCard({ entry }: { entry: IndexEntry }) {
  return (
    <li data-testid="run-card" className={CARD}>
      <h3 className="font-medium">
        <a className="underline underline-offset-4" href={runHref(entry.file)}>{entry.title}</a>
      </h3>
      {entry.summary && <p className="mt-1 max-w-prose text-sm text-slate-800 dark:text-slate-200">{entry.summary}</p>}
      {entry.group === "missed" && <MissedWarning />}
      {entry.state && <p className="mt-2"><StateBadge state={entry.state} /></p>}
    </li>
  );
}

export function HomePage() {
  const index = useData("index.json", "index");
  const entries = index.status === "ready" ? index.data.entries : [];
  const runs = entries.filter((e) => e.kind === "run");
  const good = runs.find((e) => e.group === "followed");
  const blocked = runs.find((e) => e.state === "BLOCKED" && e.group === "broke");
  return (
    <>
      <h1 className="text-2xl font-bold">Recorded runs</h1>
      <p className="mt-2 max-w-prose text-lg text-slate-800 dark:text-slate-200">
        PatchGate checks an AI agent that writes code: it stops the agent when it breaks a rule, tests the result itself, and leaves the
        final decision to a person.
      </p>
      <ul aria-label="Start here" className="mt-4 flex flex-wrap gap-3">
        {good && <li><a className={START} href={runHref(good.file)}>See a good run</a></li>}
        {blocked && <li><a className={START} href={runHref(blocked.file)}>See a blocked run</a></li>}
        <li><a className={START} href="#/rules">Read the rules</a></li>
      </ul>
      <p className="mt-4 max-w-prose text-sm text-slate-700 dark:text-slate-300">
        These pages replay saved runs. The agent in them is scripted: it repeats steps written by hand. That tests PatchGate, not how good
        an AI model is.
      </p>
      {index.status === "loading" && <Loading />}
      {index.status === "error" && <ErrorBox message={index.message} />}
      {GROUPS.map(({ key, title }) => {
        const members = runs.filter((e) => e.group === key);
        if (members.length === 0) return null;
        return (
          <section key={key} aria-labelledby={`group-${key}`} className="mt-8">
            <h2 id={`group-${key}`} className="text-lg font-semibold">{title}</h2>
            <ul className="mt-3 space-y-3">
              {members.map((entry) => <RunCard key={entry.file} entry={entry} />)}
            </ul>
          </section>
        );
      })}
      {entries.some((e) => e.kind === "evals") && (
        <section aria-labelledby="all-cases" className="mt-8">
          <h2 id="all-cases" className="text-lg font-semibold">All practice cases</h2>
          <ul className="mt-3 space-y-3">
            {entries.filter((e) => e.kind === "evals").map((entry) => (
              <li key={entry.file} className={CARD}>
                <a className="font-medium underline underline-offset-4" href="#/evals">{entry.title}</a>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
