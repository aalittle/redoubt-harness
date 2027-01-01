import { useCallback, useEffect, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { get, post, setToken, type Session } from "./api";
import type { App } from "./Apps";
import type { Draft } from "./app/page";
import { useTell, type Bar } from "./bar";
import { Banner, useTrouble } from "./Banner";
import { Chat } from "./Chat";
import { Loading, Message } from "./messages";
import { Button, List } from "./parts";
import { address, belongs, CHAT, LETTER } from "./places";
import { useAction } from "./shared";

/** The address names a chat of the last member. */
const nameNoChat = () => History.prototype.replaceState.call(window.history, null, "", CHAT);

/** The chat on a page of its own, at the full width, with the member's chats at the side. No app is
 * open there. It is the same conversation as the one beside the pages of each app. */
export function Alone({
  apps,
  from,
  draft,
  onDraft,
  onBar,
  onApp,
}: {
  apps: App[];
  from: string;
  draft: Draft;
  onDraft: Dispatch<SetStateAction<Draft>>;
  onBar: (bar: Bar) => void;
  onApp: (name: string, place: string) => void;
}) {
  const [session, setSession] = useState<Session | null>(null);
  const [switches, setSwitches] = useState(0);
  const [looks, setLooks] = useState(0); // times something elsewhere may have changed
  const [changes, setChanges] = useState(0); // times something here may have
  const { busy, note, act } = useAction();
  const trouble = useTrouble();
  const before = useRef<string | null>(null); // who was here when this page last looked
  const load = useCallback(async () => {
    const now = await get<Session>("/api/session");
    setToken(now.csrf);
    const id = now.member?.id ?? null;
    belongs(id);
    if (before.current && before.current !== id) nameNoChat();
    before.current = id;
    setSession(now);
  }, []);
  useEffect(() => {
    document.title = "Chat · Redoubt";
    void act(load);
    const back = () => {
      setLooks((n) => n + 1);
      void load().catch(() => undefined); // the next thing they do will say what is wrong
    };
    window.addEventListener("focus", back);
    return () => window.removeEventListener("focus", back);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);
  const become = (id: string) =>
    act(async () => {
      try {
        setToken((await post<{ csrf: string }>("/api/session", { member: id }, false)).csrf);
        // Before the chat of the next member begins, or it would ask for that one. With nobody here
        // yet, the address is where this person wants to be.
        if (before.current && before.current !== id) nameNoChat();
      } finally {
        // As in an app's page: it may have happened and only the reply been lost.
        setSwitches((n) => n + 1);
        await load().catch((error: unknown) => {
          setSession(null);
          throw error;
        });
      }
    });
  const lookAgain = async () => {
    await load();
    setLooks((n) => n + 1);
    document.getElementById("main")?.focus(); // the button that was pressed goes away
  };
  const member = session?.member ?? null;
  useTell({ of: CHAT, session, busy, become: (id) => void become(id), chat: null, waits: null, again: `${looks} ${changes}` }, session !== null, onBar);
  const banner = (
    <>
      <Banner trouble={trouble} onLook={lookAgain} />
      <Message note={trouble === null ? note : null} />
    </>
  );
  const [first] = apps;
  const can = apps.filter(({ chat }) => chat);
  if (!session || !member || can.length === 0) {
    return (
      <div className="desk alone">
        <header className="side chats">
          <h1 className="heard">Chat</h1>
        </header>
        <div className="page whole">
          {banner}
          <main id="main" className="plain" tabIndex={-1}>
            {!session ? (
              busy && <Loading what="Opening the chat." />
            ) : session.members.length > 0 && can.length > 0 ? (
              <>
                <h2>Who is using Redoubt?</h2>
                <p>This is not a login. It decides what you can do, and whose chats you see.</p>
                <div className="row">
                  {session.members.map((one) => (
                    <Button key={one.id} busy={busy} onClick={() => void become(one.id)}>
                      {one.name}, {one.role}
                    </Button>
                  ))}
                </div>
              </>
            ) : (
              <>
                <h2>There is nothing to chat about yet.</h2>
                <p>{can.length > 0 ? "An app needs its first records, and then the chat can look things up in them." : "No app here can be asked about in a chat."}</p>
                {first && <Button onClick={() => onApp(first.name, "")}>Open {first.called}</Button>}
              </>
            )}
          </main>
        </div>
      </div>
    );
  }
  return (
    <div className="desk alone">
      <a
        className="skip"
        href="#main"
        onClick={(event) => {
          event.preventDefault(); // or the address would no longer say which chat this is
          document.getElementById("main")?.focus();
        }}
      >
        Skip to the chat
      </a>
      <Chat
        key={`${switches} ${member.id} ${member.role}`}
        text={draft.of === member.id ? draft.text : ""}
        onText={(to) => onDraft((was) => ({ of: member.id, text: typeof to === "string" ? to : to(was.of === member.id ? was.text : "") }))}
        page={null}
        about={null}
        onAbout={() => undefined}
        onAsked={() => undefined}
        open
        over={false}
        owner={member.role === "owner"}
        fresh={`${looks}`}
        onHide={() => undefined}
        onPlace={(app, screen, pick) => onApp(app ?? from, address({ screen: LETTER, part: screen, pick }))}
        onChanged={() => setChanges((n) => n + 1)}
        onWaiting={() => setChanges((n) => n + 1)}
        alone={{
          apps: can,
          from: can.some(({ name }) => name === from) ? from : (can[0] as App).name,
          banner,
          who: (
            <List
              name="Who uses this page. It is not a login"
              value={member.id}
              busy={busy}
              options={session.members.map((one) => ({ value: one.id, label: `${one.name}, ${one.role}` }))}
              onChoose={(to) => void become(to)}
            />
          ),
        }}
      />
    </div>
  );
}
