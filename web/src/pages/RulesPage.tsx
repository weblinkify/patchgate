import { useEffect, useState } from "react";
import { ErrorBox, Loading } from "../components/ui";
import { useData } from "../components/useData";
import { REPO_URL, type AlwaysOn, type CodeRef, type Effect, type Rule } from "../types";

const EDGE: Record<Effect, string> = {
  blocked: "border-l-red-500 dark:border-l-red-500",
  failed: "border-l-amber-500 dark:border-l-amber-500",
  continues: "border-l-sky-500 dark:border-l-sky-500",
};
const MUTED = "text-slate-700 dark:text-slate-300";

function matches(query: string, ...texts: (string | null)[]) {
  const text = texts.join(" ").toLowerCase();
  return query.toLowerCase().split(/\s+/).every((word) => text.includes(word));
}

function CodeLinks({ label, refs }: { label: string; refs: CodeRef[] }) {
  return (
    <>
      <dt className="font-medium">{label}</dt>
      <dd className="min-w-0 space-y-1">
        {refs.map((r) => (
          <a key={`${r.path}-${r.name}`} className="link block break-all" href={`${REPO_URL}/blob/main/${r.path}`}>
            <code>{r.name}</code>
          </a>
        ))}
      </dd>
    </>
  );
}

function Card({ id, selected, item, edge, result }: { id: string; selected: boolean; item: Rule | AlwaysOn; edge: string; result: [string, string] | null }) {
  return (
    <li
      id={`rule-${id}`}
      tabIndex={-1}
      data-testid="rule"
      aria-current={selected ? "true" : undefined}
      className={`rounded-lg border border-l-4 p-4 ${edge} ${selected ? "border-blue-600 bg-blue-50 dark:border-blue-400 dark:bg-blue-950/40" : "border-slate-300 bg-white dark:border-slate-700 dark:bg-slate-900"}`}
    >
      <h3 className="font-medium">{item.title}</h3>
      <p className="mt-1 max-w-prose">{item.rule}</p>
      <dl className={`mt-3 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-[max-content_1fr] ${MUTED}`}>
        <dt className="font-medium">Why</dt>
        <dd className="max-w-prose">{item.why}</dd>
        {result && (
          <>
            <dt className="font-medium">{result[0]}</dt>
            <dd className="max-w-prose">{result[1]}</dd>
          </>
        )}
        {"code" in item && (
          <>
            <dt className="font-medium">Code name</dt>
            <dd><code className="break-all">{item.code}</code></dd>
          </>
        )}
        <CodeLinks label="Enforced in" refs={[item.enforced_in]} />
        <CodeLinks label="Proved by" refs={item.tests} />
      </dl>
    </li>
  );
}

export function RulesPage({ id }: { id: string | null }) {
  const state = useData("rules.json", "rules");
  const [query, setQuery] = useState("");
  const ready = state.status === "ready";

  useEffect(() => {
    if (!ready || !id) return;
    const card = document.getElementById(`rule-${id}`);
    card?.scrollIntoView({ block: "start" });
    card?.focus({ preventScroll: true });
  }, [id, ready]);

  if (state.status === "loading") return <Loading />;
  if (state.status === "error") return <ErrorBox message={state.message} />;
  const { groups, rules, always_on: alwaysOn } = state.data;
  const q = query.trim();
  const found = rules.filter((r) => matches(q, r.title, r.rule, r.why, r.on_break, r.code, r.group));
  const foundAlways = alwaysOn.filter((a) => matches(q, a.title, a.rule, a.why, a.limit, "always on"));
  const unknown = id !== null && !rules.some((r) => r.code === id) && !alwaysOn.some((a) => a.id === id);
  return (
    <article>
      <h1 className="text-2xl font-medium">The rules</h1>
      <p className={`mt-2 max-w-prose ${MUTED}`}>
        PatchGate checks every request from the agent, the AI program that writes the code, against these rules. BLOCKED means the agent did
        something it may not do, reached a limit or asked a question. FAILED means the work or the setup was not good enough.
      </p>
      <p className={`mt-2 max-w-prose text-sm ${MUTED}`}>
        The rules for people and AI tools that build PatchGate itself are a different list:{" "}
        <a className="link" href={`${REPO_URL}/blob/main/AGENTS.md`}>AGENTS.md</a>.
      </p>
      {unknown && <div className="mt-4"><ErrorBox message={`There is no rule called ${id}. All rules are listed below.`} /></div>}

      <label htmlFor="rule-search" className="mt-6 block font-medium">Search by word or code</label>
      <input
        id="rule-search"
        type="search"
        value={query}
        onChange={(e) => { setQuery(e.target.value); }}
        className="mt-1 w-full max-w-md rounded border border-slate-500 bg-white px-3 py-2 dark:bg-slate-900"
      />
      <p role="status" className={`mt-2 text-sm ${MUTED}`}>
        {found.length} of {rules.length} rules and {foundAlways.length} of {alwaysOn.length} always-on protections shown
      </p>

      {groups.map((group, i) => {
        const items = found.filter((r) => r.group === group.name);
        if (items.length === 0) return null;
        return (
          <section key={group.name} aria-labelledby={`group-${String(i)}`} className="mt-8">
            <h2 id={`group-${String(i)}`} className="text-lg font-medium">{group.name}</h2>
            {group.note && <p className={`mt-1 max-w-prose text-sm ${MUTED}`}>{group.note}</p>}
            <ul className="mt-3 space-y-3">
              {items.map((r) => (
                <Card key={r.code} id={r.code} selected={r.code === id} item={r} edge={EDGE[r.effect]} result={["When it is broken", r.on_break]} />
              ))}
            </ul>
          </section>
        );
      })}
      {foundAlways.length > 0 && (
        <section aria-labelledby="always-on" className="mt-8">
          <h2 id="always-on" className="text-lg font-medium">Always on</h2>
          <p className={`mt-1 max-w-prose text-sm ${MUTED}`}>These protections hold in every run. They have no code name, because no run ends because of them.</p>
          <ul className="mt-3 space-y-3">
            {foundAlways.map((a) => (
              <Card key={a.id} id={a.id} selected={a.id === id} item={a} edge="border-l-emerald-600 dark:border-l-emerald-500" result={a.limit ? ["Known limit", a.limit] : null} />
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}
