import { useCallback, useEffect, useRef, useState } from "react";
import { Failed, getQuietly, listeners, type News } from "./api";
import { Button } from "./parts";
import { CANT, factsFrom, judge, NAMES, told, type Facts, type Name, type Verdict } from "./promises";
import { Explained, plural, sentence, when } from "./shared";
import { clock } from "./dates";
import type { Target } from "./Ask";

const SAID: Record<Exclude<Name, "approval">, string> = {
  cloud: "No question is answered by a cloud model",
  blocked: "You can see what was blocked",
};
const NOT_WHOLE = "The server’s answer was not complete, or not about this profile.";
const GIVE_UP = 10_000; // ms. A slow answer is "can't confirm", not the last answer.
const AGAIN = 60_000; // The terminal, another tab and midnight all change the numbers.

const ROUTES: Record<string, string> = {
  rules: "Code only, no model",
  classifier: "A small model on this computer",
  local: "The model on this computer",
  server: "A model that another program on this computer runs",
  api: "A cloud model",
  none: "Ended before it needed an answer",
  unknown: "Not known",
};

export type Kept = {
  facts: Facts | null;
  checking: boolean;
  problem: string;
  at: Date | null; // the last complete answer
  again: () => void;
};

/** Checks the three promises while the page is open: at once, after each press, and each minute.
 * Nobody is asked about before `member` is known. `onLost` is called when the server says this
 * browser is someone else, or nobody, or may now do other things, so that the page can find out. */
