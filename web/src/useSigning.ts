// Signing for what was chosen before, and taking that back. Review and the end of adding a file both
// use it, so the record is asked in the same way when a reply is lost.

import { useEffect, useState } from "react";
import { Failed, get, post, type Outcome } from "./api";
import type { Group } from "./groups";
import { plural, useAction } from "./shared";
import { changesIn, signed } from "./signing";

export function useSigning({
  item,
  mended,
  onSigned,
  onChanged,
  onLand,
}: {
  item: string; // what one row is called
  mended: number; // times everything was read again after trouble
  onSigned: (ids: ReadonlySet<string>, last: { id: string; changes: number }) => void;
  onChanged: () => void;
  onLand: () => void; // the button that was pressed may be gone, so the keyboard goes here
}) {
  const [doubt, setDoubt] = useState<{ id: string; groups: Group[] } | null>(null); // its reply never came
  const { busy, note, act } = useAction();
  const saved = (id: string, groups: Group[], count: number) => {
    onSigned(new Set(groups.flatMap(({ items }) => items.map((one) => one.id))), { id, changes: count });
    onChanged();
    return `Signed. ${plural(count, item)} saved.`;
  };
  const sign = (groups: Group[]) =>
    act(async () => {
      const all = signed(groups);
      // Made here, so that the record can be asked about it if the reply is lost.
      const signature = crypto.randomUUID();
      try {
        const outcome = await post<Outcome>("/api/queue/sign", { signature, signed: all, changes: changesIn(all) });
        return saved(signature, groups, outcome.changes);
      } catch (error) {
        if (error instanceof Failed && error.unsure) setDoubt({ id: signature, groups });
        throw error;
      } finally {
        onLand();
      }
    });
  const takeBack = (one: { id: string; changes: number }) =>
    act(async () => {
      try {
        const outcome = await post<Outcome>("/api/queue/take-back", { signature: one.id, changes: one.changes });
        return `Taken back. ${plural(outcome.changes, "change")} undone.`;
      } finally {
        onChanged();
        onLand();
      }
    });
  const check = ({ id, groups }: { id: string; groups: Group[] }) =>
    act(async () => {
      const record = await get<{ changes: number | null }>(`/api/queue/signed/${id}`);
      setDoubt(null);
      onLand();
      if (record.changes !== null) return saved(id, groups, record.changes);
      return "I looked at the record. Your signature was not saved, so you can sign again.";
    });
  // The page has just read everything again. Ask the record before offering to sign again.
  useEffect(() => {
    if (doubt !== null && mended > 0) void check(doubt);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mended]);
  return { busy, note, doubt: doubt !== null, sign, takeBack };
}
