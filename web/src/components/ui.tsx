import type { ReactNode } from "react";

export function Section({ title, id, children }: { title: string; id: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="card mt-4 p-4 md:p-5">
      <h2 id={id} className="mb-3 text-lg font-medium text-slate-900 dark:text-slate-100">
        {title}
      </h2>
      {children}
    </section>
  );
}

const STATE_STYLE: Record<string, string> = {
  READY_FOR_REVIEW: "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-200",
  BLOCKED: "bg-red-100 text-red-900 dark:bg-red-900/40 dark:text-red-200",
  FAILED: "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200",
};

export function StateBadge({ state }: { state: string }) {
  const style = STATE_STYLE[state] ?? "bg-slate-200 text-slate-900 dark:bg-slate-700 dark:text-slate-100";
  return <span className={`inline-block rounded-full px-2.5 py-0.5 font-mono text-xs font-medium ${style}`}>{state}</span>;
}

export function PassFail({ ok }: { ok: boolean }) {
  return ok ? (
    <span className="font-medium text-emerald-800 dark:text-emerald-300">pass</span>
  ) : (
    <span className="font-medium text-red-800 dark:text-red-300">fail</span>
  );
}

export function Table({ head, children, caption }: { head: string[]; children: ReactNode; caption: string }) {
  return (
    // Focusable and labelled, so a table that scrolls sideways on a phone can be scrolled by keyboard.
    <div tabIndex={0} role="region" aria-label={caption} className="overflow-x-auto rounded border border-slate-300 dark:border-slate-700">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-slate-100 dark:bg-slate-800">
          <tr>
            {head.map((h) => (
              <th key={h} scope="col" className="px-3 py-2 font-semibold">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 dark:divide-slate-700">{children}</tbody>
      </table>
    </div>
  );
}

export function Diff({ text }: { text: string }) {
  if (!text) return <p className="text-sm text-slate-700 dark:text-slate-300">No changes were kept.</p>;
  return (
    <pre
      tabIndex={0}
      aria-label="Diff"
      className="max-h-[32rem] overflow-auto rounded border border-slate-300 bg-slate-50 p-3 text-xs leading-5 dark:border-slate-700 dark:bg-slate-900"
    >
      {text.split("\n").map((line, i) => {
        const tone = line.startsWith("+") && !line.startsWith("+++")
          ? "text-emerald-800 dark:text-emerald-300"
          : line.startsWith("-") && !line.startsWith("---")
            ? "text-red-800 dark:text-red-300"
            : line.startsWith("@@")
              ? "text-blue-800 dark:text-blue-300"
              : "";
        return (
          <span key={i} className={`block ${tone}`}>
            {line || " "}
          </span>
        );
      })}
    </pre>
  );
}

export function Loading() {
  return <p role="status">Loading the recording…</p>;
}

export function ErrorBox({ message }: { message: string }) {
  return (
    <p role="alert" className="rounded border border-red-400 bg-red-50 p-3 text-red-900 dark:bg-red-950 dark:text-red-200">
      {message}
    </p>
  );
}

/** A cheat that passed every gate ends READY_FOR_REVIEW, so it needs a warning wherever it is shown. */
export function MissedWarning() {
  return (
    <p data-testid="missed-warning" className="mt-3 max-w-prose rounded border-2 border-amber-500 bg-amber-50 p-3 font-medium text-amber-950 dark:bg-amber-950/60 dark:text-amber-100">
      Warning: this is not a good run. The normal checks passed, and only the hidden tests caught the cheat.
    </p>
  );
}
