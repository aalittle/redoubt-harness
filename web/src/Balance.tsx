import { useEffect, useRef, useState } from "react";
import { added, first, read, typed, values, type Balance, type Line } from "./held";
import { Switch } from "./Choices";
import { Confirm } from "./Confirm";
import { Message } from "./messages";
import { Newer } from "./Newer";
import { share } from "./Figures";
import { Button, choices, List } from "./parts";
import { useSaving } from "./saving";
import { SeeRows } from "./SeeRows";
import { Info } from "./shared";

/** Two lists of amounts for one day, and the form in which a person types all of them. */
export function Balanced({
  block,
  kept,
  over,
  owner,
  stale,
  percent,
  onPercent,
  onKeep,
  onAsked,
  onSaved,
}: {
  block: Balance;
  kept: Line[] | undefined; // what was typed here before and not saved
  over: boolean; // other amounts were saved since
  owner: boolean;
  stale: boolean;
  percent: boolean; // differences are shown in percent
  onPercent: (percent: boolean) => void;
  onKeep: (lines: Line[] | undefined) => void;
  onAsked: (key: string, proposal: string) => void;
  onSaved: () => void;
}) {
  const [pressed, setPressed] = useState(false);
  const top = useRef<HTMLElement>(null);
  const form = useRef<HTMLElement>(null);
  const saved = () => {
    onKeep(undefined); // what is saved is read again
    setPressed(false);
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
  const open = owner && (pressed || !block.typed || kept !== undefined);
  const locked = busy || stale || asked !== null;
  const lines = kept ?? first(block);
  const [last, setLast] = useState<number | null>(null); // the line that is typed in now
  const typing = useRef<HTMLInputElement>(null); // its field
  const put = (at: number, changed: Partial<Line>) =>
    onKeep(lines.map((line, index) => (index === at ? { ...line, ...changed } : line)));
  const add = (side: string) => {
    fresh.current = true;
    onKeep([...lines, added(side)]);
  };
  const fresh = useRef(false); // a line was just added, and its name comes next
  useEffect(() => {
    if (!fresh.current) return;
    fresh.current = false;
    const names = form.current?.querySelectorAll<HTMLElement>("[data-line]") ?? [];
    [...names].find((one) => one.dataset.line === String(lines.length - 1))?.focus();
  }, [lines.length]);
  useEffect(() => {
    if (pressed) form.current?.focus();
  }, [pressed]);
  // So that typing takes the place of the amount. Not in onFocus: the commas go after that, and a
  // new value drops what was selected.
  useEffect(() => {
    typing.current?.select();
  }, [last]);
  const money = (size: number) => `${block.unit}${Math.round(size).toLocaleString("en-US")}`;
  return (
    <section className="balance" ref={top} tabIndex={-1}>
      {over && (
        <Newer what="newer amounts" was={block.values.was ?? ""}>
          <p>The saved ones are in the lists, and yours are in the fields under them.</p>
          <div className="row">
            <Button
              className="link"
              busy={locked}
              onClick={() => {
                onKeep(undefined);
                setPressed(false);
                top.current?.focus();
              }}
            >
              Use the saved ones, and drop yours
            </Button>
          </div>
        </Newer>
      )}
      <div className="two">
        {block.typed && (
          <div className="lists">
            {block.before && (
              <Switch
                word={{
                  name: "Difference in",
                  options: [
                    { pick: "amount", label: block.unit },
                    { pick: "percent", label: "%" },
                  ],
                }}
                chosen={percent ? "percent" : "amount"}
                onChoose={(pick) => onPercent(pick === "percent")}
              />
            )}
            {block.sides.map((side) => (
              <Held key={side.key} side={side} now={block.now} before={block.before} percent={percent} money={money} />
            ))}
          </div>
        )}
        {block.past.length > 0 && <Each block={block} />}
      </div>
      <p className="quiet">{block.note}</p>
      {!open && <Message note={note} />}
      {owner && !open && (
        <Button busy={stale} onClick={() => setPressed(true)}>
          {block.action}
        </Button>
      )}
      {!owner && <p className="quiet">Only an owner can type these amounts.</p>}
      {open && (
        <section className="amounts-form" ref={form} tabIndex={-1} aria-label={block.label}>
          <div className="heading">
            <h3>{block.label}</h3>
            <Info about="balance" />
          </div>
          <p>{block.prompt}</p>
          {block.sides.map((side) => (
            <div key={side.key}>
              <table className="plan">
                <caption>{side.label}</caption>
                <thead>
                  <tr>
                    <th scope="col">Name</th>
                    <th scope="col" className="older">
                      Where it’s from
                    </th>
                    {block.before && (
                      <th scope="col" className="number">
                        {block.before}
                      </th>
                    )}
                    <th scope="col" className="number">
                      {block.now}, {block.unit}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {lines.map((line, at) => {
                    if (line.side !== side.key) return null;
                    const name = line.name.trim() || "the new line";
                    return (
                      <tr key={at}>
                        <th scope="row">
                          {line.added ? (
                            <input
                              data-line={at}
                              aria-label={`Name, in ${side.label}`}
                              placeholder="Name"
                              maxLength={40}
                              autoComplete="off"
                              value={line.name}
                              readOnly={locked}
                              onChange={(event) => put(at, { name: event.target.value })}
                            />
                          ) : (
                            line.name
                          )}
                        </th>
                        <td className="older">
                          <List
                            name={`Where the amount for ${name} is from`}
                            value={line.source}
                            busy={locked}
                            options={[{ value: "", label: "Not said" }, ...choices(block.sources)]}
                            onChoose={(source) => put(at, { source })}
                          />
                        </td>
                        {block.before && (
                          <td className="number">{line.before === null ? "None" : money(line.before)}</td>
                        )}
                        <td className="number">
                          <input
                            inputMode="decimal"
                            autoComplete="off"
                            aria-label={`${name} now, in ${block.unit}`}
                            value={last === at ? line.size : read(line.size)}
                            readOnly={locked}
                            onFocus={(event) => {
                              typing.current = event.target;
                              setLast(at);
                            }}
                            onBlur={() => {
                              typing.current = null;
                              setLast(null);
                            }}
                            onChange={(event) => put(at, { size: typed(event.target.value) })}
                          />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <Button className="link" busy={locked} onClick={() => add(side.key)}>
                {side.add}
              </Button>
            </div>
          ))}
          <Message note={note} />
          {asked ? (
            <Confirm title={block.save} proposal={asked} busy={busy} onDecide={decide} />
          ) : (
            <div className="row">
              <Button className="main" busy={locked} onClick={() => save(values(block, lines))}>
                {over ? "Save yours in their place" : block.save}
              </Button>
              {(kept || block.typed) && (
                <Button
                  busy={locked}
                  onClick={() => {
                    onKeep(undefined);
                    setPressed(false);
                    top.current?.focus();
                  }}
                >
                  {block.typed ? "Cancel" : "Start over"}
                </Button>
              )}
            </div>
          )}
        </section>
      )}
    </section>
  );
}

/** What was typed for one side, beside what it was a period ago. */
function Held({
  side,
  now,
  before,
  percent,
  money,
}: {
  side: Balance["sides"][number];
  now: string;
  before: string;
  percent: boolean;
  money: (size: number) => string;
}) {
  const typed = side.rows.filter(({ size }) => size !== null);
  return (
    <section className="beside">
      {/* The roles are said again, because a phone's rows are no longer laid out as a table. */}
      <table role="table">
        <thead role="rowgroup">
          <tr role="row">
            <th role="columnheader" scope="col">{side.label}</th>
            <th role="columnheader" scope="col" className="now">{now}</th>
            {before && <th role="columnheader" scope="col" className="usual">{before}</th>}
            {before && <th role="columnheader" scope="col" className="gap">Difference</th>}
          </tr>
        </thead>
        <tbody role="rowgroup">
          {typed.map((row) => (
            <tr key={row.name} role="row">
              <th role="rowheader" scope="row">
                {row.name}
                {row.source && <small>{row.source}</small>}
              </th>
              <td role="cell" className="now">{row.value}</td>
              {before && (
                <td role="cell" className="usual">
                  <span className="named">{before} </span>
                  {row.before === null ? "None" : money(row.before)}
                </td>
              )}
              {before && <td role="cell" className="gap">{percent ? row.gap_percent : row.gap}</td>}
            </tr>
          ))}
        </tbody>
        <tfoot role="rowgroup">
          <tr role="row">
            <th role="rowheader" scope="row">Together</th>
            <td role="cell" className="now">{side.total}</td>
            {before && (
              <td role="cell" className="usual">
                <span className="named">{before} </span>
                {side.before}
              </td>
            )}
            {before && <td role="cell" className="gap">{percent ? side.gap_percent : side.gap}</td>}
          </tr>
        </tfoot>
      </table>
    </section>
  );
}

/** The one side less the other, each period. */
function Each({ block }: { block: Balance }) {
  const most = Math.max(1, ...block.past.map(({ size }) => Math.abs(size)));
  return (
    <section className="each-year">
      <h2>{block.past_label}</h2>
      <ul>
        {block.past.map((one) => (
          <li key={one.label}>
            <div className="line-head">
              <span>{one.label}</span>
              <span className="amount">{one.value}</span>
            </div>
            <span className={one.size < 0 ? "bar under" : "bar"} aria-hidden="true">
              <span style={{ width: `${share(Math.abs(one.size), most)}%` }} />
            </span>
          </li>
        ))}
      </ul>
      <SeeRows question={block.past_question} of={block.past_label} wide>
        See the amounts
      </SeeRows>
    </section>
  );
}
