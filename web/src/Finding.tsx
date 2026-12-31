import { useEffect, useRef, useState } from "react";
import type { Word } from "./api";
import { Button } from "./parts";
import { asPart, tidy } from "./typed";

/** One of the filters that is typed, and sent by Enter or its button. What is typed and not sent yet
 * stays when another filter is changed. */
export function Finding({ word, onFind }: { word: Word; onFind: (part: string) => void }) {
  const [text, setText] = useState(word.text ?? "");
  const field = useRef<HTMLInputElement>(null);
  const sent = useRef(word.text ?? "");
  useEffect(() => {
    // Another way in, such as a link or Back, set it. What was typed since is not written over.
    const was = sent.current;
    sent.current = word.text ?? "";
    setText((now) => (tidy(now) === was ? sent.current : now));
  }, [word.text]);
  return (
    <form
      role="search"
      aria-label={word.name}
      className="find-field"
      onSubmit={(event) => {
        event.preventDefault();
        onFind(asPart(text));
      }}
    >
      <input
        ref={field}
        aria-label={word.name}
        value={text}
        placeholder={word.example || undefined}
        autoComplete="off"
        enterKeyHint="search"
        onChange={(event) => setText(event.target.value)}
      />
      <Button>Find</Button>
      {word.text && (
        <Button
          type="button"
          className="link"
          onClick={() => {
            setText("");
            field.current?.focus();
            onFind("");
          }}
        >
          Clear
        </Button>
      )}
    </form>
  );
}
