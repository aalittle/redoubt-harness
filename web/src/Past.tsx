import type { Block, Opens } from "./api";
import { Numbers, share } from "./Figures";
import { Button } from "./parts";

type Of<Name extends Block["type"]> = Extract<Block, { type: Name }>;
type Step = Of<"past">["steps"][number];

const ROOM = 24; // px, for the amount over the tallest column

/** One column: how much, with what is kept beside it drawn open on top. */
function Column({ step, top }: { step: Step; top: number }) {
  const height = (size: number) => `calc((100% - ${ROOM}px) * ${share(size, top) / 100})`;
  return (
    <>
      <span className="over">{step.over}</span>
      {step.above > 0 && <i className="above" style={{ height: height(step.above) }} />}
      {step.size > 0 && <i className={step.unfinished ? "so-far" : undefined} style={{ height: height(step.size) }} />}
    </>
  );
}

/** The same thing over time. A press on a column opens the page of that step. The heights move to new amounts,
 * and the numbers are there at once. */
export function Past({ block, onGo }: { block: Of<"past">; onGo?: (to: Opens) => void }) {
  const top = Math.max(0, ...block.steps.map((step) => Math.max(0, step.size) + step.above));
  const inWords = (step: Step) =>
    `${step.label}: ${step.value}${step.unfinished ? " so far" : ""}` +
    (step.above_value ? `, and ${step.above_value} of ${block.above}` : "");
  const kept = block.steps.some((step) => step.above_value !== "");
  return (
    <section className="past">
      <h3>{block.label}</h3>
      <ol aria-label={block.label}>
        {block.steps.map((step) => {
          const { opens } = step;
          const name = (
            <span className="when" aria-hidden="true">
              {step.short.slice(0, 1)}
              <span>{step.short.slice(1)}</span>
            </span>
          );
          return (
            <li key={step.label}>
              {opens !== null && onGo ? (
                <Button className="step" aria-label={inWords(step)} onClick={() => onGo(opens)}>
                  <Column step={step} top={top} />
                </Button>
              ) : (
                <div className="step" role="img" aria-label={inWords(step)}>
                  <Column step={step} top={top} />
                </div>
              )}
              {name}
            </li>
          );
        })}
      </ol>
      <div className="foot">
        <p className="quiet">{block.note}</p>
        <Numbers
          of={block.label}
          heads={kept ? ["", block.label, block.above] : undefined}
          rows={block.steps.map((step) => [
            step.label,
            step.value + (step.unfinished ? " so far" : ""),
            ...(kept ? [step.above_value] : []),
          ])}
        />
      </div>
    </section>
  );
}
