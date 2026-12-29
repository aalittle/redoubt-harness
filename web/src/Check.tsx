import { useEffect, useRef, useState } from "react";
import type { Block, Word } from "./api";
import { Choices } from "./Choices";
import { counted, effects, type Checked } from "./effects";
import { Box, Button } from "./parts";
import { Heading, plural } from "./shared";
import { first, isOn, moved, set } from "./ticks";

type Of = Extract<Block, { type: "check" }>;
type Row = Of["entries"][number];

/** A change to check before it is saved: the lists that say which rows, the change, the rows, and
 * what the ticked ones do. The page adds that up itself, so it is right after every tick. */
export function Check({
  block,
  pick,
  item,
  owner,
  picks,
  busy,
  onChoose,
  onSave,
  onCancel,
}: {
  block: Of;
  pick: string | null; // what the lists of `block` are set to
  item: string; // what the pack calls one row
  owner: boolean;
  picks: string[]; // the lists as they were just set, `which` first and then `change`
  busy: boolean;
  onChoose: (at: number, pick: string) => void;
  onSave: (rows: Row[]) => void;
  onCancel: () => void;
}) {
  // Setting a list to something else keeps what the person ticked and unticked.
  const [held, setTicks] = useState(() => first(pick, block.entries));
  const ticks = held.pick === pick ? held : moved(held, pick, block.entries);
  if (ticks !== held) setTicks(ticks);
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    top.current?.focus();
  }, []); // it took the place of what was here
  const ticked = block.entries.filter((row) => isOn(ticks, row));
  const on = new Set(ticked.map(({ value }) => value));
  const all = ticked.length === block.entries.length;
  const sums: Checked[] = block.effect ? effects(block.effect, ticked) : [];
  const lists = (words: Word[], from: number) => (
    <div className="filters">
      {words.map((word, at) =>
        word.options.length === 0 ? null : (
          <div key={word.name} className="field">
            <span aria-hidden="true">{word.name}</span>
            <Choices word={word} chosen={picks[from + at] ?? word.chosen} onChoose={(to) => onChoose(from + at, to)} />
          </div>
        ),
      )}
    </div>
  );
  return (
    <section className="check" aria-busy={busy}>
      <div ref={top} tabIndex={-1} className="sheet-top">
        <Heading about="check">{counted(block.title, ticked.length)}</Heading>
      </div>
      <p className="lead">Check what was understood. You can change any list, or untick a row.</p>
      <div className="understood">
        <h3>Which ones</h3>
        {lists(block.which, 0)}
        <h3>What to change</h3>
        {lists(block.change, block.which.length)}
      </div>
      {block.prompt && <p className="note">{block.prompt}</p>}
      {block.entries.length > 0 && (
        <>
          <p className="row ticks">
            <strong aria-live="polite">
              {ticked.length} of {block.entries.length} ticked
            </strong>
            {owner && (
              <Button
                className="link"
                busy={busy}
                onClick={() => setTicks(set(ticks, block.entries.map(({ value }) => value), !all))}
              >
                {all ? "Untick all" : "Tick all"}
              </Button>
            )}
          </p>
          <div className="scroll" tabIndex={0} role="group" aria-label="What would change">
            <table className="sheet-rows">
              <thead>
                <tr>
                  {owner && (
                    <th className="box">
                      <span className="heard">Ticked</span>
                    </th>
                  )}
                  {block.columns.map((column) => (
                    <th key={column.label} className={column.number ? "number" : undefined}>
                      {column.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {block.entries.map(({ cells, value }) => (
                  <tr key={value} className={on.has(value) ? "on" : undefined}>
                    {owner && (
                      <td className="box">
                        <label>
                          <Box
                            name={cells.join(", ")}
                            on={on.has(value)}
                            busy={busy}
                            onTick={(to) => setTicks(set(ticks, [value], to))}
                          />
                        </label>
                      </td>
                    )}
                    {cells.map((cell, at) => (
                      <td key={at} className={block.columns[at]?.number ? "number" : undefined}>
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {block.notes.map((note) => (
        <p key={note} className="quiet">
          {note}
        </p>
      ))}
      {block.effect && ticked.length > 0 && (
        <div className="effect">
          <h3>{block.effect.label}</h3>
          <dl>
            {sums.map(({ label, now, later, by }) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>
                  {by === "" ? (
                    <>{now}, no change</>
                  ) : (
                    <>
                      {now} to <strong>{later}</strong> <span className="quiet">({by})</span>
                    </>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      <div className="row act">
        {owner && (
          <Button
            className="main"
            busy={busy} off={ticked.length === 0 ? "Tick a row first." : block.saving === null && "Choose what to change first."}
            onClick={() => onSave(ticked)}
          >
            Save {plural(ticked.length, "change")}
          </Button>
        )}
        <Button busy={busy} onClick={onCancel}>
          Cancel
        </Button>
        <span className="quiet">
          {owner ? "Nothing is saved yet." : `Only an owner can change a ${item}.`}
        </span>
      </div>
    </section>
  );
}
