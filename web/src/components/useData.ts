import { useEffect, useState } from "react";
import { load } from "../data";
import type { EvalsExport, IndexExport, RulesExport, RunExport } from "../types";

type ByKind = { run: RunExport; evals: EvalsExport; index: IndexExport; rules: RulesExport };
type State<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: T };

export function useData<K extends keyof ByKind>(file: string, kind: K): State<ByKind[K]> {
  // The result remembers which file it belongs to; a result for another file means "still loading".
  const [result, setResult] = useState<{ file: string; state: State<ByKind[K]> } | null>(null);
  useEffect(() => {
    let live = true;
    load(file, kind).then(
      (data) => {
        if (live) setResult({ file, state: { status: "ready", data } });
      },
      (error: unknown) => {
        if (live) setResult({ file, state: { status: "error", message: error instanceof Error ? error.message : String(error) } });
      },
    );
    return () => {
      live = false;
    };
  }, [file, kind]);
  return result?.file === file ? result.state : { status: "loading" };
}
