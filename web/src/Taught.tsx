import { useCallback, useEffect, useRef, useState } from "react";
import { get, type AgentShown, type Field as Asked, type Pack } from "./api";
import { pressed, useAsk } from "./AtOnce";
import { AddNote, Notes, useNotes } from "./Memory";
import { Empty, Loading, Message } from "./messages";
import { Button, Field } from "./parts";
import { Ending, Fields, filled, Heading, plural, useAction } from "./shared";

type One = AgentShown["taught"][number];

const FEW = 12; // with more rules than this, one field finds them, and the rest wait behind a button

/** The rules that everyone here goes by, and the notes that only this member sees. */
export function Taught({
  pack,
  owner,
  changes,
  asked,
  onChanged,
  onReview,
}: {
  pack: Pack;
  owner: boolean;
  changes: number; // made anywhere on the page
  asked: ReadonlySet<string>; // what a change now waits for
  onChanged: () => void;
  onReview: () => void;
}) {
  const app = pack.no_app === null; // without one there is nothing to have rules about
  const [taught, setTaught] = useState<One[] | null>(null);
  const { busy, note, act } = useAction();
  const reading = useAction(); // so that reading them again doesn't take away what was said
  const kept = useNotes(onChanged);
  const load = useCallback(async () => {
    if (app) setTaught((await get<AgentShown>("/api/agent")).taught);
  }, [app]);
  useEffect(() => {
    void reading.act(load);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, changes]);
  const ask = useAsk();
  const change = (form: string, values: Record<string, string>, after?: () => void) =>
    void act(async () => {
      const said = await ask(form, values);
      after?.();
      return said;
    });
  const many = kept.notes === null || (app && taught === null) ? null : [plural(taught?.length ?? 0, "rule"), plural(kept.notes.length, "note")];
  const forms = owner ? pack.forms.filter((form) => pack.teaches.includes(form.name) && form.fields.length > 0) : [];
  return (
    <div className="setting">
      <Heading>{many === null ? "Rules and notes" : `${(app ? many : many.slice(1)).join(" and ")}.`}</Heading>
      <p className="lead">
        {app && `${pack.wording.taught} `}A note is something the model should know when it answers you.
      </p>
      <Message note={note ?? reading.note ?? kept.note} />
      <div className="beside-adding">
        <div className="column">
          {app && taught === null && reading.busy && <Loading what="Getting the rules." />}
          {taught && <Rules taught={taught} owner={owner} busy={busy} asked={asked} change={change} onReview={onReview} />}
          <section>
            <Heading>Notes, which only you can see</Heading>
            <Notes kept={kept} />
          </section>
        </div>
        <div className="column">
          {forms.map((form, at) => (
            <Add
              key={form.name}
              label={form.title}
              fields={form.fields}
              busy={busy}
              main={at === 0}
              onAdd={(values, after) => change(form.name, values, after)}
            />
          ))}
          <AddNote kept={kept} />
        </div>
      </div>
      <Ending about={["taught", "memory"]} />
    </div>
  );
}

/** What a person approved to go by, each with the way to take it back. */
function Rules({
  taught,
  owner,
  busy,
  asked,
  change,
  onReview,
}: {
  taught: One[];
  owner: boolean;
  busy: boolean;
  asked: ReadonlySet<string>;
  change: (form: string, values: Record<string, string>) => void;
  onReview: () => void;
}) {
  const [find, setFind] = useState("");
  const [all, setAll] = useState(false);
  const long = taught.length > FEW;
  const words = find.toLowerCase().split(/\s+/).filter(Boolean);
  const found = taught.filter(({ label, under }) => words.every((word) => `${label} ${under}`.toLowerCase().includes(word)));
  const shown = all || words.length > 0 ? found : found.slice(0, FEW);
  const groups: { under: string; items: One[] }[] = [];
  for (const one of shown) {
    const last = groups[groups.length - 1];
    if (last && last.under === one.under) last.items.push(one);
    else groups.push({ under: one.under, items: [one] });
  }
  return (
    <>
      {taught.length === 0 && (
        <Empty title="No rules yet.">When you make a choice in Review, you can keep it as a rule right there.</Empty>
      )}
      {long && (
        <Field name="Find a rule">
          <input value={find} autoComplete="off" onChange={(event) => setFind(event.target.value)} />
        </Field>
      )}
      {long && found.length === 0 && <Empty title="No rule has that in it." />}
      {groups.map(({ under, items }) => (
        <section key={under}>
          <h3>{under || "Rules"}</h3>
          <ul className="lines">
            {items.map((one) => {
              const key = pressed(one.form, one.values);
              return (
                <li key={key}>
                  <div>
                    <p className="label">{one.label}</p>
                    <p className="quiet">{one.detail}</p>
                  </div>
                  {asked.has(key) ? (
                    <Button onClick={onReview}>Waiting in Review</Button>
                  ) : (
                    owner && (
                      <Button aria-label={`Remove: ${one.label}`} busy={busy} onClick={() => change(one.form, one.values)}>
                        Remove
                      </Button>
                    )
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      ))}
      {shown.length < found.length && (
        <Button className="link" onClick={() => setAll(true)}>
          Show the other {found.length - shown.length}
        </Button>
      )}
      {!owner && taught.length > 0 && <p className="quiet">Only an owner can remove one.</p>}
    </>
  );
}

/** Adds one more to what a page lists. The fields start again once it is saved. */
export function Add({
  label,
  fields,
  does = "Add it",
  note = "",
  busy,
  main = true,
  onAdd,
}: {
  label: string;
  fields: Asked[];
  does?: string;
  note?: string;
  busy: boolean;
  main?: boolean; // one button on a page is
  onAdd: (values: Record<string, string>, after: () => void) => void;
}) {
  const [values, setValues] = useState<Record<string, string>>({});
  const form = useRef<HTMLFormElement>(null);
  const start = () => {
    setValues({});
    form.current?.querySelector("input")?.focus(); // for the next one
  };
  return (
    <section className="adds">
      <h3>{label}</h3>
      <form
        ref={form}
        onSubmit={(event) => {
          event.preventDefault();
          onAdd(filled(fields, values), start);
        }}
      >
        <Fields fields={fields} values={values} onChange={setValues} />
        <Button className={main ? "main" : ""} busy={busy}>
          {does}
        </Button>
      </form>
      {note && <p className="quiet">{note}</p>}
    </section>
  );
}
