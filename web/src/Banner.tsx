import { useEffect, useState } from "react";
import { Failed, readAt, settled, troubleNow, watchers } from "./api";
import { clock } from "./dates";
import { Button } from "./parts";
import { Info } from "./shared";
import { BACK, WORDS, type Trouble } from "./trouble";

/** What is wrong with the whole page, or null. */
export function useTrouble() {
  const [trouble, setTrouble] = useState(troubleNow);
  useEffect(() => {
    watchers.add(setTrouble);
    return () => {
      watchers.delete(setTrouble);
    };
  }, []);
  return trouble;
}

/** Says what still works and the one thing to do. `onLook` reads everything again, or throws. */
export function Banner({ trouble, onLook }: { trouble: Trouble | null; onLook: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState("");
  useEffect(() => {
    if (trouble !== null) setSaid("");
  }, [trouble]);
  const look = async (was: Trouble) => {
    setBusy(true);
    setSaid("");
    try {
      await onLook();
      settled();
      setSaid(BACK[was]);
    } catch (error) {
      // After a save that may be lost, the title stays. What to do can be another thing by now.
      const now = was === "unsure" && error instanceof Failed ? error.trouble : null;
      setSaid(`Not yet. I tried just now. ${now ? WORDS[now].todo : ""}`.trim());
    } finally {
      setBusy(false);
    }
  };
  const words = trouble && WORDS[trouble];
  const from = readAt();
  return (
    <>
      {words && (
        <section className="trouble" role="alert">
          <div>
            <h2>
              {words.title} <Info about="trouble" />
            </h2>
            <p>
              {words.still}
              {from && ` It is from ${clock(from)}.`}
            </p>
            <p>{words.todo}</p>
          </div>
          <Button busy={busy} onClick={() => void look(trouble)}>
            {busy ? "Looking…" : words.button}
          </Button>
        </section>
      )}
      <p role="status" className={said ? "note over" : "note empty"}>
        {said}
      </p>
    </>
  );
}
