import { createContext } from "react";

/** What a question in the chat is about. Only names go to the server, which reads the page again. */
export type Subject = {
  screen: string;
  pick: string | null;
  row: string | null; // null: the whole page
  label: string; // for the person
};

/** Puts a row of the page that is open into the chat. null: there is no chat to ask. */
export const AsksAbout = createContext<((row: { id: string; name: string }) => void) | null>(null);
