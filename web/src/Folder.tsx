import { useEffect, useState } from "react";
import type { InTheFolder } from "./adding";
import { Failed, getQuietly, post, type FilePreview, type InFolder } from "./api";
import { CantTell, Message } from "./messages";
import { Button } from "./parts";
import { Info, plural, useAction } from "./shared";

const GIVE_UP = 15_000; // ms
const EACH = 20_000; // ms between two looks in the folder while the page is in view
const FIRST = 8; // new rows shown before "Show all"

/** The files in the person's folder that are not added yet: null until it is known or when there is
 * no such thing here, and "lost" when it can't be told. `again` changes when it may be another. */
export function useFolder(on: boolean, again: string): InFolder | "lost" | null {
  const [folder, setFolder] = useState<InFolder | "lost" | null>(null);
  useEffect(() => {
    if (!on) {
      setFolder(null);
      return;
    }
    let gone = false;
    const look = () => {
      if (document.visibilityState === "hidden") return;
      getQuietly("/api/folder", AbortSignal.timeout(GIVE_UP)).then(
        (reply) => !gone && setFolder(reply as InFolder),
        (error: unknown) => !gone && setFolder(error instanceof Failed && error.status === 404 ? null : "lost"),
      );
    };
    look();
    const timer = window.setInterval(look, EACH);
    return () => {
      gone = true;
      window.clearInterval(timer);
    };
  }, [on, again]);
  return folder;
}

/** How many wait there, for a line on another view. */
export const waiting = (folder: InFolder | "lost" | null) =>
  folder === null || folder === "lost" ? 0 : folder.files.filter(({ id }) => id !== null).length;

/** What is new in a file, beside the last question about it. */
export function NewRows({ preview }: { preview: FilePreview }) {
  const [all, setAll] = useState(false);
  const rows = all ? preview.rows : preview.rows.slice(0, FIRST);
  return (
    <>
      <h3>{preview.title}</h3>
      <ul className="new-lines">
        {preview.lines.map((line, index) => (
          <li key={index}>{line}</li>
        ))}
      </ul>
      {rows.length > 0 && (
        <table className="new-rows">
          <caption className="heard">{preview.title}</caption>
          <thead>
            <tr>
              {preview.headings.map((heading) => (
                <th key={heading} scope="col">
                  {heading}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={index}>
                {row.map((cell, at) => (
                  <td key={at}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {preview.rows.length > FIRST && (
        <p>
          <Button type="button" className="link" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? `Show the first ${FIRST}` : `Show ${preview.more > 0 ? "the first " : "all "}${preview.rows.length}`}
          </Button>
        </p>
      )}
      {all && preview.more > 0 && <p className="quiet">{preview.more} more are not listed here.</p>}
    </>
  );
}

/** The folder where a person saves their files. Picking one asks about it like any other file. */
export function Folder({
  folder,
  busy: asking,
  onPick,
  onChanged,
}: {
  folder: InFolder | "lost";
  busy: boolean; // a file is being read
  onPick: (file: InTheFolder) => void;
  onChanged: () => void;
}) {
  const { busy, note, act } = useAction();
  return (
    <div className="folder">
      <div className="heading">
        <h3>From your folder</h3>
        <Info about="folder" />
      </div>
      {folder === "lost" ? (
        <CantTell>
          <p>The folder could not be read, so there may be new files in it.</p>
        </CantTell>
      ) : !folder.exists ? (
        <>
          <p>
            Redoubt can look for new files in one folder on this computer: <span className="path">{folder.path}</span>
          </p>
          <Button
            busy={busy}
            onClick={() =>
              void act(async () => {
                await post("/api/folder", {});
                onChanged();
              })
            }
          >
            Make this folder
          </Button>
          <Message note={note} />
        </>
      ) : (
        <>
          <p>
            Save files in <span className="path">{folder.path}</span> and they show here. Nothing is added until you say so.
          </p>
          {folder.files.length === 0 && <p>No new files in it.</p>}
          <ul className="lines">
            {folder.files.map(({ id, name, problem }) => (
              <li key={id ?? name}>
                <div>
                  <strong className="path">{name}</strong>
                  {problem && <p className="note bad">{problem}</p>}
                </div>
                {id !== null && (
                  <div className="both">
                    <Button className="small" busy={asking} aria-label={`See what is new in ${name}`} onClick={() => onPick({ id, name })}>
                      See what is new
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
          <p className="quiet">
            {[
              folder.added > 0 && `${plural(folder.added, "file")} in it ${folder.added === 1 ? "is" : "are"} added already, so you can delete ${folder.added === 1 ? "it" : "them"}.`,
              folder.others > 0 && `${plural(folder.others, "file")} of another kind ${folder.others === 1 ? "is" : "are"} not shown. Redoubt reads ${folder.endings.join(", ")}.`,
              folder.left > 0 && `${plural(folder.left, "older file")} not looked at, because there are so many.`,
            ]
              .filter(Boolean)
              .join(" ")}
          </p>
        </>
      )}
    </div>
  );
}
