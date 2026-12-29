import type { Block, Option } from "./api";
import { ACROSS, drawing, POST, type Colour } from "./bands";
import { Button } from "./parts";
import { Readout } from "./Readout";
import { SeeRows } from "./SeeRows";
import { Info } from "./shared";

/** The steps of a screen, and the charts to look at together, in the steps or on a page. The page knows
 * how to draw them, and not what any of them is about. */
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

const paint = (colour: Colour | "whole") =>
  colour === "whole" ? "var(--ink)" : colour === "rest" ? "var(--rest)" : `var(--hue-${colour % 8})`;

/** One amount dividing into parts. Every exact amount is also in the list that the pack puts under
 * it. Two drawings, and the styles show the one that fits. */
export function Flowing({ block, title: Title }: { block: Of<"flow">; title: Level }) {
  const name = [
    `${block.whole.label}: ${block.whole.value}`,
    ...block.branches.map((branch) => `${branch.label}: ${branch.value}`),
  ].join(", ");
  return (
    <section className="drawn">
      <div className="heading">
        <Title>{block.label}</Title>
        <Info about="flow" />
      </div>
      <p>
        {block.whole.label}: <strong>{block.whole.value}</strong>
      </p>
      {[true, false].map((deep) => {
        const drawn = drawing(block.branches, block.whole.size, deep);
        return (
          <div
            key={`${deep}`}
            className={deep ? "flow deep" : "flow"}
            style={{ height: drawn.height }}
            role="img"
            aria-label={name}
          >
            <svg viewBox={`0 0 ${ACROSS} ${drawn.height}`} preserveAspectRatio="none" aria-hidden="true">
              {drawn.bands.map((band, at) => (
                <path key={at} d={band.d} fill={paint(band.colour)} />
              ))}
              {drawn.posts.map((post, at) => (
                <rect
                  key={at}
                  x={post.left}
                  y={post.top}
                  width={POST}
                  height={Math.max(1.5, post.height)}
                  fill={paint(post.colour)}
                />
              ))}
            </svg>
            {drawn.tags.map((tag) => (
              <span key={tag.label} className="tag" style={{ top: tag.top }}>
                <strong>{tag.label}</strong>
                <span>{tag.value}</span>
              </span>
            ))}
            {drawn.ends.map((tag, at) => (
              <span key={at} className="end-tag" style={{ top: tag.top }}>
                <span>{tag.label}</span>
                <strong>{tag.value}</strong>
              </span>
            ))}
          </div>
        );
      })}
      {block.note && <p className="quiet">{block.note}</p>}
    </section>
  );
}

export function Swinging({ block }: { block: Of<"swings"> }) {
  const most = Math.max(1, ...block.rows.map((row) => Math.abs(row.size)));
  return (
    <section className={block.turned ? "drawn turned" : "drawn"}>
      <h3>{block.label}</h3>
      <ul className="key">
        <li className="box">{block.less}</li>
        <li className="box second">{block.more}</li>
      </ul>
      <ul className="swings">
        {block.rows.map((row) => (
          <li key={row.question}>
            <span className="what">
              <strong>{row.label}</strong>
              <small>{row.detail}</small>
            </span>
            <span className="swing" aria-hidden="true">
              <i
                className={row.size > 0 ? "second" : ""}
                style={{ width: `${(Math.abs(row.size) / most) * 50}%`, [row.size > 0 ? "left" : "right"]: "50%" }}
              />
            </span>
            <strong className="amount">{row.value}</strong>
            <SeeRows question={row.question} of={row.label} />
          </li>
        ))}
      </ul>
      {block.note && <p className="quiet">{block.note}</p>}
    </section>
  );
}

export function Found({ block, onOpen }: { block: Of<"findings">; onOpen: (pick: string) => void }) {
  return (
    <section>
      <h3>{block.label}</h3>
      <ul className="lines">
        {block.items.map((item) => (
          <li key={item.said}>
            <p>{item.said}</p>
            <Button className="link" onClick={() => onOpen(item.pick)}>
              {block.action}
              <span className="heard">: {item.said}</span>
            </Button>
          </li>
        ))}
      </ul>
      {block.note && <p className="quiet">{block.note}</p>}
    </section>
  );
}

/** The way into the steps, from a page that has all of it at once. */
export function Invited({ block, onOpen }: { block: Of<"invite">; onOpen?: (pick: string) => void }) {
  return (
    <section className="invite">
      <h2>{block.label}</h2>
      <p>{block.about}</p>
      <p className="asks-this">“{block.said}”</p>
      <Button className="main" onClick={() => onOpen?.(block.pick)}>
        {block.action}
      </Button>
    </section>
  );
}

export function Talking({ block }: { block: Of<"prompts"> }) {
  return (
    <section className="prompts">
      <h3>{block.label}</h3>
      {block.items.map((item) => (
        <p key={item}>{item}</p>
      ))}
    </section>
  );
}
