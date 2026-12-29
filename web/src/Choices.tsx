import type { Word } from "./api";
import { Button, List } from "./parts";

/** One word: a list, set in a sentence or among filters. Its options stand under headings where the pack has any.
 * A step can go to something that is not in the list. It is, once the server has answered. */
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

/** The same, for a few options that all stand in view. */
export function Switch({
  word,
  chosen,
  onChoose,
}: {
  word: { name: string; options: Pick<Word["options"][number], "pick" | "label">[] };
  chosen: string;
  onChoose: (pick: string) => void;
}) {
  return (
    <div className="field switch" role="group" aria-label={word.name}>
      <span aria-hidden="true">{word.name}</span>
      <div>
        {word.options.map(({ pick, label }) => (
          <Button key={pick} type="button" aria-pressed={pick === chosen} onClick={() => pick !== chosen && onChoose(pick)}>
            {label}
          </Button>
        ))}
      </div>
    </div>
  );
}
