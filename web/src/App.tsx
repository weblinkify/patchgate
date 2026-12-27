import { useEffect, type ReactNode } from "react";
import { EvalsPage } from "./pages/EvalsPage";
import { HomePage } from "./pages/HomePage";
import { RulesPage } from "./pages/RulesPage";
import { RunPage } from "./pages/RunPage";
import { useRoute } from "./router";
import { REPO_URL } from "./types";

const NAV: { label: string; href: string; pages: string[]; icon: ReactNode }[] = [
  { label: "Runs", href: "#/", pages: ["home", "run"], icon: <path d="M4 5h16M4 12h16M4 19h10" /> },
  { label: "Evals", href: "#/evals", pages: ["evals"], icon: <path d="M5 20V10M12 20V4M19 20v-7" /> },
  { label: "Rules", href: "#/rules", pages: ["rules"], icon: <path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6l7-3zM9 12l2 2 4-4" /> },
  { label: "Source", href: REPO_URL, pages: [], icon: <path d="M9 8l-4 4 4 4M15 8l4 4-4 4" /> },
];

function Icon({ children, className }: { children: ReactNode; className: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={className}>
      {children}
    </svg>
  );
}

export function App() {
  const route = useRoute();
  useEffect(() => {
    const titles = { home: "Recorded runs", run: "Recorded run", evals: "Evals", rules: "Rules", missing: "Not found" };
    document.title = `PatchGate · ${titles[route.page]}`;
  }, [route.page]);

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-30 focus:rounded focus:bg-white focus:p-2 dark:focus:bg-slate-900"
        onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>
        Skip to content
      </a>
      <header className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-slate-300 bg-white px-4 py-3 md:sticky md:top-0 md:z-20 md:h-bar md:flex-nowrap md:px-8 md:py-0 dark:border-slate-700 dark:bg-slate-900">
        <a href="#/" className="flex items-center gap-2 text-lg font-medium">
          <Icon className="h-6 w-6 text-blue-600 dark:text-blue-300">{NAV[2]?.icon}</Icon>
          PatchGate
        </a>
        <p data-testid="recorded-label" className="rounded-full bg-blue-50 px-3 py-1 text-xs font-medium text-blue-800 sm:ml-auto dark:bg-blue-950 dark:text-blue-100">
          Recorded run · a replay of saved data, nothing here is live
        </p>
      </header>
      <div className="flex flex-1 flex-col md:flex-row">
        <nav aria-label="Main" className="sticky top-0 z-10 flex h-bar items-center gap-1 overflow-x-auto border-b border-slate-300 bg-white px-2 md:top-bar md:h-[calc(100dvh-var(--spacing-bar))] md:w-56 md:shrink-0 md:flex-col md:items-stretch md:overflow-y-auto md:border-b-0 md:border-r md:p-4 dark:border-slate-700 dark:bg-slate-900">
          {NAV.map(({ label, href, pages, icon }) => {
            const active = pages.includes(route.page);
            return (
              <a key={label} href={href} aria-current={active ? "page" : undefined}
                className={`flex items-center gap-1.5 rounded-full px-3 py-2 md:gap-3 md:px-4 text-sm font-medium ${active ? "bg-blue-50 text-blue-800 dark:bg-blue-950 dark:text-blue-100" : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"}`}>
                <Icon className="h-4 w-4 shrink-0 md:h-5 md:w-5">{icon}</Icon>
                {label}
              </a>
            );
          })}
        </nav>
        <div className="min-w-0 flex-1">
          <main id="main" tabIndex={-1} className="max-w-screen-2xl px-4 py-6 focus:outline-none md:px-8">
            {route.page === "home" && <HomePage />}
            {route.page === "run" && <RunPage file={route.file} />}
            {route.page === "evals" && <EvalsPage />}
            {route.page === "rules" && <RulesPage id={route.id} />}
            {route.page === "missing" && (
              <p>
                Page not found. <a className="link" href="#/">Back to the recorded runs</a>.
              </p>
            )}
          </main>
          <footer className="max-w-screen-2xl px-4 pb-8 text-xs text-slate-700 md:px-8 dark:text-slate-400">
            <p className="max-w-prose">
              Static site. Data made by <code>patchgate export</code> and secret-scanned before it was committed. The agent never runs here.
            </p>
          </footer>
        </div>
      </div>
    </div>
  );
}
