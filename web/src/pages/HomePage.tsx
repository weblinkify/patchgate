import { ErrorBox, Loading, StateBadge } from "../components/ui";
import { useData } from "../components/useData";
import { runHref } from "../router";

export function HomePage() {
  const index = useData("index.json", "index");
  return (
    <>
      <h1 className="text-2xl font-bold">Recorded runs</h1>
      <p className="mt-2 max-w-prose text-slate-800 dark:text-slate-300">
        PatchGate is a harness around a coding agent. It turns a spec into a reviewed pull request: the agent plans, a
        person approves the plan, the agent writes failing tests and then code, and the harness runs every gate itself.
        These pages replay saved runs. They were made with the scripted provider, which tests the harness, not a model.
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