export function useKept({ member, role, looks, onLost }: { member: string | null; role: string; looks: number; onLost: () => void }): Kept {
  const [got, setGot] = useState<{ of: string; facts: Facts } | null>(null);
  const [checking, setChecking] = useState(true);
  const [problem, setProblem] = useState("");
  const [at, setAt] = useState<Date | null>(null);
  const newest = useRef(0);
  // Set once the page was told, so that it is told once: this browser is "nobody", or the answer was
  // about someone "else".
  const lost = useRef<"" | "nobody" | "else">("");
  const who = `${member} ${role}`;

  /** `quiet` keeps the last answer up meanwhile, for the check that comes round by itself: nothing may
   * have changed. After anything else, the old answer is not shown as if it still held. */
  const check = useCallback(async (quiet: boolean) => {
    if (member === null) return;
    const mine = ++newest.current;
    if (!quiet) setChecking(true);
    let found: Facts | null = null;
    let wrong = "";
    let gone = false;
    try {
      const reply = await getQuietly("/api/promises", AbortSignal.timeout(GIVE_UP));
      found = factsFrom(reply, member, role);
      if (!found) wrong = NOT_WHOLE;
    } catch (error) {
      wrong = error instanceof Error ? error.message : String(error);
      gone = error instanceof Failed && error.status === 401;
    }
    if (mine !== newest.current) return; // a later check is on its way, and knows more
    if (found) lost.current = "";
    else if (gone || wrong === NOT_WHOLE) {
      if (!lost.current) onLost();
      lost.current = gone ? "nobody" : "else";
    }
    setGot(found && { of: who, facts: found });
    setProblem(wrong);
    setChecking(false);
    if (found) setAt(new Date());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [member, role]);

  useEffect(() => {
    void check(false);
  }, [check, looks]);
  useEffect(() => {
    const heard = (news: News) => {
      if (news === "after") {
        void check(false);
        return;
      }
      newest.current += 1; // an answer from before the change says nothing about after it
      setChecking(true);
    };
    listeners.add(heard);
    // Not when there is nobody to ask for: the server records each of those as a refusal. If the
    // page could not find out who it is, it is told again.
    const timer = setInterval(() => {
      if (lost.current === "nobody") return;
      lost.current = "";
      void check(true);
    }, AGAIN);
    return () => {
      listeners.delete(heard);
      clearInterval(timer);
      newest.current += 1; // an answer that comes after this is for nobody
    };
  }, [check]);
  // What was found for the last person, or for what they could do before, is not for this one.
  return { facts: got?.of === who ? got.facts : null, checking, problem, at, again: () => void check(false) };
}

/** Above every page, and only while a promise is not kept or can't be confirmed. */
export function Unkept({ kept, onOpen }: { kept: Kept; onOpen: () => void }) {
  const { top } = told(kept.facts, kept.checking, kept.problem);
  return (
    <div role="status" className="unkept">
      {top && (
        <p className="note bad">
          <span>{top}</span>
          <Button className="link" onClick={onOpen}>
            See the proof
          </Button>
        </p>
      )}
    </div>
  );
}

/** At the end of every page but the one that has the proof. */
export function Promised({ kept, onOpen }: { kept: Kept; onOpen: () => void }) {
  return (
    <p className="quiet promised">
      {told(kept.facts, kept.checking, kept.problem).line}{" "}
      <Button className="link" onClick={onOpen}>
        See the proof
      </Button>
    </p>
  );
}

/** The three promises and their proof, on People and permissions. `asked`: a page's line brought the
 * person here, so it has the keyboard. */
export function Proofs({
  kept,
  guarded,
  asked,
  onCame,
  onRun,
  onReview,
}: {
  kept: Kept;
  guarded: string; // what the pack calls the things that only an approval changes
  asked: boolean;
  onCame: () => void;
  onRun: (open: Target) => void;
  onReview: () => void;
}) {
  const { facts, checking, problem, at, again } = kept;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (!asked) return;
    heading.current?.focus();
    onCame();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asked]);
  const now = judge(checking ? null : facts, checking ? "Checking…" : CANT);
  const last = judge(facts);
  return (
    <section className="proofs">
      <h2 ref={heading} tabIndex={-1}>
        What Redoubt promises
      </h2>
      {problem && !facts && (
        <p className="note bad">
          <span>None of these can be confirmed. {problem}</span>
          <Button className="link" busy={checking} onClick={again}>
            {checking ? "Checking…" : "Check again"}
          </Button>
        </p>
      )}
      {NAMES.map((name) => (
        <details key={name}>
          <summary>
            <Sign verdict={now[name]} checking={checking} />
            <span>
              <span className="label">{name === "approval" ? `No ${guarded} changes without approval` : SAID[name]}</span>
              <span className="quiet">{now[name].text}</span>
            </span>
          </summary>
          {facts ? (
            <Proof name={name} facts={facts} verdict={last[name]} checking={checking} at={at} onReview={onReview} onRun={onRun} />
          ) : (
            <p>
              {checking ? "Checking…" : "This can’t be confirmed right now."}
              {at && ` The last complete check was at ${clock(at)}. Something may have changed since.`}
            </p>
          )}
          <Explained about={`promise_${name}`} />
        </details>
      ))}
    </section>
  );
}

/** Each state has its own shape, so that none of them depends on colour. */
function Sign({ verdict, checking }: { verdict: Verdict; checking: boolean }) {
  const { state, count } = verdict;
  const text = { fine: "✓", waiting: count > 99 ? "99+" : String(count), blocked: "", broken: "✕", unknown: checking ? "…" : "?" };
  return (
    <span className={`sign ${state}`} aria-hidden="true">
      <span>{text[state]}</span>
    </span>
  );
}

