// What was asked, in words. No React here, so tests/test_asking.py can run it as it is.
import type { Run } from "./api";

export const LOOKS = "look:"; // what the agent looks into comes after it
export const PURPOSE = "purpose"; // it asked what the app can do

/** A run that opens no sentence: the agent looked into it, or it was about the app itself. */
export const noSentence = (opens: string | null | undefined) => opens === PURPOSE || (opens?.startsWith(LOOKS) ?? false);

/** It was declined for good: nothing can answer it, and `missing` says why. */
export const over = ({ missing }: Pick<Run, "missing">) => missing.length > 0;

/** Where each word of a sentence came from: the typed words, or that nothing was said about it. */
export const sources = (run: Pick<Run, "opens" | "heard"> | null, picks: string[]) => {
  const first = run?.opens?.split(".") ?? null;
  return (name: string, at: number): string => {
    if (first === null || first.length !== picks.length) return name;
    if (first[at] !== picks[at]) return "changed by you";
    const words = run?.heard[name];
    return words ? `from “${words}”` : "not said, so assumed";
  };
};

/** The questions of a list, newest first. One that was asked again with something put right gives
 * way to the one that took its place. */
export const latest = <Asked extends Pick<Run, "id" | "kind" | "corrects" | "stop_reason">>(runs: Asked[]): Asked[] => {
  const replaced = new Set(runs.filter(({ stop_reason }) => stop_reason !== "refused").map(({ corrects }) => corrects));
  return runs.filter(({ id, kind, stop_reason }) => kind === "question" && stop_reason !== "refused" && !replaced.has(id));
};

const ENDINGS: Record<string, string> = {
  answered: "Added up by code.",
  declined: "Not answered.",
  refused: "Refused.",
  error: "It has no answer.",
  limit_reached: "Stopped at a limit.",
  budget_exhausted: "Stopped at a limit.",
  awaiting_approval: "Waiting for approval.",
  stopped: "Stopped.",
  suggested: "Finished.",
  imported: "Imported.",
};

/** How it ended, without any amount: one is only shown again once it is worked out again. */
export const how = (run: Pick<Run, "opens" | "kind" | "stop_reason" | "again" | "surface">): string => {
  if (run.opens?.startsWith(LOOKS)) return "The agent chose what to check.";
  if (run.opens === PURPOSE) return "You asked what Redoubt can do.";
  const ending = run.stop_reason === null ? "It did not finish." : (ENDINGS[run.stop_reason] ?? "Finished.");
  // A model that answered at the terminal wrote its own query.
  const words = run.kind === "job" || (!run.again && run.opens === null) ? ending.replace("Added up by code.", "Finished.") : ending;
  return run.surface === "cli" ? `${words} At the terminal.` : words;
};
