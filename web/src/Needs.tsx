import { useEffect, useRef, useState } from "react";
import { getQuietly, type Needs } from "./api";
import { CantTell } from "./messages";
import { when } from "./dates";
import { Button } from "./parts";

const GIVE_UP = 15_000; // ms

/** What waits for a person: null until it is known, and "lost" when it can't be told. */
export type Waits = Needs | "lost" | null;

/** Asked once for the whole page, so that every place that shows the number shows the same one.
 * `again` changes when it may be another. `who` is null for a person who can't settle anything. */
export function useNeeds(who: string | null, again: string): Waits {
  const [needs, setNeeds] = useState<Waits>(null);
  const newest = useRef(0);
  const seen = useRef(0); // the newest one that was answered
  useEffect(() => {
    setNeeds(null); // it was the last person's
    seen.current = newest.current; // and so is what is still to come
  }, [who]);
  useEffect(() => {
    const mine = ++newest.current;
    if (who === null) return;
    getQuietly("/api/needs", AbortSignal.timeout(GIVE_UP)).then(
      (reply) => {
        const now = reply as Needs;
        // Each one that is newer than what is shown, so that the number moves while answers follow
        // each other quickly.
        if (mine <= seen.current) return;
        seen.current = mine;
        setNeeds(now.count === null ? "lost" : now);
      },
      () => mine === newest.current && setNeeds("lost"),
    );
  }, [who, again]);
  return needs;
}

/** The same for every app in the bar. The open one's is what its own page shows, and the others are
 * asked for. What is known stays until there is an answer, so that no number goes away and comes back. */
export function useAllNeeds(names: string[], here: string, who: string | null, mine: Waits, again: string): Record<string, Waits> {
  const [all, setAll] = useState<{ who: string | null; of: Record<string, Waits> }>({ who, of: {} });
  const list = names.join(" ");
  useEffect(() => {
    if (who === null || list === "") return;
    const put = (name: string, now: Waits) =>
      setAll((was) => ({ who, of: { ...(was.who === who ? was.of : {}), [name]: now } }));
    const gone = new AbortController();
    for (const name of list.split(" ").filter((one) => one !== here)) {
      getQuietly(`/api/apps/${name}/needs`, AbortSignal.any([gone.signal, AbortSignal.timeout(GIVE_UP)])).then(
        (reply) => !gone.signal.aborted && put(name, (reply as Needs).count === null ? "lost" : (reply as Needs)),
        () => !gone.signal.aborted && put(name, "lost"),
      );
    }
    return () => gone.abort();
  }, [list, here, who, again]);
  useEffect(() => {
    if (who === null || mine === null || !list.split(" ").includes(here)) return;
    setAll((was) => ({ who, of: { ...(was.who === who ? was.of : {}), [here]: mine } }));
  }, [list, here, who, mine]);
  return who !== null && all.who === who ? all.of : {};
}

/** The number, or null when there is none to show. It is never 0 because something failed. */
export const counted = (needs: Waits) => (needs === null || needs === "lost" ? null : needs.count);

/** How many things wait in an app. Nothing for none, and a question mark when nobody can say. */
export function Count({ waits }: { waits: Waits | undefined }) {
  if (waits === "lost") {
    return (
      <span className="count lost">
        <span aria-hidden="true">?</span>
        <span className="heard"> What waits there could not be counted</span>
      </span>
    );
  }
  const count = counted(waits ?? null);
  if (!count) return null;
  return (
    <span className="count">
      {count > 99 ? "99+" : count}
      <span className="heard"> waiting</span>
    </span>
  );
}

/** The same, for a person who can't settle any of it: what it is, and who can. */
export function Theirs({ needs, who }: { needs: Waits; who: string[] }) {
  if (needs === null || needs === "lost" || needs.said.length === 0 || needs.count === 0) return null;
  return (
    <p className="quiet">
      {needs.said.join(" ")} {who.join(" or ")} can settle this.
    </p>
  );
}

const things = (count: number) => (count === 0 ? "Nothing needs you." : count === 1 ? "1 thing needs you." : `${count} things need you.`);

/** The number in a sentence, and what it is made of. */
export function Needed({ needs, onOpen, plain = false }: { needs: Waits; onOpen?: () => void; plain?: boolean }) {
  if (needs === null) return null;
  const count = counted(needs);
  if (needs === "lost" || count === null) {
    return (
      <CantTell>
        <p>What needs you could not be counted, so there may be something.</p>
        {onOpen && <Button onClick={onOpen}>Open Review</Button>}
      </CantTell>
    );
  }
  return (
    <section className={count > 0 && !plain ? "needs" : "needs none"} aria-label="What needs you">
      <h2>{things(count)}</h2>
      {needs.said.length > 0 && <p>{needs.said.join(" ")}</p>}
      {needs.last && (
        <p>
          Settled by {needs.last.by}, {when(needs.last.at)}.
        </p>
      )}
      {onOpen && count > 0 && (
        <Button className="main" onClick={onOpen}>
          Open Review
        </Button>
      )}
    </section>
  );
}
