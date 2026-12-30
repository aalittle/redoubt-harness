import type { Word } from "./api";
import { List } from "./parts";

/** One of the filters. Its options stand under headings where the pack has any. */
export function Choices({
  word,
  chosen,
  named = false,
  onChoose,
}: {
  word: Word;
  chosen: string;
  named?: boolean; // its name stands in it, and not above it
  onChoose: (pick: string) => void;
}) {
  const label = word.options.find(({ pick }) => pick === chosen)?.label;
  const face = (
    <>
      <span className="quiet">{word.name}</span> {label}
    </>
  );
  return (
    <List
      name={word.name}
      value={chosen}
      face={named && label ? face : undefined}
      options={word.options.map(({ pick, label, under }) => ({ value: pick, label, under }))}
      onChoose={onChoose}
    />
  );
}