function Proof({
  name,
  facts,
  verdict,
  checking,
  at,
  onRun,
  onReview,
}: {
  name: Name;
  facts: Facts;
  verdict: Verdict;
  checking: boolean;
  at: Date | null;
  onRun: (open: Target) => void;
  onReview: () => void;
}) {
  const { changes, runs, blocks } = facts;
  return (
    <div className="columns">
      <div>
        {checking && at && (
          <p className="note">Checking again. Below is the answer from {clock(at)}, and it may no longer hold.</p>
        )}
        {verdict.why.length > 0 && (
          <div className="note">
            {verdict.state === "unknown" ? "This can’t be confirmed. " : "There may be more. "}
            {verdict.why.join(" ")}
          </div>
        )}
        {name === "approval" && (
          <ul className="found">
            {changes.waiting > 0 && (
              <li>
                <strong>{plural(changes.waiting, "change")} waiting. Nothing is written until someone approves.</strong>
                <Button className="small" onClick={onReview}>
                  Open To do
                </Button>
              </li>
            )}
            {changes.decided.map((item) => (
              <li key={`${item.id} ${item.decided_at}`}>
                <div>
                  <strong>{sentence(item.kind)}</strong>
                  <span className="quiet">
                    {sentence(item.decision)} by {item.decided_by}, {when(item.decided_at)}
                  </span>
                </div>
                <span>{plural(item.changes, "row")} written</span>
                <Button className="small" onClick={() => onRun({ id: item.id, change: sentence(item.kind) })}>
                  Show the steps
                </Button>
              </li>
            ))}
            {changes.waiting + changes.decided_total === 0 && <li>No change is waiting, and none was decided today.</li>}
            {changes.decided_total > changes.decided.length && (
              <li className="quiet">Only the newest {changes.decided.length} are shown.</li>
            )}
          </ul>
        )}
        {name === "cloud" && (
          <ul className="found">
            {Object.entries(runs.by_route).map(([route, count]) => (
              <li key={route}>
                <strong>{ROUTES[route] ?? route}</strong>
                <span>{plural(count, "question")}</span>
              </li>
            ))}
            {runs.total === 0 && <li>There are no questions that you can see today.</li>}
          </ul>
        )}
        {name === "blocked" && (
          <ul className="found">
            {blocks.items.map((item, index) => (
              <li key={index}>
                <div>
                  <strong>{REFUSED[item.what] ?? `Refused: ${item.what}`}</strong>
                  <span>{item.detail}</span>
                  <span className="quiet">
                    {item.by && `${item.by}, `}
                    {when(item.at)}
                  </span>
                </div>
                {item.run_id && (
                  <Button className="small" onClick={() => onRun({ id: item.run_id as string, event: item.at })}>
                    Show the steps
                  </Button>
                )}
              </li>
            ))}
            {blocks.total === 0 && <li>No refusals that you can see today.</li>}
            {blocks.total > blocks.items.length && (
              <li className="quiet">Only the newest {blocks.items.length} are shown.</li>
            )}
          </ul>
        )}
      </div>
      <div className="limits">
        <p>
          <strong>What this doesn’t cover.</strong> {LIMITS[name]}
        </p>
        {name === "approval" && changes.imports > 0 && <p>Files imported today, demo data included: {changes.imports}.</p>}
        <p className="quiet">{at && `Checked at ${clock(at)}. Counts start at midnight.`}</p>
      </div>
    </div>
  );
}

/** What was refused, in plain words. The recorded reason is shown under it, as it was written. */
const REFUSED: Record<string, string> = {
  proposal: "A change was refused",
  correction: "A correction to a reading was refused",
  query: "A database query was refused",
  limit: "Something was stopped at a limit",
  import: "An import was refused",
  role: "Someone tried what their role may not do",
  household: "Making the household, or adding a person, was refused",
  capability: "A tool was refused",
  injection: "Text that looked like an instruction, or a link, was taken out",
  sandbox: "Code was stopped",
  budget: "A model was stopped at its budget",
  cloud: "A question was kept from the cloud model",
  web: "A request to this page’s server was refused",
};

const LIMITS: Record<Name, string> = {
  approval:
    "Importing a file adds its rows at once, so answers can change. Demo data is loaded at once too, with the choices it came with. Suggestions in To do are not counted: they change nothing until you choose. And Redoubt can’t see a change made straight in the database.",
  cloud:
    "Only questions you may see are counted: your own, and for an owner also those from the terminal that don’t say who asked. A job, such as an import, is counted only if it used a model. Network traffic is not recorded, so this does not say that nothing left your computer.",
  blocked:
    "Only what Redoubt refused and recorded. It can’t list something it failed to notice. What was refused inside another member’s questions or imports is not shown or counted here, nor, for a viewer, inside those from the terminal that don’t say who ran them.",
};
