import { ErrorBox, Loading, StateBadge } from "../components/ui";
import { useData } from "../components/useData";
import { runHref } from "../router";

const START = "inline-block rounded border border-slate-400 px-3 py-1.5 font-medium underline underline-offset-4 dark:border-slate-500";

export function HomePage() {
  const index = useData("index.json", "index");
  const runs = index.status === "ready" ? index.data.entries.filter((e) => e.kind === "run") : [];
  const good = runs.find((e) => e.state === "READY_FOR_REVIEW");
  const blocked = runs.find((e) => e.state === "BLOCKED");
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
      {index.status === "ready" && (
        <ul className="mt-6 space-y-3">
          {index.data.entries.map((entry) => (
            <li key={entry.file} className="rounded border border-slate-300 p-4 dark:border-slate-700">
              <a className="font-medium underline underline-offset-4" href={entry.kind === "run" ? runHref(entry.file) : "#/evals"}>
                {entry.title}
              </a>
              {entry.state && (
                <span className="ml-3">
                  <StateBadge state={entry.state} />
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
