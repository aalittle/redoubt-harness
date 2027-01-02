import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { get, post, type Outcome } from "./api";
import { dayOf } from "./dates";
import { Empty, Question } from "./messages";
import { Button, Field, List, Tick } from "./parts";
import { useAction } from "./shared";

export type Note = {
  id: string;
  type: string;
  text: string;
  agent: string | null;
  status: string;
  created_at: string;
  expires_at: string | null;
};
export type NoteType = { name: string; shareable: boolean; retention_days: number | null; label: string };
type Kept = ReturnType<typeof useNotes>;

/** What this member's agents may remember. Only this member ever sees it. */
export function useNotes(onChanged: () => void) {
  const [notes, setNotes] = useState<Note[] | null>(null);
  const [types, setTypes] = useState<NoteType[]>([]);
  const { busy, note, act } = useAction();
  const load = useCallback(async () => {
    const now = await get<{ entries: Note[]; types: NoteType[] }>("/api/memory");
    setNotes(now.entries);
    setTypes(now.types);
  }, []);
  useEffect(() => {
    void act(load);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);
  const change = (work: () => Promise<string>) =>
    act(async () => {
      try {
        return await work();
      } finally {
        await load();
        onChanged();
      }
    });
  return { notes, types, busy, note, change };
}

/** What a kind of note is called. */
const kindOf = (types: NoteType[], name: string) => {
  const label = types.find((one) => one.name === name)?.label || name;
  return label.charAt(0).toUpperCase() + label.slice(1);
};

export function AddNote({ kept }: { kept: Kept }) {
  const { types, busy, change } = kept;
  const [type, setType] = useState("");
  const [text, setText] = useState("");
  const [everyAgent, setEveryAgent] = useState(true);
  const chosen = types.find((t) => t.name === type) ?? types[0];
  return (
    <section className="adds">
      <h3>Add a note</h3>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void change(async () => {
            await post<Outcome>("/api/memory", {
              type: chosen?.name ?? "",
              text,
              private: !(chosen?.shareable && everyAgent),
            });
            setText("");
            return "Saved.";
          });
        }}
      >
        <Field name="Note">
          <input value={text} required maxLength={300} autoComplete="off" onChange={(e) => setText(e.target.value)} />
        </Field>
        <Field
          name="Kind of note"
          help={chosen?.retention_days ? `Erased after ${chosen.retention_days} days.` : "Kept until you erase it."}
        >
          <List
            name="Kind of note"
            value={chosen?.name ?? ""}
            options={types.map(({ name }) => ({ value: name, label: kindOf(types, name) }))}
            onChoose={setType}
          />
        </Field>
        {chosen?.shareable && <Tick label="All my agents may use it" on={everyAgent} onTick={setEveryAgent} />}
        <Button busy={busy} off={text.trim() === "" && "Type a note first."}>
          Remember this
        </Button>
      </form>
      <p className="quiet">The usual answers come from fixed rules, which don’t read notes.</p>
    </section>
  );
}

/** Each note, with a way to erase it. */
export function Notes({ kept }: { kept: Kept }) {
  const { notes, types, busy, change } = kept;
  const list = useRef<HTMLDivElement>(null);
  const canShare = (name: string) => types.some((t) => t.name === name && t.shareable);
  return (
    // The note that had the keyboard is gone once it is erased.
    <div ref={list} tabIndex={-1} className="kept" role="group" aria-label="Your notes">
      {notes?.length === 0 && <Empty title="No notes yet.">What you ask to be remembered is listed here.</Empty>}
      <ul className="lines">
        {notes?.map((n) => (
          <li key={n.id}>
            <div>
              <p className="label">{n.text}</p>
              <p className="quiet">
                {kindOf(types, n.type)}. Kept until {n.expires_at === null ? "you erase it" : dayOf(n.expires_at)}.
                {n.agent !== null && ` Only ${n.agent} may use it.`}
                {n.status === "pending" && " An agent suggested this. Approve or reject it in Review."}
              </p>
            </div>
            <Erase
              text={n.text}
              busy={busy}
              onErase={() =>
                void change(async () => {
                  await post(`/api/memory/${n.id}/delete`);
                  list.current?.focus();
                  return "Erased.";
                })
              }
            >
              {n.status === "live" && canShare(n.type) && (
                <Button
                  className="link"
                  busy={busy}
                  onClick={() =>
                    void change(async () => {
                      await post(`/api/memory/${n.id}/${n.agent === null ? "unshare" : "share"}`);
                      return n.agent === null ? "One agent may use it now." : "All your agents may use it now.";
                    })
                  }
                >
                  {n.agent === null ? "Keep it for one agent" : "Let all my agents use it"}
                </Button>
              )}
            </Erase>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Erasing can't be taken back, so it asks first. `children` are the note's other buttons. */
function Erase({ text, busy, onErase, children }: { text: string; busy: boolean; onErase: () => void; children: ReactNode }) {
  const [asking, setAsking] = useState(false);
  const start = useRef<HTMLButtonElement>(null);
  const asked = useRef(false);
  useEffect(() => {
    if (!asking && asked.current) start.current?.focus(); // the button that was pressed is gone
    asked.current = asking;
  }, [asking]);
  if (!asking) {
    return (
      <div className="both">
        {children}
        <Button ref={start} aria-label={`Erase: ${text}`} onClick={() => setAsking(true)}>
          Erase
        </Button>
      </div>
    );
  }
  return (
    <Question
      title="Erase this note for good?"
      act="Erase this note"
      keep="Keep it"
      busy={busy}
      onAct={onErase}
      onKeep={() => setAsking(false)}
    >
      Its text can’t be brought back.
    </Question>
  );
}
