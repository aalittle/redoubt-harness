"use client";

import { useCallback, useEffect, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { get, post, setToken, type Opens, type Pack, type Run, type Session } from "../api";
import type { Left } from "../Figures";
import { useAdding } from "../adding";
import { Folder, useFolder, waiting } from "../Folder";
import { Import } from "../Import";
import { Letter } from "../Letter";
import { Message } from "../messages";
import { Nav, Tabs } from "../Nav";
import { counted, useNeeds } from "../Needs";
import { Button, List } from "../parts";
import { address, belongs, CHAT, keep, LETTER } from "../places";
import { Promised, Proofs, Unkept, useKept } from "../Proof";
import { useAction } from "../shared";
import { Named } from "../SeeRows";
import { Starting } from "../Starting";
import type { Target, Wanted } from "../Ask";
import { usePlace } from "../usePlace";
import { Banner, useTrouble } from "../Banner";
import { useBeside } from "../beside";
import { Alone } from "../Alone";
import { Apps, useApps } from "../Apps";
import { useBar, useTell, type Bar } from "../bar";
import { Chat } from "../Chat";
import { AsksAbout, type Subject } from "../subject";
import { FILES, LIMITS, lookAt, looksAt, REVIEW, spots, STEPS, TAUGHT, titleOf, viewOf, within, type View } from "../views";

const START = "Import"; // the first file and the first list, before there is a letter to read

/** Said once to a person who could change things a moment ago. */
const LOWERED = "An owner made you a viewer. You can look and ask, and a change you made after that was not saved.";

/** Addresses from before the letter, and the view that has it now. */
const MOVED: Record<string, string> = { Ask: STEPS, Review: REVIEW, Memory: TAUGHT, Agent: LIMITS };

/** What stays when the app changes: the bar with the apps, and what is typed in the chat. */
export default function Page() {
  const { apps, app, here, from, open, stage, waits } = useApps();
  const [draft, setDraft] = useState({ of: "", text: "" });
  const [under, setUnder] = useState(false);
  const [bar, setBar] = useBar();
  return (
    <>
      <Apps apps={apps} here={here} between={app === null} under={under} bar={bar} onOpen={open} />
      {app === CHAT && apps.length > 0 && <Alone apps={apps} from={from} draft={draft} onDraft={setDraft} onBar={setBar} onApp={open} />}
      {app !== null && app !== CHAT && <InApp key={app} here={here} draft={draft} onDraft={setDraft} onUnder={setUnder} onBar={setBar} onApp={open} />}
      <p role="status" className="heard">{waits ? "Opening the page." : ""}</p>
      {/* Filled by useKeep.ts, and last, so that what looks for a part of the page finds the real one. */}
      <div ref={stage} className="last" aria-hidden="true" inert />
    </>
  );
}

/** The one of these that is seen: the bar has it on a wide screen, and the page's header on a narrow one. */
const seen = (which: string) => [...document.querySelectorAll<HTMLElement>(which)].find((one) => one.checkVisibility());

export type Draft = { of: string; text: string }; // whose it is, so that nobody else finds it

function InApp({
  here: app,
  draft,
  onDraft,
  onUnder,
  onBar,
  onApp,
}: {
  here: string; // its name
  draft: Draft;
  onDraft: Dispatch<SetStateAction<Draft>>;
  onUnder: (under: boolean) => void;
  onBar: (bar: Bar) => void;
  onApp: (name: string, place: string) => void; // to a place in another app
}) {
  const [session, setSession] = useState<Session | null>(null);
  const [pack, setPack] = useState<Pack | null>(null);
  const [place, go, turns, stay] = usePlace(); // null: nobody has chosen one yet
  const [switches, setSwitches] = useState(0);
  const [changes, setChanges] = useState(0); // times something here may have changed the data
  const [sent, setSent] = useState(0); // times something on the page asked for a change
  const [looks, setLooks] = useState(0); // times the person came back to this window
  const [wanted, setWanted] = useState<(Wanted & { member: string }) | null>(null); // to open
  // The last time one screen opened another: both addresses, and where on the first one it was.
  // `now` is that of the other one since its lists were set to something else.
  const [trip, setTrip] = useState<{ from: string; title: string; left: Left; to: string; now: string } | null>(null);
  const nobody = useRef(false); // nobody existed yet when this page last looked
  // The person the first import made. Nobody was here before them, so nothing needs clearing away.
  const [founder, setFounder] = useState<string | null>(null);
  const { busy, note, act } = useAction();
  const trouble = useTrouble();
  const [toProofs, setToProofs] = useState(false); // the way to the promises was pressed
  const last = useRef<Session["member"]>(null); // who was here when this page last looked
  const [lowered, setLowered] = useState(false); // they were an owner then, and are not any more
  const chat = useBeside();
  const [about, setAbout] = useState<{ of: string; is: Subject } | null>(null); // for the next question
  const [mended, setMended] = useState(0); // times everything had to be read again after trouble

  /** What the last person set is not for this one, here or further back. */
  const settle = (who: string | null) => {
    const now = belongs(who);
    if (now) stay(now);
  };
  const load = useCallback(async () => {
    const now = await get<Session>("/api/session");
    settle(now.member?.id ?? null); // another tab can switch the profile too
    setToken(now.csrf);
    setSession(now);
    const [who, before] = [now.member, last.current];
    last.current = who;
    if (who?.role === "owner" || who?.id !== before?.id) setLowered(false);
    else if (before?.role === "owner") setLowered(true); // this page starts again, so it says why
    if (nobody.current && now.member) setFounder(now.member.id);
    nobody.current = now.members.length === 0;
    const ready = now.member !== null || now.members.length === 0;
    setPack(ready ? await get<Pack>("/api/pack") : null);
    if (now.members.length === 0) go({ screen: START, part: null }); // and it stays there to say how it went
  }, []);

  useEffect(() => {
    void act(load);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);

  const become = (id: string) =>
    act(async () => {
      setWanted(null); // the last member's, and this one may not open it
      setTrip(null);
      adding.drop();
      try {
        setToken((await post<{ csrf: string }>("/api/session", { member: id }, false)).csrf);
        settle(id); // before the views start again for them
      } finally {
        // Even when it failed: the switch may have happened and only the reply been lost. If the
        // server can't say who this is now, show nobody rather than the old name.
        setSwitches((n) => n + 1);
        await load().catch((error: unknown) => {
          setSession(null);
          throw error;
        });
      }
    });

  // Another tab may have switched the profile, or the terminal may have run something.
  useEffect(() => {
    const back = () => {
      setLooks((n) => n + 1);
      void load().catch(() => undefined); // the next thing they do will say what is wrong
    };
    window.addEventListener("focus", back);
    return () => window.removeEventListener("focus", back);
  }, [load]);

  const reload = () => {
    const changed = () => setChanges((n) => n + 1);
    // After the first file the server has to say who is here before anything of theirs is asked for.
    if (nobody.current) return void act(() => load().finally(changed));
    changed();
    void act(load);
  };
  /** After trouble. The screens that keep what they read start again, so nothing old is left. */
  const lookAgain = async () => {
    await load();
    setMended((n) => n + 1);
    setChanges((n) => n + 1);
    setLooks((n) => n + 1);
    main.current?.focus(); // the button that was pressed goes away
  };
  const member = session?.member ?? null;
  const first = session?.members.length === 0;
  // Here and not on its own screen, so that the file is still there after they looked elsewhere.
  const adding = useAdding(member?.id ?? null, member?.role === "owner" || first, reload);
  const asking = adding.question !== null || adding.reading !== null;
  const letter = !first && place?.screen !== START;
  // The address can be an old one, or name a view that this pack doesn't have.
  const waits = useNeeds(member?.id ?? null, `${changes} ${looks} ${sent} ${mended}`);
  const needs = member?.role === "owner" ? waits : null; // the number is for who can settle it
  const named = place === null ? null : (MOVED[place.screen] ?? place.part ?? (/^pack:(.+)$/.exec(place.screen)?.[1] ?? null));
  const owner = member?.role === "owner";
  const at = letter && place?.part === named ? (place?.pick ?? null) : null; // what its lists are set to
  // Nobody is here before the first import, and that is the one view there is.
  const called = pack?.called ?? "Redoubt";
  const view = pack && viewOf(pack, letter ? named : FILES, at, owner || first === true);
  const part = view?.name ?? null;
  // Only where it is shown: with the files, and in Review.
  const folder = useFolder((owner || first === true) && pack?.importer != null && (part === FILES || part === REVIEW), `${changes} ${looks} ${mended} ${member?.id}`);
  const all = pack && member && !first ? spots(pack, owner) : [];
  const spot = all.find(({ id }) => id === view?.place);
  const way = ({ name, parts }: View) => address({ screen: LETTER, part: name, pick: parts[0] ?? null });
  const title = titleOf(first ? null : view, called); // before there is a household there is one page
  useEffect(() => {
    document.title = title;
  }, [title]);
  const open = (name: string | null) => go({ screen: LETTER, part: name });
  const openSteps = (target: Target) => {
    if (!member) return;
    go({ screen: LETTER, part: STEPS, pick: target.id });
    setWanted({ ...target, at: Date.now(), member: member.id });
  };
  /** Where a question that was asked before opens again. */
  const again = ({ id }: Run) => address({ screen: LETTER, part: STEPS, pick: id });
  const onPage = `${place?.screen} ${place?.part}`;
  useEffect(() => {
    setLowered(false); // they went on to another page
  }, [onPage]);
  const [askedOn, setAskedOn] = useState<string | null>(null);
  const look = async (pick: string) => {
    const { opens } = await post<{ opens: Opens | null }>("/api/look", { pick }, false);
    // Where the figure has a page with room for the answer, it is shown there.
    if (opens) {
      if (view && part !== opens.screen) return travel(opens, { pick: at, question: "", scroll: window.scrollY });
      return go({ screen: LETTER, part: opens.screen, pick: opens.pick });
    }
    if (looksAt(part) === null) setAskedOn(part);
    open(lookAt(pick));
  };
  const here = place && address(place);
  const by = `${switches} ${member?.id} ${member?.role}`; // what was put in the chat is not for the next member
  const arrived = trip !== null && (here === trip.to || here === trip.now);
  // What its lists are set to since, which only the address has besides. As the place itself it would
  // open the view again.
  const [set, setSet] = useState<{ on: string; pick: string | null } | null>(null);
  const on = `${turns} ${by} ${part} ${here}`;
  const settled = (pick: string | null) => {
    // A part of this screen that belongs in another place.
    if (view && pick !== null && view.parts.length > 0 && !within(view.parts, pick)) {
      return go({ screen: LETTER, part, pick });
    }
    keep({ screen: LETTER, part, pick });
    setSet((was) => (was?.on === on && was.pick === pick ? was : { on, pick }));
    if (arrived) setTrip({ ...trip, now: address({ screen: LETTER, part, pick }) });
  };
  const travel = (to: Opens, left: Left) => {
    if (!view) return;
    const from = { screen: LETTER, part, pick: left.pick };
    const next = { screen: LETTER, part: to.screen, pick: to.pick };
    setTrip({ from: address(from), title: view.title, left, to: address(next), now: address(next) });
    stay(from);
    go(next);
  };
  // The letter has a header of its own, so the button that was pressed is gone.
  const main = useRef<HTMLElement>(null);
  const was = useRef(letter);
  useEffect(() => {
    if (was.current === letter) return;
    was.current = letter;
    main.current?.focus();
    window.scrollTo(0, 0);
  }, [letter]);
  const kept = useKept({
    member: member?.id ?? null,
    role: member?.role ?? "",
    looks,
    onLost: () => void load().then(() => setLooks((n) => n + 1), () => undefined),
  });
  const prove = () => {
    setToProofs(true);
    open(LIMITS);
  };
  const chats = pack !== null && pack.chat && member !== null && !first;
  const lies = chats && chat.open && chat.over; // over the page, which is out of reach meanwhile
  useEffect(() => {
    onUnder(lies);
    return () => onUnder(false);
  }, [lies, onUnder]);
  const showChat = (open: boolean, take = true) => {
    chat.show(open);
    if (!take) return;
    // The button that was pressed goes away, once this is drawn. A chat that lay over the page leaves
    // the bar out of reach for a moment more.
    const go = (left: number) => {
      const to = open ? (document.querySelector<HTMLElement>("#chat textarea") ?? document.querySelector<HTMLElement>("#chat button")) : seen('[aria-controls="chat"]');
      to?.focus();
      if (left > 0 && document.activeElement !== to) requestAnimationFrame(() => go(left - 1));
    };
    window.setTimeout(() => go(5));
  };
  useTell({ of: app, session, busy, become: (id) => void become(id), chat: chats ? { open: chat.open, over: chat.over, show: showChat } : null, waits: needs, again: `${changes} ${looks} ${sent} ${mended}` }, pack !== null || first === true, onBar);
  const askAbout = (is: Subject | null) => setAbout(is && { of: by, is });
  // The page that is open, when the server can read it again.
  const screen = part ?? pack?.letter?.name ?? "";
  const page: Subject | null =
    pack && view && (part === null || pack.screens.some(({ name }) => name === part))
      ? { screen, pick: set?.on === on ? set.pick : at, row: null, label: `the page ${view.title}` }
      : null;
  const askRow =
    chats && page && pack.no_model === null
      ? ({ id, name }: { id: string; name: string }) => {
          askAbout({ ...page, row: id, label: name });
          showChat(true);
        }
      : null;
  const files = pack && (
    <>
      {pack.importer && (
        <Import
          pack={pack}
          importer={pack.importer}
          first={first}
          owner={owner || first}
          adding={adding}
          folder={folder && <Folder folder={folder} busy={adding.busy} onPick={adding.open} onChanged={reload} />}
          mended={mended}
          changes={changes}
          onChanged={reload}
          onReview={() => open(REVIEW)}
        />
      )}
      {pack.starting && member && !asking && (
        <Starting
          step={
            pack.importer && adding.added && adding.of !== null
              ? `${pack.importer.title}. Question ${adding.of} of ${adding.of}`
              : ""
          }
          owner={owner}
          changes={changes}
          thing={pack.wording.group}
          onChanged={reload}
          onDone={() => open(null)}
        />
      )}
    </>
  );
  return (
    <div className="desk">
      <a
        className="skip"
        inert={lies}
        href="#main"
        onClick={(event) => {
          event.preventDefault(); // or the address would no longer say which screen this is
          main.current?.focus();
        }}
      >
        Skip to the page
      </a>
      <header className="side" inert={lies}>
        <h1 className="heard">{called}</h1>
        {session && member && all.length > 0 && (
          <Nav spots={all} here={spot?.id ?? ""} waiting={counted(needs)} to={way} chat={chats && !chat.open && (
            <Button id="show-chat" className="link" aria-expanded={false} aria-controls="chat" onClick={() => showChat(true)}>
              <span className="long">Show the </span>
              <span className="cap">chat</span>
            </Button>
          )}>
            <div className="who">
              <List
                name="Who uses this page. It is not a login"
                value={member.id}
                busy={busy}
                options={session.members.map((m) => ({ value: m.id, label: `${m.name}, ${m.role}` }))}
                onChoose={(to) => void become(to)}
              />
            </div>
          </Nav>
        )}
      </header>
      <div className="page" inert={lies}>
      <Banner trouble={trouble} onLook={lookAgain} />
      {member && trouble === null && <Unkept kept={kept} onOpen={prove} />}
      {spot && view && <Tabs spot={spot} open={view} to={way} />}
      {/* The key makes each screen start again after a switch, so nothing of the last member stays.
          It has the member too, because another tab can switch the profile for this one, and what
          they may do, because an owner can change that. */}
      <main key={`${switches} ${member && !(owner && member.id === founder) ? `${member.id} ${member.role}` : undefined}`} id="main" ref={main} tabIndex={-1}>
        {/* The banner says it better. */}
        <Message note={trouble === null ? (note ?? (lowered ? { text: LOWERED, bad: true } : null)) : null} />
        {session && !member && !first && (
          <div className="plain">
            <h2>Who is using Redoubt?</h2>
            <p>This is not a login. It decides what you can do, and whose notes you see.</p>
            <div className="row">
              {session.members.map((m) => (
                <Button key={m.id} busy={busy} onClick={() => void become(m.id)}>
                  {m.name}, {m.role}
                </Button>
              ))}
            </div>
          </div>
        )}
        {pack && pack.no_app !== null && (first || part === REVIEW) && (
          <div className="plain">
            <h2>{pack.no_app}</h2>
            <p>
              An app brings the data, the screens and the questions you can ask.
              {first && (
                <>
                  {" "}
                  There is no household yet either. To make one, run this in the terminal, with your own names:{" "}
                  <code>redoubt household create &quot;Our home&quot; --owner Ana</code>
                </>
              )}
            </p>
          </div>
        )}
        {pack && member && letter && (
          <Named.Provider value={pack.columns}>
          <AsksAbout.Provider value={askRow}>
          <Letter
            pack={pack}
            owner={owner}
            looks={looks}
            changes={changes}
            open={part}
            onOpen={open}
            needs={needs}
            theirs={waits}
            settlers={session?.members.filter(({ role }) => role === "owner").map(({ name }) => name) ?? []}
            onWaiting={() => setSent((n) => n + 1)}
            onAsk={(run) => go({ screen: LETTER, part: STEPS, pick: run })}
            onChanged={reload}
            onReview={() => open(REVIEW)}
            onSteps={openSteps}
            onLook={look}
            askedOn={askedOn}
            mended={mended}
            files={files}
            newFiles={waiting(folder)}
            pick={place?.part === part ? at : null}
            turns={turns}
            onPick={settled}
            leftAt={trip?.from === here ? trip.left : null}
            back={arrived ? { title: trip.title, to: trip.from } : null}
            onGo={travel}
            wanted={wanted?.member === member.id ? wanted : null}
            to={again}
            proofs={
              <Proofs
                kept={kept}
                guarded={pack.wording.guarded}
                asked={toProofs}
                onCame={() => setToProofs(false)}
                onReview={() => open(REVIEW)}
                onRun={openSteps}
              />
            }
          />
          </AsksAbout.Provider>
          </Named.Provider>
        )}
        {!letter && files}
      </main>
      {member && part !== LIMITS && <Promised kept={kept} onOpen={prove} />}
      </div>
      {/* Outside the page, so that it stays as it is while the page changes. Not for the next member. */}
      {chats && member && (
        <Chat
          key={`${switches} ${member.id} ${member.role}`}
          text={draft.of === member.id ? draft.text : ""}
          onText={(to) => onDraft((was) => ({ of: member.id, text: typeof to === "string" ? to : to(was.of === member.id ? was.text : "") }))}
          page={page}
          about={about?.of === by ? about.is : null}
          onAbout={askAbout}
          onAsked={(on) => setAbout((now) => (now?.is === on ? null : now))}
          open={chat.open}
          over={chat.over}
          owner={owner}
          fresh={`${changes} ${looks} ${sent} ${mended}`}
          onHide={() => showChat(false)}
          onPlace={(app, to, pick) => {
            if (app) return onApp(app, address({ screen: LETTER, part: to, pick }));
            if (chat.over) showChat(false);
            if (to === STEPS && pick) openSteps({ id: pick });
            else go({ screen: LETTER, part: to, pick });
          }}
          onChanged={reload}
          onWaiting={() => setSent((n) => n + 1)}
        />
      )}
    </div>
  );
}
