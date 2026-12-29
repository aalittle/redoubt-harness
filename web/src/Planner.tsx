import { useEffect, useRef, useState } from "react";
import { Confirm } from "./Confirm";
import { Saving, Single, Which } from "./Goals";
import { Message } from "./messages";
import { Newer } from "./Newer";
import { Button, List } from "./parts";
import {
  amountOf,
  both,
  digits,
  first,
  inside,
  money,
  often,
  read,
  segments,
  sums,
  tried,
  used,
  values,
  type Draft,
  type Planning,
  type Shared,
} from "./plan";
import { useSaving } from "./saving";
import { useUnfold } from "./SeeRows";

const FIRST = 12; // rows in view, before the smaller ones

type Row = Planning["rows"][number];

/** An amount that is typed. While the field has the keyboard it shows what was typed, also nothing. */
function Amount({
  label,
  size,
  busy,
  onSet,
}: {
  label: string;
  size: number;
  busy: boolean;
  onSet: (size: number) => void;
}) {
  const [typed, setTyped] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);
  const typing = typed !== null;
  // So that typing takes the place of the amount. Not in onFocus: the commas go after that, and a
  // new value drops what was selected.
  useEffect(() => {
    if (typing) field.current?.select();
  }, [typing]);
  return (
    <input
      ref={field}
      className="amount"
      inputMode="decimal"
      autoComplete="off"
      aria-label={label}
      value={typed ?? Math.round(size).toLocaleString("en-US")}
      readOnly={busy}
      onFocus={() => setTyped(String(Math.round(size)))}
      onChange={(event) => {
        const text = digits(event.target.value);
        setTyped(text);
        const next = read(text);
        if (next !== null) onSet(next);
      }}
      onBlur={() => setTyped(null)}
    />
  );
}

/** Amounts for the next period beside this one. All of it is only on the page until the person
 * presses Save and then confirms what the server says it would save. */
export function Planner({
  block,
  kept,
  over,
  owner,
  stale,
  onKeep,
  onAsked,
  onSaved,
  onWhole,
}: {
  block: Planning;
  kept: Draft | undefined; // what was typed here before, also on the other step
  over: boolean; // another plan was saved since
  owner: boolean;
  stale: boolean;
  onKeep: (draft: Draft | undefined) => void;
  onAsked: (key: string, proposal: string) => void;
  onSaved: () => void;
  onWhole?: (pick: string) => void; // to the step with all of the plan
}) {
  const top = useRef<HTMLDivElement>(null);
  const saved = () => {
    onKeep(undefined); // what is saved is read again
    onSaved();
  };
  const { asked, busy, note, save, decide } = useSaving(
    block.form,
    top,
    onAsked,
    saved,
    () => onKeep(kept),
    onSaved,
  );
  const draft = kept ?? first(block);
  const locked = busy || stale || asked !== null;
  const shared: Shared = { block, draft, locked, onPut: (changed) => onKeep({ ...draft, ...changed }) };
  const next = block.periods[2];
  /** What was pressed goes with what was typed, so the keyboard goes to the top of this. */
  const drop = () => {
    onKeep(undefined);
    top.current?.focus();
  };
  const newer = over && (
    <Newer what="a newer plan" was={block.was}>
      <Both block={block} draft={draft} busy={locked} onDrop={drop} />
    </Newer>
  );
  if (block.goals) {
    return (
      <div className="planner goals" ref={top} tabIndex={-1}>
        {newer}
        <Single {...shared} />
        <Saving {...shared} />
        <p className="quiet">
          {kept && draft.begun ? "Not saved yet. " : ""}
          <Button className="link" onClick={() => onWhole?.(block.whole)}>
            See the whole plan
          </Button>
          {owner ? " to save it." : "."}
        </p>
      </div>
    );
  }
  if (!draft.begun) {
    const [start, none] = [block.starts[0], block.starts[block.starts.length - 1]];
    const begin = (at: number) => {
      shared.onPut({ begun: true, start: at });
      top.current?.focus();
    };
    return (
      <div className="planner" ref={top} tabIndex={-1}>
        <div className="row">
          {start !== none && (
            <Button className="main" busy={locked} onClick={() => begin(0)}>
              Start from {inside(start?.label)}
            </Button>
          )}
          <Button busy={locked} onClick={() => begin(block.starts.length - 1)}>
            Start from {inside(none?.label)}
          </Button>
        </div>
      </div>
    );
  }
  const per = often(block);
  const { next: total, goal, left } = sums(block, draft);
  const show = (size: number) => money(block.unit, size / per);
  const rest = left >= 0 ? "Left over" : "Short by";
  return (
    <div className="planner whole" ref={top} tabIndex={-1}>
      {newer}
      <Divided block={block} draft={draft} />
      <Rows {...shared} />
      <div className="beside-it">
        <section className="what-is-left">
          <h2>What is left in {next}</h2>
          <dl>
            <div>
              <dt>{block.into}</dt>
              <dd>
                <Amount
                  label={`${block.into} in ${next}, a ${block.each}, in ${block.unit}`}
                  size={draft.into / per}
                  busy={locked}
                  onSet={(size) => shared.onPut({ into: size * per })}
                />
              </dd>
            </div>
            <div>
              <dt>{block.total} in the plan</dt>
              <dd>{show(total)}</dd>
            </div>
            {goal > 0 && (
              <div>
                <dt>
                  {draft.goal.name || "To save"}, by the end of {block.months[draft.goal.by - 1]}
                </dt>
                <dd>{show(goal)}</dd>
              </div>
            )}
            <div className="end">
              <dt>{rest}</dt>
              <dd aria-live="polite">{show(Math.abs(left))}</dd>
            </div>
          </dl>
          <Message note={note} />
          {asked ? (
            <Confirm title={`Save the plan for ${next}`} proposal={asked} action="Confirm" busy={busy} onDecide={decide} />
          ) : owner ? (
            <>
              <Button className="main" busy={locked} onClick={() => save(values(block, draft))}>
                {over ? "Save yours in its place" : "Save this plan"}
              </Button>
              {kept && (
                <p className="quiet">
                  Not saved yet. What you typed is kept if you leave this page.{" "}
                  <Button className="link" busy={locked} onClick={drop}>
                    Start over
                  </Button>
                </p>
              )}
            </>
          ) : (
            <p className="quiet">You can try an amount. Only an owner can save the plan.</p>
          )}
        </section>
        <Trying {...shared} />
      </div>
      {/* On a narrow page the sums are far below the amounts. The same words are read out there. */}
      <p className="still" aria-hidden="true">
        {rest} <strong>{show(Math.abs(left))}</strong>
      </p>
    </div>
  );
}

