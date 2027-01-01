import { useCallback, useEffect, useRef, useState } from "react";
import { get, getQuietly, post } from "./api";
import { Empty, Loading, Question } from "./messages";
import { Button } from "./parts";
import { when } from "./shared";

type Kept = { id: string; asked: string; at: string; apps: string[] };
const AT_ONCE = 200; // LISTED in chats.py

const FEW = 30; // at the side

/** The latest chats, at the side of the page that has the chat alone. Deleting is in the whole list. */
export function Latest({
  open,
  fresh,
  busy,
  onOpen,
}: {
  open: string | null;
  fresh: string; // changes when there can be another one, or one less
  busy: boolean;
  onOpen: (id: string) => void;
}) {
  const [chats, setChats] = useState<Kept[]>([]);
  useEffect(() => {
    const gone = new AbortController();
    getQuietly(`/api/chats?most=${FEW}`, gone.signal)
      .then((reply) => setChats((reply as { chats: Kept[] }).chats))
      .catch(() => undefined); // the page says what is wrong with the server
    return () => gone.abort();
  }, [fresh]);
  if (chats.length === 0) return null;
  return (
    <nav className="chats-latest" aria-labelledby="chats-latest">
      <h2 id="chats-latest">Latest chats</h2>
      <ul>
        {chats.map((one) => (
          <li key={one.id}>
            <Button aria-current={one.id === open ? "true" : undefined} busy={busy} onClick={() => one.id !== open && onOpen(one.id)}>
              <span>{one.asked}</span>
            </Button>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** The chats that this member had, the latest first. Each stays until they delete it. */
export function Earlier({
  open,
  several,
  busy,
  act,
  onOpen,
  onGone,
}: {
  open: string | null; // the one that is open now
  several: boolean; // apps, so each chat says which ones it is about
  busy: boolean;
  act: (work: () => Promise<string | void>) => Promise<void>;
  onOpen: (id: string) => void;
  onGone: () => Promise<void>; // the open one can be among them
}) {
  const [chats, setChats] = useState<Kept[] | null>(null);
  const [total, setTotal] = useState(0); // with those that are not in the list yet
  const [most, setMost] = useState(AT_ONCE);
  const [asked, setAsked] = useState<Kept | "all" | null>(null); // which one to delete, once they say so
  const heading = useRef<HTMLHeadingElement>(null);
  const load = useCallback(async () => {
    const found = await get<{ chats: Kept[]; total: number }>(`/api/chats?most=${most}`);
    setChats(found.chats);
    setTotal(found.total);
  }, [most]);
  useEffect(() => {
    void act(load);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  const remove = (id: string | null) =>
    act(async () => {
      try {
        await post("/api/chat/delete", { id });
      } finally {
        await Promise.all([load(), onGone()]);
        setAsked(null);
        heading.current?.focus();
      }
      return id === null ? "All chats are deleted." : "The chat is deleted.";
    });
  const question = asked && (
    <Question
      title={asked === "all" ? (total === 1 ? "Delete your one chat?" : `Delete all ${total} chats?`) : "Delete this chat?"}
      act={asked === "all" ? "Delete them all" : "Delete it"}
      keep={asked === "all" ? "Keep them" : "Keep it"}
      busy={busy}
      onAct={() => void remove(asked === "all" ? null : asked.id)}
      onKeep={() => {
        setAsked(null);
        heading.current?.focus();
      }}
    >
      {asked !== "all" && <strong>{asked.asked}</strong>}
      {asked !== "all" && <br />}
      It can’t be brought back. What was saved from it stays saved.
    </Question>
  );
  return (
    <section className="earlier">
      <h3 ref={heading} tabIndex={-1}>
        All chats
      </h3>
      {chats === null ? (
        busy && <Loading what="Looking for your chats." />
      ) : chats.length === 0 ? (
        <Empty title="There are none yet.">A chat is kept here until you delete it. Nobody else in the household can see it.</Empty>
      ) : (
        <>
          <p className="quiet">Only you can see them. Each is kept on this computer until you delete it.</p>
          <ul>
            {chats.map((one) => (
              <li key={one.id}>
                {asked !== "all" && asked?.id === one.id ? (
                  question
                ) : (
                  <>
                    <div>
                      <Button className="link" busy={busy} onClick={() => onOpen(one.id)}>
                        {one.asked}
                      </Button>
                      <p className="quiet">
                        {several && `${one.apps.join(", ")}. `}
                        {when(one.at)}
                        {one.id === open && ". Open now"}
                      </p>
                    </div>
                    <Button className="small" busy={busy} onClick={() => setAsked(one)}>
                      Delete<span className="heard">: {one.asked}</span>
                    </Button>
                  </>
                )}
              </li>
            ))}
          </ul>
          {chats.length < total && (
            <p>
              These are the latest {chats.length} of {total}.{" "}
              <Button className="link" busy={busy} onClick={() => setMost(most + AT_ONCE)}>
                Show older ones
              </Button>
            </p>
          )}
          {asked === "all" ? (
            question
          ) : (
            <Button busy={busy} onClick={() => setAsked("all")}>
              Delete all chats
            </Button>
          )}
        </>
      )}
    </section>
  );
}
