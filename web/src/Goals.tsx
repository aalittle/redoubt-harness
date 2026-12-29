import { useEffect, useRef } from "react";
import { Button, Field, List } from "./parts";
import {
  amountOf,
  digits,
  goalSize,
  inside,
  money,
  often,
  read,
  under,
  type Goal,
  type Planning,
  type Shared,
} from "./plan";

/** One of the rows, under their headings. */
export function Which({ block, value, busy, name, onChoose }: {
  block: Planning;
  value: string;
  busy: boolean;
  name: string;
  onChoose: (name: string) => void;
}) {
  return (
    <List
      name={name}
      value={value}
      busy={busy}
      options={under(block.rows).flatMap(([heading, rows]) =>
        rows.map((row) => ({ value: row.name, label: row.name, under: heading })),
      )}
      onChoose={onChoose}
    />
  );
}

/** One amount at a time, for a person who has a few in mind. */
export function Single({ block, draft, locked, onPut }: Shared) {
  const [, now, next] = block.periods;
  const per = often(block);
  const field = useRef<HTMLInputElement>(null);
  const asked = draft.row ?? { name: block.rows[0]?.name ?? "", size: "" };
  const row = block.rows.find(({ name }) => name === asked.name) ?? block.rows[0];
  const size = read(asked.size);
  const mine = block.rows.filter(({ name }) => name in draft.amounts);
  const drop = (name: string) => {
    const { [name]: _, ...amounts } = draft.amounts;
    onPut({ amounts });
  };
  if (!row) return null;
  return (
    <section>
      <h2>An amount for a {block.thing}</h2>
      <form
        className="fields"
        onSubmit={(event) => {
          event.preventDefault();
          if (size === null) return field.current?.focus();
          onPut({ begun: true, amounts: { ...draft.amounts, [row.name]: size * per }, row: { name: row.name, size: "" } });
        }}
      >
        <Field name={`Which ${block.thing}`}>
          <Which
            block={block}
            name={`Which ${block.thing}`}
            value={row.name}
            busy={locked}
            onChoose={(name) => onPut({ row: { ...asked, name } })}
          />
        </Field>
        <Field name={`${next}, a ${block.each}, in ${block.unit}`}>
          <input
            ref={field}
            className="amount"
            inputMode="decimal"
            autoComplete="off"
            value={asked.size}
            readOnly={locked}
            onFocus={(event) => event.target.select()}
            onChange={(event) => onPut({ row: { name: row.name, size: digits(event.target.value) } })}
          />
        </Field>
        <Button className="main" busy={locked}>
          Set it
        </Button>
      </form>
      <p className="quiet">
        {row.name} was {money(block.unit, row.now)} in {inside(now)}, or {money(block.unit, row.now / 12)} a month.
      </p>
      {mine.length === 0 ? (
        <p className="nothing">No amounts are set for {next} yet.</p>
      ) : (
        <ul className="lines">
          {mine.map((one) => {
            const amount = amountOf(draft, one);
            const gap = Math.round((amount - one.now) / per);
            return (
              <li key={one.name}>
                <div>
                  <strong>{one.name}</strong>
                  <p className="quiet">
                    {money(block.unit, amount / per)} a {block.each}, {gap === 0 ? "the same as" : `${money(block.unit, Math.abs(gap))} ${gap > 0 ? "more" : "less"} than`}{" "}
                    {inside(now)}
                  </p>
                </div>
                <div className="both">
                  <Button
                    className="link"
                    busy={locked}
                    onClick={() => {
                      onPut({ row: { name: one.name, size: String(Math.round(amount / per)) } });
                      field.current?.focus();
                    }}
                  >
                    Change<span className="heard"> the amount for {one.name}</span>
                  </Button>
                  <Button className="link" busy={locked} onClick={() => drop(one.name)}>
                    Remove<span className="heard"> the amount for {one.name}</span>
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

const NOTHING: Goal = { name: "", size: "", by: 12 };

/** One thing to save for, by the end of a month. */
export function Saving({ block, draft, locked, onPut }: Shared) {
  const { goal } = draft;
  const size = goalSize(draft);
  const has = size > 0;
  const form = useRef<HTMLFormElement>(null);
  const place = useRef<HTMLElement>(null); // gets the keyboard when what was pressed goes
  const typed = draft.next ?? NOTHING;
  const type = (changed: Partial<Goal>) => onPut({ next: { ...typed, ...changed } });
  const wants = read(typed.size) ?? 0;
  const opened = useRef(false); // by Change, so the keyboard goes there
  useEffect(() => {
    if (!opened.current) return;
    opened.current = false;
    form.current?.querySelector("input")?.focus();
  }, [draft.next]);
  return (
    <section ref={place} tabIndex={-1}>
      <h2>Something to save for</h2>
      {has && !draft.next && (
        <ul className="lines">
          <li>
            <div>
              <strong>{goal.name}</strong>
              <p className="quiet">
                {money(block.unit, size)} by the end of {block.months[goal.by - 1]}. That is{" "}
                {money(block.unit, size / goal.by)} a month from {block.months[0]}.
              </p>
            </div>
            <div className="both">
              <Button
                className="link"
                busy={locked}
                onClick={() => {
                  opened.current = true;
                  onPut({ next: goal });
                }}
              >
                Change<span className="heard"> what to save for {goal.name}</span>
              </Button>
              <Button className="link" busy={locked} onClick={() => {
                  onPut({ goal: NOTHING });
                  place.current?.focus();
                }}>
                Remove<span className="heard"> {goal.name}</span>
              </Button>
            </div>
          </li>
        </ul>
      )}
      {(!has || draft.next) && (
        <form
          ref={form}
          className="fields"
          onSubmit={(event) => {
            event.preventDefault();
            const missing = typed.name.trim() === "" ? 0 : wants === 0 ? 1 : null;
            if (missing !== null) return form.current?.querySelectorAll("input")[missing]?.focus();
            onPut({ begun: true, goal: { ...typed, name: typed.name.trim() }, next: undefined });
            place.current?.focus();
          }}
        >
          <Field name="What is it?">
            <input
              value={typed.name}
              maxLength={40}
              autoComplete="off"
              readOnly={locked}
              onChange={(event) => type({ name: event.target.value })}
            />
          </Field>
          <Field name={`How much, in ${block.unit}`}>
            <input
              className="amount"
              inputMode="decimal"
              autoComplete="off"
              value={typed.size}
              readOnly={locked}
              onFocus={(event) => event.target.select()}
              onChange={(event) => type({ size: digits(event.target.value) })}
            />
          </Field>
          <Field name="By the end of">
            <List
              name="By the end of"
              value={String(typed.by)}
              busy={locked}
              options={block.months.map((name, at) => ({ value: String(at + 1), label: name }))}
              onChoose={(by) => type({ by: Number(by) })}
            />
          </Field>
          <Button busy={locked}>{has ? "Change it" : "Add it"}</Button>
          {has && (
            <Button type="button" className="link" busy={locked} onClick={() => onPut({ next: undefined })}>
              Leave it as it is
            </Button>
          )}
        </form>
      )}
    </section>
  );
}
