import { useCallback, useEffect, useRef, useState } from "react";
import { get, post } from "./api";
import { Empty, Loading, Question } from "./messages";
import { Button } from "./parts";
import { when } from "./shared";

type Kept = { id: string; asked: string; at: string };

/** The chats that this member had, the latest first. Each stays until they delete it. */
export function Earlier({
  open,
  busy,
  act,
  onOpen,
  onGone,
}: {
  open: string | null; // the one that is open now
  busy: boolean;
  act: (work: () => Promise<string | void>) => Promise<void>;
  onOpen: (id: string) => void;
  onGone: () => Promise<void>; // the open one can be among them
}) {
  const [chats, setChats] = useState<Kept[] | null>(null);
  const [asked, setAsked] = useState<Kept | "all" | null>(null); // which one to delete, once they say so
  const heading = useRef<HTMLHeadingElement>(null);
  const load = useCallback(async () => setChats((await get<{ chats: Kept[] }>("/api/chats")).chats), []);
  useEffect(() => {
    void act(load);
    heading.current?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);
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
      title={asked === "all" ? "Delete every chat here?" : "Delete this chat?"}
      act={asked === "all" ? "Delete them all" : "Delete it"}
      keep={asked === "all" ? "Keep them" : "Keep it"}
      busy={busy}
      onAct={() => void remove(asked === "all" ? null : asked.id)}
      onKeep={() => {
        setAsked(null);
        heading.current?.focus();
      }}
    >
      It can’t be brought back. What was saved from it stays saved.
    </Question>
  );
  return (
    <section className="earlier">
      <h3 ref={heading} tabIndex={-1}>
        Earlier chats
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
