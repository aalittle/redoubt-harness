// Which model answered, in words. No React here, so tests/test_model_choice.py can run it.
import type { TraceEvent } from "./api";

export const ROUTES: Record<string, string> = {
  rules: "Code only, no model",
  classifier: "A small model on this computer",
  local: "The model on this computer",
  api: "A cloud model",
};

/** The route in words, and for a model on this computer, which one. "server:" starts the name of
 * one that another program runs (BY_ANOTHER_PROGRAM in providers/base.py). */
export function withModel(route: string, provider: unknown): string {
  const words = ROUTES[route] ?? route;
  if (route !== "local" || typeof provider !== "string") return words;
  const [runner, ...name] = provider.split(":");
  if (runner === "server") return `${name.join(":")}, which another program on this computer runs`;
  return `${words}: ${name.join(":") || provider}`;
}

/** For a person, who opens another run from the page and not by its id. */
const AN_ID = / \([^()]*[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\)/g;

/** The harness's own codes for a run that lost its model, from `Router` in routing.py. */
const LOST: Record<string, string> = {
  "degraded:local_budget_exhausted": "the token budget is used up",
  "degraded:local_failed": "the model could not run",
};

/** A step that chose what answers. When that is code, also why no model did. */
export function chosen(event: TraceEvent): string {
  const words = withModel(String(event.route), event.provider);
  if (event.route !== "rules" || typeof event.reason !== "string") return words;
  const why = (LOST[event.reason] ?? event.reason).replace(AN_ID, "").trim();
  return why === "" ? words : `${words}: ${why}`;
}

/** Every step is numbered from 0, so a gap means a line of the file was lost. */
export const whole = (events: TraceEvent[]) => events.every((event, index) => event.seq === index);

/** What answered this run. The same rules as `_read` and `_route` in api/promises.py: a trace with
 * a gap, a run that did not end, or a model call that no route explains could have used the cloud,
 * and we would not know. */
export function answeredBy(events: TraceEvent[]): string {
  const routes = new Set(events.filter((e) => e.type === "route").map((e) => String(e.route)));
  if (routes.has("api")) return ROUTES.api as string;
  if (!whole(events)) return "Not known: part of the trace is missing";
  if (events.at(-1)?.type !== "run_end") return "Not known: the run did not finish";
  const called = events.some((e) => e.type === "model_call");
  const local = events.find((e) => e.type === "route" && e.route === "local");
  if (local) return called ? withModel("local", local.provider) : "Nothing: the model gave no answer";
  if (routes.has("classifier")) return ROUTES.classifier as string;
  if (called) return "Not known: a model was used, and not which";
  const rules = events.findLast((e) => e.type === "route" && e.route === "rules");
  return rules ? chosen(rules) : "Nothing: it ended first";
}
