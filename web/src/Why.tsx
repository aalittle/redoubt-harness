import { useRef, type ReactNode } from "react";
import { post, type Block, type Looked } from "./api";
import { AtWork, Causes, InGeneral, More, showsRecords, useLook, wroteFirst } from "./Inquiry";
import { By, Failure, Message } from "./messages";
import { Button } from "./parts";
import { when } from "./shared";
import type { Target } from "./Ask";

/** What was checked, in the order it was done. Each stays when the next one comes. */
const Checked = ({ steps }: { steps: Looked["steps"] }) => (
  <ol className="steps-taken">
    {steps.map((step, at) => (
      <li key={at}>
        <p>{step.check}</p>
        <p className="quiet">{step.guess ? `The model’s own guess: ${step.found}` : step.found}</p>
      </li>
    ))}
  </ol>
);

/** The reasons behind a figure, looked for right under it. The page starts nothing by itself, and
 * the server keeps the answer, so this can be left and opened again. */
export function Why({
  block,
  model,
  onLook,
  onSteps,
  children,
}: {
  block: Extract<Block, { type: "inquiry" }>;
  model: boolean; // whether there is one to ask on this computer
  onLook: (pick: string) => Promise<void>; // to what another question is about
  onSteps: (open: Target) => void;
  children: ReactNode; // said before anyone has asked
}) {
  const { pick } = block;
  const look = useLook(pick);
  const place = useRef<HTMLElement>(null);
  const { shown, note, busy, working, answer } = look;
  const found = shown?.found ?? null;
  const steps = shown?.steps ?? [];
  const asked = shown !== null && shown.at !== null;
  const start = (label: string) => (
    <Button
      className={asked ? "link" : undefined}
      busy={busy}
      onClick={() => {
        place.current?.focus({ preventScroll: true }); // the button goes while it looks
        look.begin(() => post("/api/look", { pick }, false));
      }}
    >
      {label}
    </Button>
  );
  const taken = steps.length === 1 ? "The step it took" : `The ${steps.length} steps it took`;
  const said = found && showsRecords(found) && (
    <>
      {found.general.length > 0 && <h4>What your records say</h4>}
      <Causes parts={[...found.causes, found.left].map((part) => ({ ...part, paint: "" }))} found={found} detail={shown?.detail ?? ""} guess={shown?.guess ?? ""} />
    </>
  );
  return (
    <section className="why" ref={place} tabIndex={-1} aria-label={block.label}>
      <h2>{block.label}</h2>
      <Message note={note} />
      {!asked && children}
      {!working && !model && (
        <p>
          The model is off. What differed is worked out by code, and is still here. Fixed checks can look for the
          reasons without it.
        </p>
      )}
      {shown?.working && (
        <>
          {steps.length > 0 && <Checked steps={steps} />}
          {shown.model ? <AtWork look={look} steps={steps} /> : <p role="status">Running the checks…</p>}
        </>
      )}
      <div ref={answer} tabIndex={-1} className="came">
        {found && (
          <>
            {wroteFirst(found) && <By agent wrote />}
            <p className="sums-up">{found.headline.replace(/\.$/, "")}.</p>
            {found.note && <p>{found.note}</p>}
            {found.records_first && said}
            <InGeneral found={found} />
            {!found.records_first && said}
            <p className="quiet">
              {found.by_agent
                ? "Chosen by the model on this computer, and it can be wrong. Code worked out every amount."
                : found.causes.some((cause) => cause.guess)
                  ? "Fixed checks picked the reasons. The model on this computer only guessed what belongs together, and it can be wrong. Code worked out every amount."
                  : "Found by fixed checks. Code worked out every amount."}{" "}
              {found.basis}
            </p>
          </>
        )}
        {asked && !working && shown.stopped && (
          <p role="status">You stopped it, so there is no answer. What it had checked is below.</p>
        )}
        {asked && !working && shown.problem && (
          <div role="status">
            <Failure title="There is no answer" why={shown.problem} />
          </div>
        )}
        {asked && !working && steps.length > 0 && (
          <details key={String(found !== null && found.causes.length > 0)} open={found === null || found.causes.length === 0}>
            <summary>{taken}</summary>
            <Checked steps={steps} />
            {found && (
              <Button className="link" onClick={() => onSteps({ id: found.run_id })}>
                See every step
              </Button>
            )}
            {found?.tried && (
              <Button className="link" onClick={() => onSteps({ id: found.tried as string })}>
                See where the agent stopped
              </Button>
            )}
          </details>
        )}
        {found && shown?.follow_ups && (
          <details open={shown.follows.length > 0}>
            <summary>Ask about this answer</summary>
            <More look={look} shown={shown} pick={pick} onLook={onLook} onSteps={onSteps} />
          </details>
        )}
        {shown !== null && !working && (
          <div className="row">
            {start(!asked ? block.action : found ? "Look again" : "Start again")}
            {found && shown.at !== null && (
              <span className="quiet">
                From {when(shown.at)}. If your data changed after that, look again. Nothing was changed.
              </span>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
