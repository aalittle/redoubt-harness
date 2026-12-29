import { useEffect, useRef, useState } from "react";
import type { Act, Block } from "./api";
import { useAsk } from "./AtOnce";
import { share } from "./Figures";
import { Message } from "./messages";
import { Button } from "./parts";
import { useUnfold } from "./SeeRows";
import { Fields, filled, useAction } from "./shared";

type Of = Extract<Block, { type: "named_things" }>;
type Item = Of["items"][number];

/** The fields of one act, with its button. What it saves has an Undo at the bottom of the window. */
function useForm(act: Act, onSaved?: () => void) {
  const ask = useAsk();
  const [values, setValues] = useState<Record<string, string>>({});
  const { busy, note, act: run } = useAction();
  const send = (one: Act) =>
    void run(async () => {
      const said = await ask(one.form, { ...one.values, ...filled(one.fields, one === act ? values : {}) });
      setValues({});
      onSaved?.();
      return said;
    });
  return { busy, note, send, fields: <Fields fields={act.fields} values={values} onChange={setValues} /> };
}

/** Another name for one, under it, or no name any more. */
function Renaming({ item, onSaved, onClose }: { item: Item; onSaved: () => void; onClose: () => void }) {
  const { rename, remove } = item;
  const { busy, note, send, fields } = useForm(rename, onSaved);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    form.current?.querySelector("input")?.focus();
  }, []);
  return (
    <form
      ref={form}
      className="renaming"
      onSubmit={(event) => {
        event.preventDefault();
        send(rename);
      }}
      onKeyDown={(event) => event.key === "Escape" && onClose()}
    >
      {fields}
      <Message note={note} />
      <div className="row">
        <Button busy={busy}>{rename.does}</Button>
        <Button type="button" className="link" busy={busy} onClick={onClose}>
          Leave it as it is
        </Button>
      </div>
      <p className="quiet">
        <Button type="button" className="link" busy={busy} onClick={() => send(remove)}>
          {remove.label}
        </Button>{" "}
        {remove.note}
      </p>
    </form>
  );
}

function One({ item, most, owner }: { item: Item; most: number; owner: boolean }) {
  const { open, button, toggle, rows } = useUnfold(item.question ?? "");
  const [renaming, setRenaming] = useState(false);
  const way = useRef<HTMLButtonElement>(null);
  const close = () => {
    setRenaming(false);
    way.current?.focus();
  };
  return (
    <li>
      <div className="line-head">
        <h3>{item.label}</h3>
        {item.question === null ? (
          <span className="much">{item.value}</span>
        ) : (
          <Button
            ref={button}
            className="link much"
            data-question={item.question}
            aria-label={`${item.value}, ${item.label}`}
            aria-expanded={open}
            onClick={toggle}
          >
            {item.value}
          </Button>
        )}
      </div>
      <span className="bar" aria-hidden="true">
        <span style={{ width: `${share(item.size, most)}%` }} />
      </span>
      <div className="line-head">
        <p className="quiet">{item.detail}</p>
        {owner && (
          <Button
            ref={way}
            className="link"
            aria-label={`${item.rename.label} ${item.label}`}
            aria-expanded={renaming}
            onClick={() => (renaming ? close() : setRenaming(true))}
          >
            {item.rename.label}
          </Button>
        )}
      </div>
      {renaming && <Renaming item={item} onSaved={() => setRenaming(false)} onClose={close} />}
      {rows}
    </li>
  );
}

function Adding({ act }: { act: Act }) {
  const { busy, note, send, fields } = useForm(act);
  return (
    <form
      className="naming"
      onSubmit={(event) => {
        event.preventDefault();
        send(act);
      }}
    >
      <h3>{act.label}</h3>
      {fields}
      <Message note={note} />
      <Button className="main" busy={busy}>
        {act.does}
      </Button>
      <p className="quiet">{act.note}</p>
    </form>
  );
}

/** What a person gave a name to, each with what it comes to. Each is renamed where it stands, and a
 * new one is named beside them. */
export function NamedThings({ block, owner }: { block: Of; owner: boolean }) {
  const most = Math.max(0, ...block.items.map(({ size }) => size));
  return (
    <section className="named-things">
      {block.items.length > 0 && (
        <ul aria-label={block.label}>
          {block.items.map((item) => (
            <One key={item.label} item={item} most={most} owner={owner} />
          ))}
        </ul>
      )}
      {owner && <Adding act={block.add} />}
    </section>
  );
}
