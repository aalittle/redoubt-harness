import { useEffect, useRef, useState } from "react";
import type { Act, Block, Opens } from "./api";
import { useAsk } from "./AtOnce";
import { Mark, Message } from "./messages";
import { Button, List, picks } from "./parts";
import { Fields, filled, useAction, useMeant } from "./shared";

type Of = Extract<Block, { type: "opened" }>;
type Press = (form: string, values: Record<string, string>) => void;

/** One row of a list, with everything that can be done with it. The pack says what that is. Each
 * press saves at once, and what was saved stands at the bottom of the window with its Undo. */
export function Opened({
  block,
  owner,
  onClose,
  onGo,
}: {
  block: Of;
  owner: boolean;
  onClose: () => void;
  onGo?: (to: Opens) => void; // to another screen
}) {
  const ask = useAsk();
  const { busy, note, act } = useAction();
  const [done, setDone] = useState(0); // what was saved here. The fields then start again
  const heading = useRef<HTMLHeadingElement>(null);
  const meant = useMeant(block.row);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, []);
  const press: Press = (form, values) => {
    if (!meant()) return;
    void act(async () => {
      const said = await ask(form, values);
      setDone((many) => many + 1);
      return said;
    });
  };
  const { edit, aside } = block;
  const change = (to: string) => edit && press(edit.form, { [edit.field]: to, since: block.pick, rows: block.row });
  const suggested = aside?.pick ?? null;
  return (
    <aside className="opened-one" aria-label={block.title}>
      <Button className="link" onClick={onClose}>
        <span className="wide-only">Close</span>
        <span className="narrow-only">{block.close.label}</span>
      </Button>
      <div>
        <h3 ref={heading} tabIndex={-1}>
          {block.title}
        </h3>
        <p className="much">{block.value}</p>
        <p className="quiet">{block.detail}</p>
        {block.goes && onGo && (
          <Button className="link" onClick={() => block.goes && onGo(block.goes.to)}>
            {block.goes.label}
          </Button>
        )}
      </div>
      <Message note={note} />
      <div className="filed">
        <p className="quiet">{block.label}</p>
        <p>{aside ? <Mark name={block.now} what={aside.text} guess={aside.how === "guess"} /> : block.now}</p>
        {block.parts.length > 0 && (
          <ul className="lines">
            {block.parts.map(([name, much]) => (
              <li key={name}>
                <span>{name}</span>
                <strong>{much}</strong>
              </li>
            ))}
          </ul>
        )}
        {owner && edit && (
          <div className="row">
            {suggested !== null && (
              <Button className="main" busy={busy} onClick={() => change(suggested)}>
                Yes, {suggested}
              </Button>
            )}
            <List
              name={`${block.label} of ${block.title}`}
              value={block.pick}
              face={suggested !== null ? "Another" : block.pick === "" ? edit.blank : "Change it"}
              busy={busy}
              options={picks(edit.options)}
              onChoose={change}
            />
          </div>
        )}
      </div>
      {owner && block.acts.length > 0 && (
        <Doings key={done} acts={block.acts} busy={busy} onPress={press} />
      )}
      {block.source && (
        <div>
          <p className="quiet">{block.source[0]}</p>
          <p>{block.source[1]}</p>
        </div>
      )}
      {owner && <p className="quiet">{block.note}</p>}
    </aside>
  );
}

/** What can be done, each on a line of its own. One at a time is open. */
export function Doings({ acts, busy, onPress }: { acts: Act[]; busy: boolean; onPress: Press }) {
  const [open, setOpen] = useState<string | null>(null); // the one whose fields are in view
  return (
    <ul className="acts">
      {acts.map((one) => (
        <Doing
          key={one.label}
          act={one}
          open={open === one.label}
          busy={busy}
          onOpen={(to) => setOpen(to ? one.label : null)}
          onPress={onPress}
        />
      ))}
    </ul>
  );
}

/** One thing to do. What needs an answer, or a word before it is done, opens under it. */
function Doing({
  act,
  open,
  busy,
  onOpen,
  onPress,
}: {
  act: Act;
  open: boolean;
  busy: boolean;
  onOpen: (to: boolean) => void;
  onPress: Press;
}) {
  const [times, setTimes] = useState<Record<string, string>[]>([{}]); // what is in the fields, each time
  const opens = act.fields.length > 0 || act.note !== "";
  const send = () => {
    const more = times.map((values, at) =>
      Object.entries(filled(act.fields, values)).map(([name, value]) => [at === 0 ? name : `${name}_${at + 1}`, value]),
    );
    onPress(act.form, { ...act.values, ...Object.fromEntries(more.flat()) });
  };
  return (
    <li>
      <Button
        className="link"
        aria-expanded={opens && !act.off ? open : undefined}
        busy={busy}
        off={act.off || false}
        onClick={() => (opens ? onOpen(!open) : onPress(act.form, act.values))}
      >
        {act.label}
      </Button>
      {open && !act.off && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            send();
          }}
        >
          {act.note && <p className="quiet">{act.note}</p>}
          {times.map((values, at) => (
            <Fields
              key={at}
              fields={act.fields}
              values={values}
              onChange={(next) => setTimes(times.map((old, index) => (index === at ? next : old)))}
            />
          ))}
          <div className="row">
            <Button busy={busy}>{act.does}</Button>
            {times.length < act.most && (
              <Button type="button" className="small" busy={busy} onClick={() => setTimes([...times, {}])}>
                Add another part
              </Button>
            )}
            {times.length > 1 && (
              <Button type="button" className="small" busy={busy} onClick={() => setTimes(times.slice(0, -1))}>
                Take the last one away
              </Button>
            )}
          </div>
        </form>
      )}
    </li>
  );
}
