import { useEffect, useRef, useState, type KeyboardEvent } from "react";

/** A menu that opens under its button. A press or the keyboard somewhere else closes it, and so does
 * Escape, which goes back to the button. `box` is for what holds both. */
export function useMenu<Box extends HTMLElement>() {
  const [open, setOpen] = useState(false);
  const box = useRef<Box>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
    };
  }, [open]);
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Escape" || !open) return;
    setOpen(false);
    box.current?.querySelector<HTMLElement>('button[aria-controls][aria-expanded="true"]')?.focus();
  };
  return { open, setOpen, box, onKeyDown };
}
