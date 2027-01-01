import { useEffect, useRef, useState } from "react";
import type { Session } from "./api";
import type { Waits } from "./Needs";

/** What the page tells the bar along the top. The bar keeps it until the next page has its own, so
 * that nothing in it goes away when the app changes. */
export type Bar = {
  of: string; // the app that is open, or CHAT
  session: Session | null; // null: nobody can say who this is
  busy: boolean;
  become: (id: string) => void;
  chat: { open: boolean; over: boolean; show: (open: boolean, take?: boolean) => void } | null; // over: it lies over the page; take: and gets the keyboard, or its button does
  waits: Waits; // in the app that is open
  again: string; // changes when what waits elsewhere may be another
};

export const NOTHING: Bar = { of: "", session: null, busy: false, become: () => undefined, chat: null, waits: null, again: "" };

export function useBar() {
  return useState<Bar>(NOTHING);
}

/** Tells the bar, once the page has read what it is about (`ready`), and again when something of it is different. */
export function useTell(bar: Bar, ready: boolean, onBar: (bar: Bar) => void) {
  const now = useRef(bar);
  now.current = bar;
  const known = useRef(false); // the last page's stays until then
  known.current ||= ready;
  const { of, session, busy, chat, waits, again } = bar;
  const [has, open, over] = [chat !== null, chat?.open ?? false, chat?.over ?? false];
  useEffect(() => {
    if (!known.current) return;
    onBar({
      of,
      session,
      busy,
      waits,
      again,
      become: (id) => now.current.become(id),
      chat: has ? { open, over, show: (to, take) => now.current.chat?.show(to, take) } : null,
    });
  }, [of, session, busy, has, open, over, waits, again, onBar]);
}
