import { memo, useCallback, useEffect, useRef, useState } from "react";
import { get, post, type Aside, type Block, type Opens, type Outcome, type Proposal, type Way } from "./api";
import { Confirm } from "./Confirm";
import { Gathered } from "./Gathered";
import { Empty, Mark, Message, Said, useSaid } from "./messages";
import { Box, Button, choices, Field, List, picks } from "./parts";
import { useUnfold } from "./SeeRows";
import { done, Fields, filled, Heading, Info, plural, useAction } from "./shared";

type Of = Extract<Block, { type: "sheet" }>;
type Action = Of["actions"][number];

const takes = ({ ticks }: Action, ticked: number) => (ticks === "some" ? ticked > 0 : ticks === "one" ? ticked === 1 : true);

const FEW = 3;
/** The first amount. One that a phone shows elsewhere, or not at all, is not it. */
const first = (columns: Of["columns"]) => columns.findIndex(({ number, phone }) => number && phone === "labelled");

/** An answer chosen on a row: in which row and column, what it was and what it is to be. */
type Edited = { value: string; name: string; at: number; from: string; to: string };
/** Answers chosen here that the rows from the server don't show yet, by row and column. */
type Chosen = ReadonlyMap<string, { to: string; saved: boolean }>;
const cellKey = (value: string, at: number) => `${at} ${value}`;

/** The words of a cell, with what stands beside them. */
const Words = ({ cell, aside }: { cell: string; aside: Aside | null }) =>
  aside?.how === "guess" || aside?.how === "known" ? (
    <Mark name={cell} what={aside.text} guess={aside.how === "guess"} />
  ) : (
    <>
      {aside?.how === "quiet" ? <span className="quiet">{cell}</span> : cell}
      {aside?.text && <span className="aside"> {aside.text}</span>}
    </>
  );

type Lined = {
  entry: Of["entries"][number];
  columns: Of["columns"];
  named: number;
  owner: boolean;
  ticking: boolean; // there is something to do with the rows that are ticked
  on: boolean;
  locked: boolean;
  chosen: Chosen | null; // null when none of them is on this row, so that other rows aren't drawn again
  marked: boolean;
  onTick: (which: string[], to: boolean) => void;
  onEdit: (edited: Edited) => void;
  open: boolean; // it stands beside the list
  onOpen: ((pick: string) => void) | undefined;
};

/** A row, and what its first amount is made of, in a row of its own under it. */
function Opening(line: Lined) {
  const unfold = useUnfold(line.entry.rows);
  return (
    <>
      <Cells {...line} unfold={unfold} />
      {unfold.rows && (
        <tr role="row" className="under">
          <td role="cell" colSpan={line.columns.length}>
            {unfold.rows}
          </td>
        </tr>
      )}
    </>
  );
}

const Line = memo(function Line(line: Lined) {
  return line.entry.rows ? <Opening {...line} /> : <Cells {...line} />;
});

