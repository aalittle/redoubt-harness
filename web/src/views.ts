import type { Pack } from "./api";

/** The names of the views that every pack comes with. They stand in the address. */
export const REVIEW = "review";
export const FILES = "files";
export const STEPS = "steps";
const NOTES = "notes"; // in addresses from before rules and notes had one page
export const LIMITS = "limits";
export const TAUGHT = "taught";
export const MODEL = "model";
const LOOK = "look:"; // what the agent looks into comes after it
export const lookAt = (pick: string) => LOOK + pick;
/** What a view has the agent look into, or null for any other view. */
export const looksAt = (name: string | null) => (name?.startsWith(LOOK) ? name.slice(LOOK.length) : null);

export type View = {
  name: string | null; // null: the page that opens first
  title: string; // of its tab, where its place has several
  parts: string[]; // when it is only part of a screen: words of a `pick`, between dots
  within: string | null; // the view whose tab it is under, if it has none of its own
};
/** Where a person can be. The `five` stand first, or along the bottom of a phone. Review is there on a
 * phone too, where its number can be seen, and above Ask on a wide screen. */
export type Spot = { id: string; title: string; five: boolean; views: View[] };

const view = (name: string | null, title: string, parts: string[] = [], within: string | null = null): View => ({ name, title, parts, within });

/** Every place there is, in order, with what can be opened in each. A person who can only look has
 * nothing to review, and adds no file. */
export const spots = (pack: Pack, owner: boolean): Spot[] => {
  const tabs = (place: string) =>
    pack.tabs.filter((tab) => tab.place === place).map(({ screen, title, parts }) => view(screen, title, parts));
  const spot = (id: string, title: string, five: boolean, views: View[]): Spot => ({ id, title, five, views });
  const items = tabs("items");
  const app = pack.no_app === null;
  return [
    spot("overview", "Overview", true, pack.letter ? [view(null, "Overview")] : []),
    spot("items", items[0]?.title ?? "", true, items),
    spot("back", "Look back", true, tabs("back")),
    spot("plan", "Plan", true, tabs("plan")),
    // A pack that names no places: each of its screens is one.
    ...(pack.tabs.length > 0 ? [] : pack.screens.map(({ name, title }) => spot(name, title, true, [view(name, title)]))),
    spot(REVIEW, "Review", true, owner ? [view(REVIEW, "Review")] : []),
    spot("ask", "Ask", false, app ? [view(STEPS, "Ask")] : []),
    spot("files", pack.importer?.title ?? "", false, owner && pack.importer ? [view(FILES, pack.importer.title)] : []),
    spot("settings", "Settings", false, [
      ...pack.setup.map(({ name, title, within }) => view(name, title, [], within)),
      view(TAUGHT, app ? "Rules and notes" : "Notes"),
      view(MODEL, "Model"),
      view(LIMITS, "People and permissions"),
    ]),
  ].filter(({ views }) => views.length > 0);
};

/** What the browser's tab, a bookmark and the history call it. */
export const titleOf = (view: Pick<View, "title"> | null, app: string) => (view ? `${view.title} · ${app}` : app);

/** Whether a tab with only part of a screen is the one for this `pick`. */
export const within = (parts: string[], pick: string) => pick.split(".").some((word) => parts.includes(word));

/** The places that the row along the bottom of a phone has no room for, beside Review. They are behind
 * Menu there. Only an app that names no places can have so many. */
export const without = (all: Spot[]): Spot[] => all.filter(({ id, five }) => five && id !== REVIEW).slice(4);

/** The view to show for what the address says, which can be an old one or a wrong one, and the place
 * it is in. An address from someone who may do more still opens, and then it is in no place. */
export const viewOf = (pack: Pack, name: string | null, pick: string | null, owner: boolean): View & { place: string } => {
  // The server knows which there are, and says so if this is none.
  if (looksAt(name) && pack.inquirer) return { ...view(name, pack.inquirer.title), place: "" };
  if (name === NOTES) return viewOf(pack, TAUGHT, pick, owner);
  const find = (all: Spot[]) => {
    const named = all.flatMap(({ id, views }) => views.filter((one) => one.name === name).map((one) => ({ ...one, place: id })));
    return named.find(({ parts }) => pick !== null && within(parts, pick)) ?? named[0];
  };
  const mine = spots(pack, owner);
  const here = find(mine);
  if (here) return here;
  const other = find(spots(pack, true));
  if (other) return { ...other, place: "" };
  const [first] = mine as [Spot];
  return { ...(first.views[0] as View), place: first.id };
};
