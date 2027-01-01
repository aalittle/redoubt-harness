// What the search in the bar finds. Nothing here is sent anywhere. No React here, so
// tests/test_lookup.py can run it as it is.

export type Hit = {
  name: string; // of the page, or what it does
  where: string; // the app and the place it is in
  kind: "page" | "do";
  app: string; // "" for what is in no app
  to: string; // its address in the app
  id: string;
};

/** Without accents and capitals, so that nobody has to type them. */
const plain = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Every word that was typed is somewhere in the name or the place. Names that start with it come
 * first, then names with a word that does. Otherwise the order stays: the open app's pages first. */
export function find(all: Hit[], typed: string): Hit[] {
  const wanted = plain(typed).trim();
  if (wanted === "") return all;
  const words = wanted.split(/\s+/);
  const rank = ({ name, where }: Hit) => {
    const [title, text] = [plain(name), plain(`${name} ${where}`)];
    if (!words.every((word) => text.includes(word))) return null;
    if (title.startsWith(wanted)) return 0;
    if (title.split(/[^\p{L}\p{N}]+/u).some((part) => part.startsWith(words[0] as string))) return 1;
    return words.every((word) => title.includes(word)) ? 2 : 3;
  };
  return all
    .map((hit) => ({ hit, at: rank(hit) }))
    .filter((one): one is { hit: Hit; at: number } => one.at !== null)
    .sort((one, other) => one.at - other.at)
    .map(({ hit }) => hit);
}

/** What a screen reader hears while typing. */
export const counted = (count: number) => (count === 0 ? "Nothing found." : count === 1 ? "1 found." : `${count} found.`);

/** Command K on a Mac, where Control K cuts the rest of a line, and Control K elsewhere. */
export const opens = (event: Pick<KeyboardEvent, "key" | "metaKey" | "ctrlKey" | "altKey" | "shiftKey">, mac: boolean) =>
  event.key.toLowerCase() === "k" && !event.altKey && !event.shiftKey && event.metaKey === mac && event.ctrlKey === !mac;