function Cells({
  entry,
  columns,
  named,
  owner,
  ticking,
  on,
  locked,
  chosen,
  marked,
  onTick,
  onEdit,
  open,
  onOpen,
  unfold,
}: Lined & { unfold?: ReturnType<typeof useUnfold> }) {
  const { cells, value, now, beside, opens } = entry;
  const name = cells[named] ?? "";
  const size = first(columns); // it stands beside the name
  return (
    <tr role="row" className={on ? "on" : marked || open ? "changed" : undefined}>
      {owner && ticking && (
        <td role="cell" className="box">
          {value !== null && (
            <label>
              <Box name={cells.join(", ")} on={on} busy={locked} onTick={(to) => onTick([value], to)} />
            </label>
          )}
        </td>
      )}
      {cells.map((cell, at) => {
        const column = columns[at];
        const stands = now[at] ?? null;
        const edit = owner && value !== null && stands !== null ? column?.edit : null;
        const mine = value === null ? undefined : chosen?.get(cellKey(value, at));
        const shown = value === null || stands === null ? null : (mine?.to ?? stands);
        const aside = beside[at] ?? null;
        // What was just chosen here takes the place of what the row said before.
        const blank = shown === "" && (!aside || cell === "") && column?.edit?.blank;
        const face = mine ? undefined : blank ? (
          <>
            <span className="blank">{blank}</span>
            {aside?.text && <span className="aside"> {aside.text}</span>}
          </>
        ) : <Words cell={cell} aside={aside} />;
        const kind = at === named ? "name" : at === size ? "number size" : column?.number ? "number" : "";
        return (
          <td
            key={at}
            role="cell"
            className={column && column.phone !== "labelled" ? `${kind} phone-${column.phone}`.trim() : kind || undefined}
            data-label={column?.label}
          >
            {edit && value !== null && shown !== null ? (
              <List
                className="cell"
                name={`${column?.label}: ${name}${named === 0 ? "" : `, ${cells[0]}`}`}
                value={shown}
                busy={locked}
                options={picks(edit.options)}
                face={beside.length > 0 ? face : undefined}
                first={mine ? undefined : (aside?.pick ?? undefined)}
                onChoose={(to) => onEdit({ value, name, at, from: shown, to })}
              />
            ) : at === named && opens && onOpen ? (
              <>
                <Button className="link open" data-opens={opens} aria-expanded={open} busy={locked} onClick={() => onOpen(opens)}>
                  {cell}
                </Button>
                {aside?.text && <span className="aside"> {aside.text}</span>}
              </>
            ) : at === size && unfold ? (
              <Button ref={unfold.button} className="link" aria-label={`${cell}, ${name}`} aria-expanded={unfold.open} onClick={unfold.toggle}>
                {cell}
              </Button>
            ) : (
              <Words cell={cell} aside={aside} />
            )}
            {column?.after && <span className="narrow-only">{column.after}</span>}
          </td>
        );
      })}
    </tr>
  );
}

/** Rows to look through. A cell that is a list saves the answer chosen there at once, and offers to
 * undo it. Rows can also be ticked, to change them together: a press then only proposes the change,
 * the page shows what the server says it would do, and approves it if the person confirms. */
