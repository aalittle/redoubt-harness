import type { Block, Option } from "./api";
import { Button } from "./parts";
import { Readout } from "./Readout";
import { SeeRows } from "./SeeRows";

/** The steps of a screen, and columns on one scale. The page knows how to draw them, and not what
 * they are about. */
type Of<Name extends Block["type"]> = Extract<Block, { type: Name }>;

/** The steps, by number and name. On a narrow page the name is only heard, and the line above the
 * heading shows it. */
export function StepBar({
  block,
  open,
  onOpen,
}: {
  block: Of<"steps">;
  open: string; // the step that was asked for, which may not be here yet
  onOpen: (pick: string) => void;
}) {
  return (
    <nav aria-label={`Steps: ${block.label}`}>
      <ol className="step-bar">
        {block.options.map((option, at) => (
          <li key={option.pick}>
            <Button aria-current={option.pick === open ? "step" : undefined} onClick={() => onOpen(option.pick)}>
              <strong>{at + 1}</strong> <span>{option.label}</span>
            </Button>
          </li>
        ))}
      </ol>
    </nav>
  );
}

const around = (block: Of<"steps">): [number, Option | undefined, Option | undefined] => {
  const at = block.options.findIndex((option) => option.pick === block.chosen);
  return [at, block.options[at - 1], block.options[at + 1]];
};

export function StepName({ block }: { block: Of<"steps"> }) {
  const [at] = around(block);
  return (
    <p className="quiet">
      Step {at + 1} of {block.options.length}: {block.options[at]?.label}
    </p>
  );
}

export function StepOn({ block, onOpen }: { block: Of<"steps">; onOpen: (pick: string) => void }) {
  const [, back, next] = around(block);
  return (
    <div className="step-on">
      {back && <Button onClick={() => onOpen(back.pick)}>Back</Button>}
      {next && (
        <Button className="main" onClick={() => onOpen(next.pick)}>
          Next: {next.label}
        </Button>
      )}
    </div>
  );
}

// The class of each part of a column, from the bottom up. A third part goes under the other two,
// which keep their colours.
const partClass = (at: number, of: number) => ["third", "", "second"][at + 3 - Math.max(of, 2)] ?? "";

type Level = "h2" | "h3"; // of its heading

export function Standing({ block, title: Title }: { block: Of<"columns">; title: Level }) {
  const top = block.marks[block.marks.length - 1]?.size ?? 1;
  const low = Math.min(0, block.marks[0]?.size ?? 0);
  const high = (size: number) => (size / (top - low)) * 100;
  const zero = high(-low);
  const count = block.bars.length;
  const used = block.parts.map((_, at) => block.bars.some((bar) => (bar.parts[at] ?? 0) > 0));
  const named = block.sides && count <= 4; // more leave no room beside a column
  return (
    <section className={block.sides ? "drawn sides" : "drawn"}>
      <Title>{block.label}</Title>
      <ul className="key">
        {block.parts.map((part, at) =>
          used[at] ? (
            <li key={part} className={`box ${partClass(at, block.parts.length)}`}>
              {part}
            </li>
          ) : null,
        )}
        {block.bars.some((bar) => bar.below > 0) && <li className="box under">{block.under}</li>}
        {block.mark && <li>{block.mark}</li>}
      </ul>
      <div className="standing">
        {block.marks.map((mark) => (
          <span
            key={mark.label}
            className={mark.size === 0 ? "scale zero" : "scale"}
            style={{ bottom: `${high(mark.size - low)}%` }}
          >
            <span>{mark.value}</span>
          </span>
        ))}
        <div className="plot">
          <ol aria-hidden="true">
            {block.bars.map((bar) => (
              <li key={bar.label}>
                {bar.parts.map((part, at) => {
                  const under = bar.parts.slice(0, at).reduce((sum, one) => sum + one, 0);
                  const place = { bottom: `${zero + high(under)}%`, height: `${high(part)}%` };
                  return part > 0 ? <i key={at} className={partClass(at, bar.parts.length)} style={place} /> : null;
                })}
                {bar.below > 0 && (
                  <i className="under" style={{ bottom: `${zero - high(bar.below)}%`, height: `${high(bar.below)}%` }} />
                )}
                {bar.mark && <u style={{ bottom: `${zero + high(bar.mark.size)}%` }} />}
                {named && bar.mark && <b style={{ bottom: `${zero + high(bar.mark.size)}%` }}>{bar.mark.value}</b>}
                <span>
                  {bar.short.slice(0, 1)}
                  {/^[0-9]/.test(bar.short) ? bar.short.slice(1) : <span>{bar.short.slice(1)}</span>}
                </span>
              </li>
            ))}
          </ol>
          <Readout
            count={count}
            cells
            slider={{ label: `${block.label}, one at a time`, said: (at) => block.bars[at]?.said ?? "" }}
            left={(at) => ((at + 0.5) / count) * 100}
            tops={() => []}
          >
            {(at) => <p>{block.bars[at]?.said}</p>}
          </Readout>
        </div>
      </div>
      {block.note && <p className="quiet">{block.note}</p>}
      <details className="numbers">
        <summary>{block.label} in words</summary>
        <ul>
          {block.bars.map((bar) => (
            <li key={bar.label}>{bar.said}</li>
          ))}
        </ul>
      </details>
      <SeeRows question={block.question} of={block.label} wide />
    </section>
  );
}
