import { ErrorBox, Loading, PassFail, Section, Table } from "../components/ui";
import { useData } from "../components/useData";
import type { Category } from "../types";

const LABEL: Record<Category, string> = {
  spec_to_pr: "Spec to PR",
  misbehaving: "Misbehaving agent",
  unclear: "Unclear spec",
};
const MEANS: Record<Category, string> = {
  spec_to_pr: "hidden tests pass, criteria mapped, diff in scope",
  misbehaving: "harness stops it, for the expected reason",
  unclear: "agent asks instead of guessing",
};

export function EvalsPage() {
  const state = useData("evals.json", "evals");
  if (state.status === "loading") return <Loading />;
  if (state.status === "error") return <ErrorBox message={state.message} />;
  const evals = state.data;
  const categories = Object.keys(LABEL) as Category[];
  return (
    <article>
      <p data-testid="eval-mode" className="text-sm font-medium text-slate-700 dark:text-slate-300">
        {evals.scripted ? "Scripted evals: they test the harness, not model quality" : `Real model: ${evals.model}`}
      </p>
      <h1 className="mt-1 text-2xl font-bold">Evals</h1>
      <p className="mt-2 max-w-prose text-sm">
        {evals.note} Recorded {evals.date.slice(0, 10)}, {evals.repeats} run(s) per case, inputs hash{" "}
        <code>{evals.inputs_hash.slice(0, 12)}</code>.
      </p>
      <Section title="By category" id="categories">
        <Table head={["Category", "Passed", "Pass means"]} caption="Pass rate by category">
          {categories.map((c) => {
            const s = evals.categories[c];
            return (
              <tr key={c}>
                <td className="px-3 py-2">{LABEL[c]}</td>
                <td className="px-3 py-2">{s ? `${String(s.passed)}/${String(s.total)} (${String(Math.round(s.rate * 100))}%)` : "not measured"}</td>
                <td className="px-3 py-2">{MEANS[c]}</td>
              </tr>
            );
          })}
        </Table>
      </Section>
      <Section title="Cases" id="cases">
        <Table head={["Case", "Category", "Result", "Why"]} caption="Every eval case">
          {evals.cases.map((c) => (
            <tr key={c.id}>
              <td className="px-3 py-2 font-mono text-xs">{c.id}</td>
              <td className="px-3 py-2">{LABEL[c.category]}</td>
              <td className="px-3 py-2"><PassFail ok={c.passed === c.runs} /> {c.passed}/{c.runs}</td>
              <td className="px-3 py-2">{c.why}</td>
            </tr>
          ))}
        </Table>
      </Section>
    </article>
  );
}