export function Sheet({
  block,
  owner,
  stale,
  marked,
  arrived = false,
  at,
  noModel,
  onTurn,
  onSort,
  onOpen,
  beside,
  onGather,
  onAsked,
  onChanged,
  onGo,
}: {
  block: Of;
  owner: boolean;
  stale: boolean; // other rows are on their way
  marked?: ReadonlySet<string>; // rows that were just changed
  arrived?: boolean; // the person asked for this part of a long list
  at: string; // names the part that is here, in its order
  noModel: boolean; // there is no model on this computer to ask
  onTurn?: (pick: string) => void; // asks for another part of it
  onSort?: (pick: string) => void; // asks for all of it in another order
  onOpen?: (pick: string) => void; // asks for one of the rows, beside the list
  beside: string | null; // one is open there. This closes it
  onGather?: (are: boolean) => void; // the ticked rows stand beside the list now, or not any more
  onAsked: (key: string, proposal: string) => void;
  onChanged: () => void;
  onGo?: (to: Opens) => void; // to another screen
}) {
  const [on, setOn] = useState<ReadonlyMap<string, string>>(new Map()); // each with the part it was last seen in
  const [what, setWhat] = useState("");
  const [find, setFind] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [asked, setAsked] = useState<{ label: string; proposal: Proposal } | null>(null);
  const { busy, note, act, clear } = useAction();
  const [chosen, setChosen] = useState<Chosen>(new Map());
  const said = useSaid();
  const { say } = said;
  const line = useRef<Promise<void>>(Promise.resolve());
  const latest = useRef({ block, onChanged });
  latest.current = { block, onChanged };
  // The rows just read show what was saved before.
  useEffect(() => {
    setChosen((old) => new Map([...old].filter(([, { saved }]) => !saved)));
  }, [block]);
  const put = (key: string, to: { to: string; saved: boolean } | null) =>
    setChosen((old) => {
      const next = new Map(old);
      if (to) next.set(key, to);
      else next.delete(key);
      return next;
    });
  /** One at a time, in the order they were chosen, so that a second answer on a row finds the first. */
  const edit = useCallback(
    (edited: Edited, undoing = false) => {
      const { value, name, at, from, to } = edited;
      const column = latest.current.block.columns[at];
      const by = column?.edit;
      if (!by) return;
      const key = cellKey(value, at);
      const label = by.options.find(({ pick }) => pick === to)?.label ?? to;
      put(key, { to, saved: false });
      clear();
      line.current = line.current.then(async () => {
        try {
          const { proposal } = await post<{ proposal: string }>(`/api/forms/${by.form}`, {
            values: { [by.field]: to, since: from, rows: value },
          });
          await post<Outcome>(`/api/proposals/${proposal}/approve`); // a refusal throws
          put(key, { to, saved: true });
          const text = `${undoing ? "Undone" : "Saved"}. ${by.called || column.label} is ${undoing ? "back to" : "now"} “${label}” for ${name}.`;
          const back = () => {
            edit({ value, name, at, from: to, to: from }, true);
            top.current?.focus({ preventScroll: true });
          };
          say({ text, undo: undoing ? undefined : back });
        } catch (error) {
          put(key, null);
          say({ text: error instanceof Error ? error.message : String(error), bad: true });
        }
        latest.current.onChanged();
      });
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );
  const top = useRef<HTMLDivElement>(null);

  // The button that was pressed belonged to the rows before, so start at the top of these.
  useEffect(() => {
    if (arrived) top.current?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [at]);
  // What is ticked stays so while other rows are here. One that was here and is gone, or is not as it
  // was, is not what the person ticked.
  useEffect(() => {
    const here = new Set(block.entries.map(({ value }) => value));
    setOn((old) => new Map([...old].flatMap(([value, seen]) => (here.has(value) ? [[value, at]] : seen === at ? [] : [[value, seen]]))));
  }, [block, at]);

  const words = find.toLowerCase().split(/\s+/).filter(Boolean);
  const rows = block.entries.filter(({ cells }) => {
    const text = cells.join(" ").toLowerCase();
    return words.every((word) => text.includes(word));
  });
  const free = rows.flatMap(({ value }) => (value === null ? [] : [value]));
  // Not a row that is hidden by what is looked for here: it must not change unseen. The ones on other
  // pages do count, and the page says how many there are.
  const here = new Set(block.entries.map(({ value }) => value));
  const away = [...on.keys()].filter((value) => !here.has(value));
  const seen = free.filter((value) => on.has(value));
  const ticked = [...seen, ...away];
  const locked = busy || stale || asked !== null;
  const turn = (to: Of["before"]) =>
    to && (
      <Button className="small" busy={locked} onClick={() => onTurn?.(to.pick)}>
        {to.label}
      </Button>
    );
  /** Each row is one line, and two on a phone, so that many of them fit in the window. */
  const lined = block.columns.some(({ phone }) => phone !== "labelled");
  const amount = first(block.columns);
  const turns = onTurn && (block.before || block.after) && (
    <div className="row">
      {turn(block.before)}
      {turn(block.after)}
      {lined && <span className="quiet">{block.note}</span>}
    </div>
  );
  const all = seen.length > 0 && seen.length === free.length;
  const tick = useCallback(
    (which: string[], to: boolean) =>
      setOn((old) => {
        const next = new Map(old);
        for (const value of which) {
          if (to) next.set(value, at);
          else next.delete(value);
        }
        return next;
      }),
    [at],
  );
  const clearAll = useCallback(() => setOn(new Map()), []);
  // One row that is open has the place beside the list, until the person goes back to the ticked ones.
  const one = beside !== null;
  const gathered = block.gather !== null && owner && !one && ticked.length > 0;
  useEffect(() => {
    onGather?.(gathered);
    return () => onGather?.(false);
  }, [onGather, gathered]);
  const ticking = block.actions.length > 0 || block.gather !== null;
  const inline = block.columns.some((column) => column.edit);
  // A row whose answer it is sorted by moves when that changes. The keyboard must not stay behind
  // in its place, on a list that is now of another row.
  const moves = block.columns.some((column) => column.edit && column.sort?.now);

  // More than a few wouldn't fit beside each other, so they are a list of what these rows can take.
  const many = block.actions.length > FEW;
  const can = block.actions.filter((action) => takes(action, ticked.length));
  // With lists on the rows, what to do with ticked ones shows once there are any. An action that
  // takes no row, such as adding one, always shows.
  const bar = block.actions.length > 0 && (!inline || ticked.length > 0 || can.length > 0);
  const todo = can.find(({ label }) => label === what) ?? can[0];

  const propose = (action: Action) => {
    const chosen = action.field ? filled([action.field], values) : {};
    ask({ ...action, values: { ...action.values, ...chosen, rows: ticked.join("\n") } });
  };
  /** Have the change proposed, and show what the server says it would do. */
  const ask = (action: Way) =>
    void act(async () => {
      const { proposal: id } = await post<{ proposal: string }>(`/api/forms/${action.form}`, { values: action.values });
      onAsked(id, id); // from here it waits in To do as well, if the page is closed now
      const { proposals } = await get<{ proposals: Proposal[] }>("/api/proposals");
      const proposal = proposals.find((one) => one.id === id);
      if (!proposal) throw new Error("What it would change can’t be shown. Look for it in To do.");
      setAsked({ label: action.label, proposal });
    });
  const newestOpen = useRef(onOpen);
  newestOpen.current = onOpen;
  const opening = useCallback((pick: string) => newestOpen.current?.(pick), []); // the same one, so that rows aren't drawn again
  const decide = (id: string, action: "approve" | "reject") =>
    void act(async () => {
      try {
        const outcome = await post<Outcome>(`/api/proposals/${id}/${action}`); // a refusal throws
        if (action === "reject") return "Cancelled. Nothing was changed.";
        setOn(new Map());
        setValues({});
        return done(outcome);
      } finally {
        setAsked(null);
        top.current?.focus();
        onChanged();
      }
    });

  return (
    <>
    <section>
      <div ref={top} tabIndex={-1} className="sheet-top">
        {lined ? <h3 className="heard">{block.label}</h3> : <Heading about="sheet">{block.label}</Heading>}
      </div>
      {block.find && (
        <Field name="Find in this list">
          <input value={find} autoComplete="off" disabled={asked !== null} onChange={(event) => setFind(event.target.value)} />
        </Field>
      )}
      {!lined && block.note && <p className="note">{block.note}</p>}
      {!lined && turns}
      {noModel && block.no_model && <p className="quiet">{block.no_model}</p>}
      {rows.length === 0 ? (
        <Empty title={block.entries.length === 0 ? "There is nothing to list." : "Nothing in this list matches that."} />
      ) : (
        <div className="scroll" tabIndex={0} role="group" aria-label={block.label}>
          {/* On a phone each row is a block, and a browser then no longer takes this for a table. The
              roles say that it still is one. */}
          <table role="table" className={`sheet-rows stacks${lined ? " lined" : ""}${block.total.length > 0 ? " summed" : ""}`}>
            <thead role="rowgroup">
              <tr role="row">
                {owner && ticking && (
                  <th role="columnheader" className="box">
                    <label>
                      <Box
                        name="Tick every row shown"
                        on={all}
                        busy={locked || free.length === 0}
                        onTick={(to) => tick(free, to)}
                      />
                    </label>
                  </th>
                )}
                {block.columns.map((column) => (
                  <th
                    key={column.label}
                    role="columnheader"
                    className={`${column.number ? "number" : ""} ${column.phone !== "labelled" ? `phone-${column.phone}` : ""}`.trim() || undefined}
                    aria-sort={column.sort?.now ? (column.sort.now === "up" ? "ascending" : "descending") : undefined}
                  >
                    {column.sort && onSort ? (
                      <Button
                        className="sort"
                        busy={locked}
                        onClick={() => column.sort && onSort(column.sort.now === "up" ? column.sort.down : column.sort.up)}
                      >
                        {column.label}
                        <span aria-hidden="true" className={column.sort.now ? undefined : "idle"}>{column.sort.now === "up" ? "▲" : column.sort.now === "down" ? "▼" : "↕"}</span>
                      </Button>
                    ) : (
                      column.label
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody role="rowgroup">
              {rows.map((entry, index) => {
                const { value } = entry;
                const mine = value !== null && block.columns.some((_, at) => chosen.has(cellKey(value, at)));
                return (
                  <Line
                    key={moves ? (value ?? index) : index}
                    entry={entry}
                    columns={block.columns}
                    named={block.named}
                    owner={owner}
                    ticking={ticking}
                    on={value !== null && on.has(value)}
                    locked={locked}
                    chosen={mine ? chosen : null}
                    marked={value !== null && (marked?.has(value) ?? false)}
                    onTick={tick}
                    onEdit={edit}
                    open={entry.opens !== "" && entry.opens === at}
                    onOpen={onOpen && opening}
                  />
                );
              })}
            </tbody>
            {block.total.length > 0 && (
              <tfoot role="rowgroup">
                <tr role="row">
                  {block.total.map((cell, at) => {
                    const column = block.columns[at];
                    const kind = at === block.named ? "name" : at === amount ? "number size" : column?.number ? "number" : "";
                    const phone = column && column.phone !== "labelled" ? `phone-${column.phone}` : "";
                    const last = at === block.total.length - 1; // it says what the first amount is, where no heading does
                    return (
                      <td key={at} role="cell" className={`${kind} ${phone}`.trim() || undefined}>
                        {last ? <span className="narrow-only">{cell}</span> : cell}
                        {column?.after && <span className="narrow-only">{column.after}</span>}
                      </td>
                    );
                  })}
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      )}
      {block.total.length > 0 && block.note && <p className="quiet">{block.note}</p>}
      {rows.length > 0 && turns}
      {asked && (
        <Confirm
          key={asked.proposal.id}
          title={`${asked.label}: ${plural(asked.proposal.affected_rows ?? 0, "change")}`}
          proposal={asked.proposal}
          busy={busy}
          onDecide={(action) => decide(asked.proposal.id, action)}
        />
      )}
      <p role="status" className="heard">
        {said.all.at(-1)?.text}
      </p>
      {owner && !asked && (block.actions.length > 0 || said.all.length > 0 || note) && (bar || said.all.length > 0 || note) && (
        <div className="row act">
          <Message note={note} />
          <Said all={said.all} busy={locked} onDrop={said.drop} />
          {bar && (
            <>
          <strong aria-live="polite">
            {ticked.length} ticked
            {away.length > 0 && `, ${away.length} on another page`}
            {many && ticked.length === 0 && ". Tick a row to change it"}
          </strong>
          {away.length > 0 && (
            <Button className="link" busy={locked} onClick={() => setOn(new Map())}>
              Untick all
            </Button>
          )}
          {many && (
            <Field name="What to do">
              <List
                name="What to do"
                value={todo?.label ?? ""}
                busy={locked}
                options={choices(can.map(({ label }) => label))}
                onChoose={setWhat}
              />
            </Field>
          )}
          {(many ? (todo ? [todo] : []) : block.actions).map((action) => (
            <div key={action.label} className="together">
              {action.field && <Fields fields={[action.field]} values={values} onChange={setValues} />}
              <Button className="small" busy={locked} off={!takes(action, ticked.length) && (action.ticks === "one" ? "Tick one row." : "Tick a row first.")} onClick={() => propose(action)}>
                {many ? "Continue" : action.label}
              </Button>
            </div>
          ))}
            </>
          )}
        </div>
      )}
      {block.gather && owner && one && ticked.length > 0 && (
        <div className="row act">
          <strong aria-live="polite">{ticked.length} ticked</strong>
          <Button className="small" busy={locked} onClick={() => beside && onOpen?.(beside)}>
            Go on with these
          </Button>
          <Button className="link" busy={locked} onClick={clearAll}>
            Untick all
          </Button>
        </div>
      )}
      {owner && block.goes && onGo && (
        <Button className="link" busy={locked} onClick={() => block.goes && onGo(block.goes.to)}>
          {block.goes.label}
        </Button>
      )}
      {lined && owner && block.gather && (
        <p className="quiet">
          How changing one, or many, works <Info about="sheet" />
        </p>
      )}
      {!owner && <p className="quiet">Only an owner can change these.</p>}
    </section>
    {block.gather && gathered && (
      <Gathered gather={block.gather} rows={ticked} away={away.length} busy={locked} onClear={clearAll} />
    )}
    </>
  );
}
