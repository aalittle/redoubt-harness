import { useEffect, useId, useRef, useState } from "react";
import { get, post, type Block, type LastSigned, type Outcome, type Proposal } from "./api";
import { Confirm } from "./Confirm";
import { counted } from "./effects";
import type { Merges } from "./drafts";
import { asRows, groups, left, problems, readList } from "./merges";
import { Message } from "./messages";
import { Button, Field } from "./parts";
import { Heading, useAction, when } from "./shared";

type Of = Extract<Block, { type: "merging" }>;
const NOTHING: Merges = { into: new Map(), pasted: "", unread: [] };
type Asked = { proposal: Proposal; title: string; action: string; undoing: boolean };

/** Many things to put into fewer. Everything here is only a list on the page until it is checked:
 * then the server says what it would do, and the person confirms that. */
export function Merging({
  block,
  kept = NOTHING,
  owner,
  stale,
  onKeep,
  onSent,
  onAsked,
  onChanged,
}: {
  block: Of;
  kept: Merges | undefined; // what was filled in here before and not merged
  owner: boolean;
  stale: boolean; // other rows are on their way
  onKeep: (merges: Merges | undefined) => void;
  onSent: (proposal: string) => void; // it waits in To do as well
  onAsked: (key: string, proposal: string) => void;
  onChanged: () => void;
}) {
  const { into, pasted, unread } = kept;
  const keep = (changed: Partial<Merges>) => {
    const next = { ...kept, ...changed };
    onKeep(next.into.size === 0 && next.pasted === "" && next.unread.length === 0 ? undefined : next);
  };
  const [find, setFind] = useState("");
  const [asked, setAsked] = useState<Asked | null>(null);
  const [last, setLast] = useState<LastSigned | null>(null);
  const { busy, note, act } = useAction();
  const names = useId();
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!owner) return;
    // Without it there is no button to undo, and the rest works.
    void get<{ last: LastSigned | null }>(`/api/forms/${block.undo}/last`).then(
      (reply) => setLast(reply.last),
      () => setLast(null),
    );
  }, [block, owner]);

  const things = block.entries;
  const list = groups(into, things); // a name that is gone by now is not in it
  const wrong = problems(list);
  const going = list.reduce((sum, { from }) => sum + from.length, 0);
  const locked = busy || stale || asked !== null;
  const words = find.toLowerCase().split(/\s+/).filter(Boolean);
  const rows = things.filter(({ name, cells }) => {
    const text = [name, into.get(name) ?? "", ...cells].join(" ").toLowerCase();
    return words.every((word) => text.includes(word));
  });
  const money = (size: number) =>
    `${size < 0 ? "-" : ""}${block.unit}${Math.abs(size).toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  const put = (name: string, to: string) => {
    const next = new Map(into);
    if (to === "") next.delete(name);
    else next.set(name, to);
    keep({ into: next });
  };

  const propose = (form: string, values: Record<string, string>, about: Omit<Asked, "proposal">) =>
    void act(async () => {
      const { proposal: id } = await post<{ proposal: string }>(`/api/forms/${form}`, { values });
      onAsked(id, id); // from here it waits in To do as well, if the page is closed now
      if (!about.undoing) onSent(id);
      const { proposals } = await get<{ proposals: Proposal[] }>("/api/proposals");
      const proposal = proposals.find((one) => one.id === id);
      if (!proposal) throw new Error("What it would change can’t be shown. Look for it in To do.");
      setAsked({ ...about, proposal });
    });
  const decide = (action: "approve" | "reject") =>
    void act(async () => {
      if (!asked) return;
      try {
        await post<Outcome>(`/api/proposals/${asked.proposal.id}/${action}`); // a refusal throws
        if (action === "reject") {
          if (!asked.undoing) keep({}); // it is only on the page again
          return "Cancelled. Nothing was changed.";
        }
        if (asked.undoing) return "Undone. The old names are back.";
        onKeep(undefined);
        return "Merged. A backup was saved first, and you can undo this merge below.";
      } finally {
        setAsked(null);
        top.current?.focus();
        onChanged();
      }
    });

  if (!owner) return <p className="quiet">Only an owner can change these.</p>;
  const now = counted(block.things, things.length);
  return (
    <section className="merging">
      <div ref={top} tabIndex={-1} className="sheet-top">
        <Heading about="merging">{block.label}</Heading>
      </div>
      <Message note={note} />
      {last && !asked && (
        <p className="note last">
          {last.by} merged a list on {when(last.at)}.{" "}
          <Button
            className="link"
            busy={locked}
            onClick={() =>
              propose(block.undo, { change: last.id }, { title: "Undo this merge", action: "Undo it", undoing: true })
            }
          >
            Undo this merge
          </Button>
        </p>
      )}
      <details className="paste">
        <summary>Paste a list</summary>
        <Field name={`One merge on each line, such as: ${block.example}`}>
          <textarea
            rows={8}
            value={pasted}
            spellCheck={false}
            readOnly={locked}
            onChange={(event) => keep({ pasted: event.target.value })}
          />
        </Field>
        <Button
          className="small"
          busy={locked} off={pasted.trim() === "" && "Paste a list first."}
          onClick={() => {
            keep(readList(pasted, things));
          }}
        >
          Fill in the list below
        </Button>
        <p className="quiet">This takes the place of what is filled in now.</p>
        <div role="status">
          {unread.length > 0 && (
            <>
              <p className="note bad">Not all of it was used:</p>
              <ul>
                {unread.map((why, index) => (
                  <li key={index}>{why}</li>
                ))}
              </ul>
            </>
          )}
        </div>
      </details>
      <Field name="Find in this list">
        <input value={find} autoComplete="off" disabled={asked !== null} onChange={(event) => setFind(event.target.value)} />
      </Field>
      <datalist id={names}>
        {things.map(({ name }) => (
          <option key={name} value={name} />
        ))}
      </datalist>
      <div className="scroll" tabIndex={0} role="group" aria-label={block.label}>
        <table className="sheet-rows">
          <thead>
            <tr>
              <th>Name</th>
              <th>Merge into</th>
              {block.columns.map(({ label, number }) => (
                <th key={label} className={number ? "number" : undefined}>
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ name, cells, fixed }) => (
              <tr key={name} className={into.has(name) ? "on" : undefined}>
                <th scope="row">{name}</th>
                <td>
                  {fixed ? (
                    <span className="quiet">Stays</span>
                  ) : (
                    <input
                      list={names}
                      aria-label={`Merge ${name} into`}
                      placeholder="Stays"
                      maxLength={40}
                      autoComplete="off"
                      value={into.get(name) ?? ""}
                      readOnly={locked}
                      onChange={(event) => put(name, event.target.value)}
                    />
                  )}
                </td>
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
      {rows.length === 0 && <p className="quiet">Nothing in this list matches that.</p>}
      {list.length > 0 && (
        <section className="becomes">
          <h3>What this comes to</h3>
          <ul className="lines">
            {list.map(({ into: to, fresh, from, size, count, counts, turns }) => (
              <li key={to}>
                <div>
                  <strong>
                    {to}
                    {fresh && " (new)"}
                  </strong>
                  <p className="quiet">From {from.map(({ name }) => name).join(", ")}</p>
                  {turns.length > 0 && (
                    <p>
                      {counts ? block.starts : block.stops}: {turns.map(({ name }) => name).join(", ")}
                    </p>
                  )}
                </div>
                <div className="comes">
                  <strong>{counts ? money(size) : block.out}</strong>
                  <p className="quiet">
                    {counts && `${block.size}, `}
                    {counted(block.holds, count)}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
      {asked && <Confirm title={asked.title} proposal={asked.proposal} action={asked.action} busy={busy} onDecide={decide} />}
      {!asked && (
        <div className="row act">
          {wrong.map((why) => (
            <p key={why} className="note bad">
              {why}
            </p>
          ))}
          <strong aria-live="polite">
            {going === 0 ? now : `${now} now, ${left(things, list).toLocaleString("en-US")} after this`}
          </strong>
          <Button
            className="main"
            busy={locked} off={wrong.length > 0 ? "" : going === 0 && "Fill in a row first."}
            onClick={() =>
              propose(
                block.form,
                { rows: asRows(list) },
                { title: `Merge ${counted(block.things, going)}`, action: "Back up and merge", undoing: false },
              )
            }
          >
            Check this list
          </Button>
          <Button busy={locked} off={into.size === 0 && ""} onClick={() => keep({ into: new Map() })}>
            Clear
          </Button>
          <span className="quiet">Nothing is saved yet.</span>
        </div>
      )}
    </section>
  );
}
