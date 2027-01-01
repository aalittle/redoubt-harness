import { useEffect, useRef, useState, type KeyboardEvent as Press, type MouseEvent, type RefObject } from "react";
import { createPortal } from "react-dom";
import { getQuietly, type Pack } from "./api";
import type { App } from "./Apps";
import type { Bar } from "./bar";
import { short } from "./brand";
import { counted, find, opens, type Hit } from "./lookup";
import { Button } from "./parts";
import { address, CHAT, LETTER } from "./places";
import { spots } from "./views";

const GIVE_UP = 15_000; // ms
const NAME = "Search, or go to a page";

/** Every page in the menus of one app, as that app's own menu has them. */
const pagesOf = ({ name, called }: App, pack: Pack, owner: boolean): Hit[] =>
  spots(pack, owner).flatMap(({ title, views }) =>
    views.map((view) => ({
      name: view.title,
      where: title === view.title ? short(called) : `${short(called)}, ${title}`,
      kind: "page" as const,
      app: name,
      to: address({ screen: LETTER, part: view.name, pick: view.parts[0] ?? null }),
      id: `${name} ${view.name} ${view.parts.join()}`,
    })),
  );

/** The way to any page of any app by its name, and to what the bar can do. What is typed stays in the
 * browser: the pages are read when it opens, and nothing is asked while typing. */
