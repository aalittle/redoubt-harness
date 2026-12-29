import { useEffect, useState } from "react";
import type { Block, Pair } from "./api";
import { share } from "./Figures";
import { Button } from "./parts";
import { useUnfold } from "./SeeRows";

const WIDE = 12; // rows, until asked for all of them
const NARROW = 5;

/** Whether a row has to take two lines. Then only the ones that differ the most stand there at first. */
function useNarrow(): boolean {
  const [narrow, setNarrow] = useState(false);
  useEffect(() => {
    const room = window.matchMedia("(max-width: 700px)");
    const look = () => setNarrow(room.matches);
    look();
    room.addEventListener("change", look);
    return () => room.removeEventListener("change", look);
  }, []);
  return narrow;
}

/** One row. Its amount opens what it is made of, in a row of its own under it. */
function Line({
  row,
  usual,
  most,
  whole = false,
  part = false,
}: {
  row: Pair;
  usual: string;
  most: number;
  whole?: boolean;
  part?: boolean; // its bar is how much of the whole it is, and not the difference
}) {
  const { open, button, toggle, rows } = useUnfold(row.question ?? "");
  return (
    <>
      <tr role="row">
        <th role="rowheader" scope="row">
          {row.label}
        </th>
        <td role="cell" className="now">
          {row.question === null ? (
            row.now
          ) : (
            <Button
              ref={button}
              className="link"
              aria-label={`${row.now}, ${row.label}`}
              aria-expanded={open}
              onClick={toggle}
            >
              {row.now}
            </Button>
          )}
        </td>
        {part && (
          <td className="part-of" aria-hidden="true">
            <span style={{ width: `${share(row.part, most)}%` }} />
          </td>
        )}
        {row.usual && (
          <td role="cell" className="usual">
            <span className="named">{usual} </span>
            {row.usual}
          </td>
        )}
        {row.usual && (
          <td role="cell" className="gap">
            {row.gap}
          </td>
        )}
        {!part && (
          <td className="lean" aria-hidden="true">
            {!whole && row.size !== 0 && (
              <span
                className={row.size < 0 ? "less" : undefined}
                style={{ width: `calc((50% - 12px) * ${share(Math.abs(row.size), most) / 100})` }}
              />
            )}
          </td>
        )}
      </tr>
      {rows && (
        <tr role="row" className="under">
          <td role="cell" colSpan={5}>
            {rows}
          </td>
        </tr>
      )}
    </>
  );
}

/** Each part of a total beside another one. On a phone each row is two lines, and the ones that
 * differ the most come first. The bars say nothing that the last column doesn't. */
export function Together({ block }: { block: Extract<Block, { type: "beside" }> }) {
  const narrow = useNarrow();
  const [all, setAll] = useState(false);
  const fits = narrow ? NARROW : WIDE;
  const first = narrow && !all && block.rows.length > fits && block.part === "";
  const rows = first ? [...block.rows].sort((a, b) => Math.abs(b.size) - Math.abs(a.size)) : block.rows;
  const parted = block.part !== "";
  const most = Math.max(0, ...block.rows.map((row) => (parted ? row.part : Math.abs(row.size))));
  const [part, now, usual, gap] = block.names;
  const before = block.before || usual;
  return (
    <section className={parted ? "beside parted" : "beside"}>
      <h2>{first ? "What differs the most" : block.label}</h2>
      {/* The roles are said again, because a phone's rows are no longer laid out as a table. */}
      <table role="table">
        <thead role="rowgroup">
          <tr role="row">
            <th role="columnheader" scope="col">{part}</th>
            <th role="columnheader" scope="col" className="now">{now}</th>
            {parted && <th role="columnheader" scope="col" className="part-of">{block.part}</th>}
            {usual && <th role="columnheader" scope="col" className="usual">{usual}</th>}
            {usual && <th role="columnheader" scope="col" className="gap">{gap}</th>}
            {!parted && <td aria-hidden="true" />}
          </tr>
        </thead>
        <tbody role="rowgroup">
          {(all ? rows : rows.slice(0, fits)).map((row) => (
            <Line key={row.label} row={row} usual={before} most={most} part={parted} />
          ))}
        </tbody>
        {!parted && (
          <tfoot role="rowgroup">
            <Line row={block.whole} usual={before} most={most} whole />
          </tfoot>
        )}
      </table>
      {block.rows.length > fits && (
        <Button className="link" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Show fewer" : block.every}
        </Button>
      )}
      {block.note && <p className="quiet">{block.note}</p>}
    </section>
  );
}
