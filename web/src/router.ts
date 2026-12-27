import { useEffect, useState } from "react";

// Hash routes keep the site fully static: no server rewrites, so previews and production match.
export type Route = { page: "home" } | { page: "run"; file: string } | { page: "evals" } | { page: "rules"; id: string | null } | { page: "missing" };

export function parse(hash: string): Route {
  const path = hash.replace(/^#/, "") || "/";
  if (path === "/") return { page: "home" };
  if (path === "/evals") return { page: "evals" };
  const rule = /^\/rules(?:\/([A-Za-z_-]+))?$/.exec(path);
  if (rule) return { page: "rules", id: rule[1] ?? null };
  const run = /^\/run\/([a-z0-9][a-z0-9_.-]*\.json)$/.exec(path);
  if (run?.[1]) return { page: "run", file: `runs/${run[1]}` };
  return { page: "missing" };
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    const onChange = () => {
      setRoute(parse(window.location.hash));
      window.scrollTo(0, 0);
      document.getElementById("main")?.focus();
    };
    window.addEventListener("hashchange", onChange);
    return () => {
      window.removeEventListener("hashchange", onChange);
    };
  }, []);
  return route;
}

export const runHref = (file: string) => `#/run/${file.replace(/^runs\//, "")}`;
export const ruleHref = (id: string) => `#/rules/${id}`;
