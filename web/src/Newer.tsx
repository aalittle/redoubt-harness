import { useEffect, useState, type ReactNode } from "react";
import { get } from "./api";
import { clock, when } from "./dates";

type Who = { by: string; at: string; mine: boolean };

const today = (at: Date) => at.toDateString() === new Date().toDateString();

/** Something newer was saved while a person typed. It says whose, and that nothing typed is gone. */
export function Newer({ what, was, children }: { what: string; was: string; children: ReactNode }) {
  const [who, setWho] = useState<Who | null>(null); // null: not known yet, or it can't be told
  useEffect(() => {
    let gone = false;
    get<Who>(`/api/proposals/${encodeURIComponent(was)}`).then(
      (found) => gone || setWho(found),
      () => undefined, // then it says no name
    );
    return () => {
      gone = true;
    };
  }, [was]);
  const at = who && new Date(who.at);
  const then = at && (today(at) ? `at ${clock(at)}` : `on ${when(who.at)}`);
  return (
    <div className="stopped newer">
      <strong role="status">{who?.mine ? `You saved ${what} somewhere else.` : `Someone saved ${what}.`}</strong>
      <p>
        {who ? `${who.mine ? "That was" : `${who.by} saved it`} ${then}. ` : ""}What you typed is kept here, unsaved.
      </p>
      {children}
    </div>
  );
}
