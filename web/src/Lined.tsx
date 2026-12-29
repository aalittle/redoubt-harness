import { useState } from "react";
import type { Block } from "./api";
import { Numbers } from "./Figures";
import { By, Message } from "./messages";
import { Button } from "./parts";
import { SeeRows, useUnfold } from "./SeeRows";
import { Info, useAction } from "./shared";

type Lines = Extract<Block, { type: "lines" }>;
type Line = Lines["lines"][number];

const WIDE = 300; // of a line's own drawing, which is then stretched to fit
const HIGH = 28;

/** Its shape alone: the amounts at both ends stand beside it, and the rest are in its numbers. */
function Shape({ points }: { points: Line["points"] }) {
  const sizes = points.map((point) => point.size);
  const [most, least] = [Math.max(0, ...sizes), Math.min(0, ...sizes)];
  const x = (at: number) => (points.length > 1 ? 3 + (at / (points.length - 1)) * (WIDE - 6) : WIDE / 2);
  const y = (size: number) => (most > least ? HIGH - 2 - ((size - least) / (most - least)) * (HIGH - 5) : HIGH - 2);
  const at = sizes.map((size, index) => `${x(index)},${y(size)}`);
  const whole = points.filter((point) => !point.unfinished).length;
  return (
    <svg viewBox={`0 0 ${WIDE} ${HIGH}`} preserveAspectRatio="none" aria-hidden="true">
      <line x1="0" x2={WIDE} y1={y(0)} y2={y(0)} />
      <polyline points={at.slice(0, whole).join(" ")} />
      {whole > 0 && whole < at.length && <polyline className="so-far" points={at.slice(whole - 1).join(" ")} />}
    </svg>
  );
}

/** An amount at one end of a line. It opens the rows of that point alone. */
function End({ value, of, unfold }: { value: string; of: string; unfold: ReturnType<typeof useUnfold> }) {
  return (
    <Button ref={unfold.button} className="link" aria-label={`${value}, ${of}`} aria-expanded={unfold.open} onClick={unfold.toggle}>
      {value}
    </Button>
  );
}

function Row({
  line,
  heads,
  action,
  model,
  ask,
}: {
  line: Line;
  heads: [string, string, string, string];
  action: string;
  model: boolean;
  ask: ((pick: string) => Promise<void>) | null;
}) {
  const [more, setMore] = useState(false);
  const from = useUnfold(line.first ?? line.question);
  const to = useUnfold(line.last ?? line.question);
  const { busy, note, act } = useAction();
  const [first, last] = [line.points[0], line.points[line.points.length - 1]];
  const { pick } = line;
  if (!first || !last) return null;
  return (
    <>
      <tr role="row">
        <th role="rowheader" scope="row">
          <Button className="link" aria-expanded={more} onClick={() => setMore(!more)}>
            {line.label}
          </Button>
        </th>
        <td role="cell" className="from">
          <span className="named">{heads[1]} </span>
          <End value={first.value} of={`${line.label}, ${first.label}`} unfold={from} />
        </td>
        <td className="shape-of" aria-hidden="true">
          <Shape points={line.points} />
        </td>
        <td role="cell" className="to">
          <End value={last.value} of={`${line.label}, ${last.label}`} unfold={to} />
        </td>
      </tr>
      {(more || from.open || to.open) && (
        <tr role="row" className="under">
          <td role="cell" colSpan={4}>
            {more && (
              <div className="more">
                {line.note && <p>{line.note}</p>}
                <Message note={note} />
                <div className="ways">
                  {ask && pick !== null && (
                    <>
                      <Button
                        className="small"
                        busy={busy}
                        aria-label={`${action}: ${line.label}`}
                        onClick={() => void act(() => ask(pick))}
                      >
                        {action}
                      </Button>
                      <Info about="line_year" />
                      <By agent={model} />
                    </>
                  )}
                  <SeeRows question={line.question} of={line.label} />
                </div>
                <Numbers
                  of={line.label}
                  rows={line.points.map((point) => [point.label, point.value + (point.unfinished ? " so far" : "")])}
                />
              </div>
            )}
            {from.rows}
            {to.rows}
          </td>
        </tr>
      )}
    </>
  );
}

/** A table with a line in each row, between its first amount and its last. Pressing a name says more
 * about that one. On a phone each row is two lines, and the shape is left out. */
export function Lined({
  block,
  heads,
  model,
  onLook,
}: {
  block: Lines;
  heads: [string, string, string, string];
  model: boolean; // whether there is one to ask on this computer
  onLook?: (pick: string) => Promise<void>;
}) {
  return (
    <section className="lined">
      <h3>{block.label}</h3>
      {/* The roles are said again, because a phone's rows are no longer laid out as a table. */}
      <table role="table" aria-label={block.label}>
        <thead role="rowgroup">
          <tr role="row">
            <th role="columnheader" scope="col">{heads[0]}</th>
            <th role="columnheader" scope="col" className="from">{heads[1]}</th>
            <th scope="col" className="shape-of" aria-hidden="true">{heads[2]}</th>
            <th role="columnheader" scope="col" className="to">{heads[3]}</th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          {block.lines.map((line) => (
            <Row
              key={line.question}
              line={line}
              heads={heads}
              action={block.action}
              model={model}
              ask={onLook && block.action ? onLook : null}
            />
          ))}
        </tbody>
      </table>
      {block.note && <p className="quiet">{block.note}</p>}
    </section>
  );
}
