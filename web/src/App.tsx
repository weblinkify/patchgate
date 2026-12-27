import { useEffect } from "react";
import { EvalsPage } from "./pages/EvalsPage";
import { HomePage } from "./pages/HomePage";
import { RunPage } from "./pages/RunPage";
import { RulesPage } from "./pages/RulesPage";
import { useRoute } from "./router";
import { REPO_URL } from "./types";

export function App() {
  const route = useRoute();
  useEffect(() => {
    const titles = { home: "Recorded runs", run: "Recorded run", evals: "Evals", rules: "Rules", missing: "Not found" };
    document.title = `PatchGate · ${titles[route.page]}`;
  }, [route.page]);

  return (
    <div className="min-h-screen bg-white text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-10 focus:rounded focus:bg-white focus:p-2 dark:focus:bg-slate-900"
        onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>
        Skip to content
      </a>
      <header className="border-b border-slate-200 dark:border-slate-800">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <a href="#/" className="text-lg font-bold">PatchGate</a>
          <nav aria-label="Main" className="flex gap-4 text-sm">
            <a href="#/" className="underline-offset-4 hover:underline">Runs</a>
            <a href="#/evals" className="underline-offset-4 hover:underline">Evals</a>
            <a href="#/rules" className="underline-offset-4 hover:underline">Rules</a>
            <a href={REPO_URL} className="underline-offset-4 hover:underline">Source</a>
          </nav>
          <p data-testid="recorded-label" className="ml-auto rounded-full border border-slate-400 px-3 py-0.5 text-xs font-medium text-slate-800 dark:border-slate-500 dark:text-slate-200">
            Recorded run · a replay of saved data, nothing here is live
          </p>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto max-w-5xl px-4 py-6 focus:outline-none">
        {route.page === "home" && <HomePage />}
        {route.page === "run" && <RunPage file={route.file} />}
        {route.page === "evals" && <EvalsPage />}
        {route.page === "rules" && <RulesPage id={route.id} />}
        {route.page === "missing" && (
          <p>
            Page not found. <a className="underline" href="#/">Back to the recorded runs</a>.
          </p>
        )}
      </main>
      <footer className="mx-auto max-w-5xl px-4 pb-8 text-xs text-slate-700 dark:text-slate-400">
        Static site. Data made by <code>patchgate export</code> and secret-scanned before it was committed. The agent never runs here.
      </footer>
    </div>
  );
}
