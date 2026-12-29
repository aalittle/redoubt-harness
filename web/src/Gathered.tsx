import { useEffect, useRef, useState } from "react";
import { post, type Block, type Together } from "./api";
import { useAsk } from "./AtOnce";
import { AddingUp, Message } from "./messages";
import { Doings } from "./Opened";
import { Button, choices, List } from "./parts";
import { filled, useAction } from "./shared";

type Gather = NonNullable<Extract<Block, { type: "sheet" }>["gather"]>;

const SOON = 120; // ms, so that ticking a few in a row asks once

/** The ticked rows, beside their list. The pack's form says how many and how much, what a change
 * does to the totals, and what else can be done. One press saves all of them or none, with Undo. */
export function Gathered({
  gather,
  rows,
  away,
  busy: locked,
  onClear,
}: {
  gather: Gather;
  rows: string[]; // what the ticked ones send back
  away: number; // how many of them are on another page
  busy: boolean;
  onClear: () => void;
}) {
  const ask = useAsk();
  const { busy, note, act } = useAction();
  const [values, setValues] = useState<Record<string, string>>({}); // what is chosen, whatever is ticked
  const [found, setFound] = useState<{ of: string; is: Together } | null>(null);
  const [why, setWhy] = useState<{ of: string; text: string } | null>(null); // it can't be said
  const [more, setMore] = useState(false); // on a phone, where not all of it has room
  const [again, setAgain] = useState(0);
  const newest = useRef(0);
  const sent = JSON.stringify({ ...gather.values, ...values, rows: rows.join("\n") });
  useEffect(() => {
    const mine = ++newest.current;
    const timer = window.setTimeout(async () => {
      try {
        const is = await post<Together>(`/api/forms/${gather.form}/together`, { values: JSON.parse(sent) });
        if (mine === newest.current) setFound({ of: sent, is });
      } catch (error) {
        if (mine === newest.current) setWhy({ of: sent, text: error instanceof Error ? error.message : String(error) });
      }
    }, SOON);
    return () => window.clearTimeout(timer);
  }, [gather.form, sent, again]);

  const wrong = why?.of === sent && found?.of !== sent ? why.text : null;
  // Amounts for other rows are not shown as if they were for these, and can't be saved.
  const late = found?.of !== sent;
  const press = (form: string, more: Record<string, string>) =>
    void act(async () => {
      const said = await ask(form, more);
      onClear();
      return said;
    });
  if (found === null) {
    return (
      <aside className="gathered" aria-label="What is ticked">
        {wrong === null ? (
          <AddingUp small />
        ) : (
          <>
            <Message note={{ text: wrong, bad: true }} />
            <Button className="small" onClick={() => { setWhy(null); setAgain(again + 1); }}>
              Try again
            </Button>
          </>
        )}
        <Button className="link" busy={locked} onClick={onClear}>
          Untick all
        </Button>
      </aside>
    );
  }
  const { move, label, moves, comes_to: whole, said, acts } = found.is;
  const [field] = move.fields;
  const chosen = field ? (values[field.name] ?? "") : "";
  const wait = locked || busy || (late && wrong === null);
  return (
    <aside className={`gathered ${more ? "more" : ""}`} aria-label="What is ticked" aria-busy={late}>
      <p className="lead" aria-live="polite">
        {move.label}
      </p>
      {away > 0 && <p className="quiet">{away} of them {away === 1 ? "is" : "are"} on another page.</p>}
      {said && <p className="quiet said-short">{said}</p>}
      <Message note={wrong === null ? note : { text: wrong, bad: true }} />
      {field && (
        <List
          name={field.label}
          value={chosen}
          face={chosen || field.default}
          busy={locked || busy}
          options={choices(field.options.filter((option) => option !== field.default), field.sections)}
          onChoose={(to) => setValues({ ...values, [field.name]: to })}
        />
      )}
      {moves.length > 0 && (
        <div className="effect">
          <h3>{label}</h3>
          <dl>
            {moves.map((one) => (
              <div key={one.label}>
                <dt>{one.label}</dt>
                <dd>
                  {one.before} to <strong>{one.after}</strong>
                </dd>
              </div>
            ))}
            {whole.map((one) => (
              <div key={one.label} className="whole">
                <dt>{one.label}</dt>
                <dd>
                  {one.before === one.after ? "stays " : `${one.before} to `}
                  <strong>{one.after}</strong>
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      <Button
        className="main"
        busy={wait}
        off={wrong !== null ? "" : move.off || (field && chosen === "" ? "" : false)}
        onClick={() => press(move.form, { ...move.values, ...filled(move.fields, values) })}
      >
        {move.does}
      </Button>
      <Button className="narrow-only small" aria-expanded={more} onClick={() => setMore(!more)}>
        {more ? "Less" : "More"}
      </Button>
      <Doings acts={acts} busy={wait || wrong !== null} onPress={press} />
      <Button className="link" busy={locked || busy} onClick={onClear}>
        Untick all
      </Button>
    </aside>
  );
}