export function Search({
  apps,
  here,
  between,
  bar,
  changing,
  way,
  onOpen,
}: {
  apps: App[];
  here: string;
  between: boolean; // no app is open, and an answer that comes now is dropped
  bar: Bar;
  changing: boolean; // what the bar can do is still the last app's
  way: RefObject<() => void>; // opens it from a list on a narrow screen
  onOpen: (name: string, place: string, pointer: boolean) => void;
}) {
  const box = useRef<HTMLDialogElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [at, setAt] = useState(0);
  const [packs, setPacks] = useState<{ who: string; of: Record<string, Pack | "lost"> }>({ who: "", of: {} });
  const [mac, setMac] = useState(false);
  const [hurry, setHurry] = useState(false); // Return was pressed before the pages were read
  const [going, setGoing] = useState<string | null>(null); // the app whose page gets the keyboard
  const member = bar.session?.member ?? null;
  const owner = member?.role === "owner";
  const who = member ? `${member.id} ${member.role}` : "";
  const names = apps.map(({ name }) => name).join(" ");

  const show = () => {
    setText("");
    setAt(0);
    setHurry(false);
    setOpen(true);
    box.current?.showModal(); // what is under it can't be reached, and closing it goes back to where the keyboard was
  };
  way.current = show;
  const close = () => box.current?.close();

  const pressed = useRef<(event: KeyboardEvent) => void>(() => undefined);
  pressed.current = (event) => {
    if (!opens(event, mac) || who === "") return;
    event.preventDefault(); // the browser's own search
    if (event.repeat) return;
    if (box.current?.open) close(); // `open` hears of a close a moment late
    else show();
  };
  useEffect(() => {
    setMac(/Mac|iPhone|iPad/.test(navigator.platform));
    const press = (event: KeyboardEvent) => pressed.current(event);
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, []);

  // Read again each time it opens. What is known from the last time is there at once.
  useEffect(() => {
    if (!open || who === "" || between) return;
    const gone = new AbortController();
    for (const name of names.split(" ").filter(Boolean)) {
      const put = (pack: Pack | "lost") =>
        !gone.signal.aborted && setPacks((was) => ({ who, of: { ...(was.who === who ? was.of : {}), [name]: pack } }));
      getQuietly(`/api/apps/${name}/pack`, AbortSignal.any([gone.signal, AbortSignal.timeout(GIVE_UP)])).then(
        (reply) => put(reply as Pack),
        () => put("lost"),
      );
    }
    return () => gone.abort();
  }, [open, who, names, between]);

  // The page that was chosen gets the keyboard, once it is there.
  useEffect(() => {
    if (going === null || bar.of !== going) return;
    setGoing(null);
    // A chat that lay over the page leaves it out of reach for a moment more.
    const go = (left: number) => {
      const main = document.getElementById("main");
      main?.focus({ preventScroll: true });
      if (left > 0 && document.activeElement !== main) requestAnimationFrame(() => go(left - 1));
    };
    window.setTimeout(() => go(5));
  }, [going, bar.of]);

  const known = packs.who === who ? packs.of : {};
  const first = [...apps].sort((one, other) => Number(other.name === here) - Number(one.name === here));
  const does: (Hit & { run: () => void })[] = [
    ...(bar.chat && !changing
      ? [{ name: bar.chat.open ? "Hide the chat panel" : "Show the chat panel", id: "chat", run: () => bar.chat?.show(!bar.chat.open) }]
      : []),
    ...((!changing && bar.session?.members) || [])
      .filter(({ id }) => id !== member?.id)
      .map(({ id, name, role }) => ({ name: `Change to ${name}, ${role}`, id, run: () => bar.become(id) })),
  ].map((one) => ({ ...one, where: "", kind: "do" as const, app: "", to: "" }));
  const all: Hit[] = [
    ...first.flatMap((app) => {
      const pack = known[app.name];
      return pack && pack !== "lost" ? pagesOf(app, pack, owner) : [];
    }),
    ...(apps.some(({ chat }) => chat) ? [{ name: "Chat", where: "", kind: "page" as const, app: CHAT, to: "", id: CHAT }] : []),
    ...does,
  ];
  const hits = open ? find(all, text) : [];
  const now = Math.min(at, Math.max(0, hits.length - 1));
  const lost = first.filter(({ name }) => known[name] === "lost");
  const reading = open && first.some(({ name }) => known[name] === undefined);
  useEffect(() => {
    list.current?.querySelector("[data-at]")?.scrollIntoView({ block: "nearest" });
  }, [now, text]);

  const choose = (hit: Hit | undefined, pointer: boolean) => {
    if (!hit) return;
    close();
    const act = does.find(({ id }) => id === hit.id);
    if (act) return act.run();
    if (bar.chat?.open && bar.chat.over) bar.chat.show(false, false); // it would hide the page
    setGoing(hit.app);
    if (hit.app !== CHAT || here !== CHAT) onOpen(hit.app, hit.to, pointer); // the chat's own address says which one is open
  };
  useEffect(() => {
    if (!hurry || reading) return;
    setHurry(false);
    choose(hits[now], false);
  }, [hurry, reading]);
  const onKey = (event: Press) => {
    if (event.nativeEvent.isComposing) return;
    const steps: Record<string, number> = { ArrowDown: now + 1, ArrowUp: now - 1 };
    const to = steps[event.key];
    if (to !== undefined && hits.length > 0) setAt((to + hits.length) % hits.length);
    else if (event.key === "Enter") !event.repeat && (reading && hits.length === 0 ? setHurry(true) : choose(hits[now], false));
    else return;
    event.preventDefault();
  };
  if (who === "") return null;
  return (
    <>
      <Button className="find" aria-label={NAME} aria-haspopup="dialog" aria-keyshortcuts={mac ? "Meta+K" : "Control+K"} onClick={show}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M20 20l-4.5-4.5M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0z" />
        </svg>
        <span className="find-name">
          Search<span className="word">, or go to a page</span>
        </span>
        <kbd className="word">{mac ? "⌘K" : "Ctrl K"}</kbd>
      </Button>
      {/* Outside the bar, which is out of reach while the chat lies over the page. */}
      {createPortal(<dialog
        ref={box}
        className="finder"
        aria-label={NAME}
        onClose={() => setOpen(box.current?.open ?? false)} // it may be open again by now
        onClick={(event: MouseEvent) => event.target === event.currentTarget && close()} // beside it
      >
        {open && (
          <div>
            <input
              role="combobox"
              aria-label={NAME}
              aria-expanded={hits.length > 0}
              aria-controls="found"
              aria-autocomplete="list"
              aria-activedescendant={hits[now] ? `found-${now}` : undefined}
              placeholder="The name of a page"
              autoComplete="off"
              autoCorrect="off"
              spellCheck={false}
              autoFocus
              value={text}
              onChange={(event) => {
                setText(event.target.value);
                setAt(0);
                setHurry(false);
              }}
              onKeyDown={onKey}
            />
            <ul id="found" ref={list} role="listbox" aria-label="Pages and actions" onMouseDown={(event) => event.preventDefault()}>
              {hits.map((hit, index) => (
                <li
                  key={hit.id}
                  id={`found-${index}`}
                  role="option"
                  aria-selected={index === now}
                  data-at={index === now || undefined}
                  onPointerMove={() => index !== now && setAt(index)}
                  onClick={(event) => choose(hit, event.detail > 0)}
                >
                  <span>{hit.name}</span>
                  {hit.where && <span className="quiet">{hit.where}</span>}
                </li>
              ))}
            </ul>
            {hits.length === 0 && !reading && lost.length === 0 && <p className="quiet">No page has that name. This finds pages, and not what is in them.</p>}
            {lost.map(({ name, called }) => (
              <p key={name} className="quiet">
                The pages of {called} could not be read, so they are not in this list. To try again, close this and open it again.
              </p>
            ))}
            <p role="status" className="heard">
              {reading ? "" : counted(hits.length)}
            </p>
          </div>
        )}
      </dialog>, document.body)}
    </>
  );
}
