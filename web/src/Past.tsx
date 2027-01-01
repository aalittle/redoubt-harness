import type { Block, Opens } from "./api";
import { placed, type Place } from "./columns";
import { Numbers } from "./Figures";
import { Button } from "./parts";

type Of<Name extends Block["type"]> = Extract<Block, { type: Name }>;
type Step = Of<"past">["steps"][number];

const FEW = 3; // columns that have room for their amounts and whole labels on a phone

/** A label in three parts. Only the middle one is shown where there is little room: the first letter of
 * a month, and the end of a year. */
const named = (short: string) =>
  /^\d+$/.test(short) ? [short.slice(0, -2), short.slice(-2), ""] : ["", short.slice(0, 1), short.slice(1)];

/** One column: how much, with what is kept beside it drawn open on top. Under zero stands what is set
 * against it, and a line can cross both. */
function Column({ step, at, zero }: { step: Step; at: Place; zero: number }) {
  return (
    <>
      <span className="over" style={{ marginBottom: at.over }}>
        {step.over}
      </span>
      {step.above > 0 && <i className="above" style={{ height: at.above }} />}
      {step.size > 0 && <i className={step.unfinished ? "so-far" : undefined} style={{ height: at.size }} />}
      {zero > 0 && (
        <span className="below" style={{ height: zero }}>
          {step.under > 0 && <i className={step.unfinished ? "under so-far" : "under"} style={{ height: at.under }} />}
          {step.under_value && (
            <span className="over" style={{ marginTop: at.below }}>
              {step.under_value}
            </span>
          )}
        </span>
      )}
      {at.line !== null && (
        <span className="across" style={{ bottom: at.line }}>
          {step.line_over && <b>{step.line_over}</b>}
        </span>
      )}
    </>
  );
}

/** The same thing over time. A press on a column opens the page of that step. The heights move to new amounts,
 * and the numbers are there at once. */
export function Past({ block, onGo }: { block: Of<"past">; onGo?: (to: Opens) => void }) {
  const { tall, zero, each } = placed(block.steps);
  const inWords = (step: Step) =>
    `${step.label}: ${block.columns && `${block.columns} `}${step.value}${step.unfinished ? " so far" : ""}` +
    (step.above_value ? `, and ${step.above_value} of ${block.above}` : "") +
    (step.under_value && `. ${block.under}: ${step.under_value}`) +
    (step.line_value && `. ${block.line}: ${step.line_value}`);
  const beside = block.steps.some((step) => step.above_value !== "");
  return (
    <section className={block.steps.length <= FEW ? "past few" : "past"}>
      <h3>{block.label}</h3>
      {block.columns && (
        <ul className="key">
          <li className="column">{block.columns}</li>
          {block.under && <li className="under">{block.under}</li>}
          {block.line && <li className="across">{block.line}</li>}
        </ul>
      )}
      <ol aria-label={block.label}>
        {block.steps.map((step, index) => {
          const { opens } = step;
          const [before, kept, after] = named(step.short);
          const at = each[index];
          const column = at && <Column step={step} at={at} zero={zero} />;
          const drawn = zero > 0 ? "step sides" : "step";
          const name = (
            <span className="when" aria-hidden="true">
              <span>{before}</span>
              {kept}
              <span>{after}</span>
            </span>
          );
          return (
            <li key={step.label}>
              {opens !== null && onGo ? (
                <Button className={drawn} style={{ height: tall }} aria-label={inWords(step)} onClick={() => onGo(opens)}>
                  {column}
                </Button>
              ) : (
                <div className={drawn} style={{ height: tall }} role="img" aria-label={inWords(step)}>
                  {column}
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
          heads={
            beside || block.columns
              ? [
                  "",
                  block.columns || block.label,
                  ...(beside ? [block.above] : []),
                  ...(block.under ? [block.under] : []),
                  ...(block.line ? [block.line] : []),
                ]
              : undefined
          }
          rows={block.steps.map((step) => [
            step.label,
            step.value + (step.unfinished ? " so far" : ""),
            ...(beside ? [step.above_value] : []),
            ...(block.under ? [step.under_value] : []),
            ...(block.line ? [step.line_value] : []),
          ])}
        />
      </div>
    </section>
  );
}