/** What the amounts that nobody set come from. It stands among the filters. */
export function StartFrom({ block, draft, onKeep }: { block: Planning; draft: Draft; onKeep: (draft: Draft) => void }) {
  // Another plan was saved since, so where this one came from is not among the starts any more.
  const label = draft.carried ? "yours, as typed" : block.starts[draft.start]?.label;
  return (
    <div className="field">
      <List
        name="Start from"
        value={draft.carried ? "" : String(draft.start)}
        face={
          <>
            <span className="quiet">Start from</span> {label}
          </>
        }
        options={block.starts.map((start, at) => ({ value: String(at), label: start.label }))}
        onChoose={(start) => onKeep({ ...draft, start: Number(start), carried: false })}
      />
    </div>
  );
}

/** The plan that is saved beside what was typed: only what differs. */
function Both({ block, draft, busy, onDrop }: { block: Planning; draft: Draft; busy: boolean; onDrop: () => void }) {
  const [open, setOpen] = useState(false);
  const { rows, theirs, mine } = both(block, draft);
  const show = (size: number) => money(block.unit, size / often(block));
  return (
    <>
      {open && rows.length > 0 && (
        <section className="beside">
          <table role="table">
            <thead role="rowgroup">
              <tr role="row">
                <th role="columnheader" scope="col">What differs, a {block.each}</th>
                <th role="columnheader" scope="col" className="usual">Saved</th>
                <th role="columnheader" scope="col" className="now">Yours</th>
              </tr>
            </thead>
            <tbody role="rowgroup">
              {rows.map((row) => (
                <tr key={row.label} role="row">
                  <th role="rowheader" scope="row">{row.label}</th>
                  <td role="cell" className="usual">
                    <span className="named">Saved </span>
                    {show(row.theirs)}
                  </td>
                  <td role="cell" className="now">{show(row.mine)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot role="rowgroup">
              <tr role="row">
                <th role="rowheader" scope="row">What is left</th>
                <td role="cell" className="usual">
                  <span className="named">Saved </span>
                  {show(theirs)}
                </td>
                <td role="cell" className="now">{show(mine)}</td>
              </tr>
            </tfoot>
          </table>
        </section>
      )}
      {open && rows.length === 0 && <p>Every amount is the same in both.</p>}
      <div className="row">
        <Button className="small" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Close" : "See both"}
        </Button>
        <Button className="link" busy={busy} onClick={onDrop}>
          Use the saved one, and drop yours
        </Button>
      </div>
    </>
  );
}

/** This period and the plan, each as one bar on the same scale. It follows what is typed. Every
 * amount in it is in the table under it, or adds up from there. */
function Divided({ block, draft }: Pick<Shared, "block" | "draft">) {
  const [, now, next] = block.periods;
  const per = often(block);
  const parts = segments(block, draft);
  const total = sums(block, draft);
  const aside = block.aside?.size ?? 0;
  const goal = draft.goal.name || "To save";
  const into = block.into_now ?? 0;
  const kept = Math.max(0, into - total.now - aside);
  const most = Math.max(1, into, draft.into, total.now + aside, total.next + total.goal);
  const own = (key: "now" | "next") =>
    parts.map((part, at) => ({ label: part.label, size: part[key], paint: `var(--hue-${at})` }));
  const bars = [
    {
      name: now,
      sum: total.now,
      pieces: [
        ...own("now"),
        { label: block.aside?.label ?? "", size: aside, paint: "var(--line)" },
        { label: "Left over", size: kept, paint: "var(--rest)" },
      ],
    },
    {
      name: `${next} plan`,
      sum: total.next,
      pieces: [
        ...own("next"),
        { label: goal, size: total.goal, paint: "var(--ink)" },
        { label: "Left over", size: Math.max(0, total.left), paint: "var(--rest)" },
      ],
    },
  ];
  const key = new Map(bars.flatMap(({ pieces }) => pieces.flatMap((one) => (one.size > 0 ? [[one.label, one.paint]] : []))));
  const show = (size: number) => money(block.unit, size / per);
  return (
    <section className="drawn divided">
      <h2>How the plan divides</h2>
      {bars.map(({ name, sum, pieces }) => {
        const seen = pieces.filter(({ size }) => size > 0);
        return (
          <div key={name}>
            <p className="line-head">
              <strong>{name}</strong>
              <span>
                {block.total} <strong>{show(sum)}</strong>
              </span>
            </p>
            <div
              className="split"
              role="img"
              aria-label={`${name}. ${seen.map((one) => `${one.label}: ${show(one.size)}`).join(", ")}`}
            >
              {seen.map((one) => (
                <i
                  key={one.label}
                  title={`${one.label}: ${show(one.size)}`}
                  style={{ width: `${(one.size / most) * 100}%`, background: one.paint }}
                />
              ))}
            </div>
          </div>
        );
      })}
      <ul className="key">
        {[...key].map(([label, paint]) => (
          <li key={label} className="box" style={{ "--box": paint } as React.CSSProperties}>
            {label}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Every amount, the largest first. On a phone each row is a name, and its field beside it. */
function Rows({ block, draft, locked, onPut }: Shared) {
  const [all, setAll] = useState(false);
  const [before, now, next] = block.periods;
  const per = often(block);
  const show = (size: number) => money(block.unit, size / per);
  const rows = used(block, draft);
  const small = rows.slice(FIRST);
  const has = block.rows.some((row) => row.before !== null);
  const total = sums(block, draft);
  const drop = (name: string) => {
    const { [name]: _, ...amounts } = draft.amounts;
    onPut({ amounts });
  };
  return (
    <section className="beside">
      <h2>{block.label}</h2>
      {/* The roles are said again, because a phone's rows are no longer laid out as a table. */}
      <table role="table">
        <thead role="rowgroup">
          <tr role="row">
            <th role="columnheader" scope="col">
              {block.thing.slice(0, 1).toUpperCase() + block.thing.slice(1)}
            </th>
            {has && <th role="columnheader" scope="col" className="usual">{before}</th>}
            <th role="columnheader" scope="col" className="now">{now}</th>
            <th role="columnheader" scope="col" className="next">
              {next}, {block.unit}
            </th>
            <th role="columnheader" scope="col" className="gap">Change</th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          {(all ? rows : rows.slice(0, FIRST)).map((row) => (
            <Line
              key={row.name}
              row={row}
              block={block}
              has={has}
              size={amountOf(draft, row)}
              busy={locked}
              onSet={(size) => onPut({ amounts: { ...draft.amounts, [row.name]: size * per } })}
              onDrop={row.name in draft.amounts ? () => drop(row.name) : null}
            />
          ))}
        </tbody>
        <tfoot role="rowgroup">
          <tr role="row">
            <th role="rowheader" scope="row">{block.total}</th>
            {has && <td role="cell" className="usual">{show(total.before)}</td>}
            <td role="cell" className="now">
              <span className="named">{now}: </span>
              {show(total.now)}
            </td>
            <td role="cell" className="next">{show(total.next)}</td>
            <td role="cell" className="gap">{apart(block.unit, (total.next - total.now) / per)}</td>
          </tr>
        </tfoot>
      </table>
      {small.length > 0 && (
        <Button className="link" aria-expanded={all} onClick={() => setAll(!all)}>
          {all
            ? "Show fewer"
            : `${small.length} smaller ones, together ${show(small.reduce((sum, row) => sum + amountOf(draft, row), 0))}`}
        </Button>
      )}
      <p className="quiet">{block.note}</p>
    </section>
  );
}

const apart = (unit: string, size: number) =>
  Math.round(size) === 0 ? "Same" : `${size > 0 ? "+" : ""}${money(unit, size)}`;

function Line({
  row,
  block,
  has,
  size,
  busy,
  onSet,
  onDrop,
}: {
  row: Row;
  block: Planning;
  has: boolean; // there is a period before this one
  size: number;
  busy: boolean;
  onSet: (size: number) => void;
  onDrop: (() => void) | null; // null: nobody set it
}) {
  const { open, button, toggle, rows } = useUnfold(row.question ?? "");
  const [, now, next] = block.periods;
  const per = often(block);
  const was = money(block.unit, row.now / per);
  const gap = Math.round((size - row.now) / per);
  return (
    <>
      <tr role="row">
        <th role="rowheader" scope="row">
          {row.name}
          {onDrop && (
            <Button className="link put-back" busy={busy} onClick={onDrop}>
              Put back<span className="heard"> the amount for {row.name}</span>
            </Button>
          )}
        </th>
        {has && <td role="cell" className="usual">{money(block.unit, (row.before ?? 0) / per)}</td>}
        <td role="cell" className="now">
          <span className="named">{now}: </span>
          {row.question === null ? (
            was
          ) : (
            <Button
              ref={button}
              className="link"
              data-question={row.question}
              aria-label={`${was}, ${row.name} in ${now}`}
              aria-expanded={open}
              onClick={toggle}
            >
              {was}
            </Button>
          )}
          {gap !== 0 && (
            <span className="named">
              , now {money(block.unit, Math.abs(gap))} {gap > 0 ? "more" : "less"}
            </span>
          )}
        </td>
        <td role="cell" className="next">
          <Amount
            label={`${row.name} in ${next}, a ${block.each}, in ${block.unit}`}
            size={size / per}
            busy={busy}
            onSet={onSet}
          />
        </td>
        <td role="cell" className="gap">{apart(block.unit, gap)}</td>
      </tr>
      {rows && (
        <tr role="row" className="under">
          <td role="cell" colSpan={has ? 5 : 4}>
            {rows}
          </td>
        </tr>
      )}
    </>
  );
}

/** What one change would do. It is worked out here, and the plan stays as it is. */
function Trying({ block, draft, locked }: Shared) {
  const [name, setName] = useState(block.rows[0]?.name ?? "");
  const [size, setSize] = useState<number | null>(null); // null: as it is in the plan
  const row = block.rows.find((one) => one.name === name);
  if (!row) return null;
  const per = often(block);
  const { left, gap } = tried(block, draft, name, size ?? amountOf(draft, row));
  const show = (amount: number) => money(block.unit, Math.abs(amount) / per);
  const would = left < 0 ? `You would be short by ${show(left)}` : `Left over would be ${show(left)}`;
  return (
    <section className="trying">
      <h2>Try an amount</h2>
      <p>See what one change does, without changing the plan.</p>
      <div className="pairing">
        <Which
          block={block}
          name={`Which ${block.thing} to try`}
          value={name}
          busy={locked}
          onChoose={(next) => {
            setName(next);
            setSize(null);
          }}
        />
        <Amount
          key={name}
          label={`${name} to try, a ${block.each}, in ${block.unit}`}
          size={(size ?? amountOf(draft, row)) / per}
          busy={locked}
          onSet={(next) => setSize(next * per)}
        />
      </div>
      <p aria-live="polite">
        {Math.round(gap / per) === 0
          ? "This is what the plan has."
          : `${would}, which is ${show(gap)} ${gap > 0 ? "more" : "less"}.`}
      </p>
    </section>
  );
}
