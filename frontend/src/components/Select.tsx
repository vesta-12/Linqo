import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Check, ChevronDown } from "lucide-react";
export type SelectOption = {
  value: string;
  label: string;
  description?: string;
};

/** A single-select listbox: focus stays on the combobox; arrows/typeahead move its active option. */
export default function Select({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: SelectOption[];
  onChange: (value: string) => void;
}) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const search = useRef({ text: "", at: 0 });
  const selected =
    options.find((option) => option.value === value) ?? options[0];
  const selectedIndex = Math.max(
    0,
    options.findIndex((option) => option.value === value),
  );
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  useEffect(() => {
    if (open)
      document
        .getElementById(`${id}-option-${active}`)
        ?.scrollIntoView?.({ block: "nearest" });
  }, [open, active, id]);
  function choose(index: number) {
    if (!options[index]) return;
    onChange(options[index].value);
    setOpen(false);
    button.current?.focus();
  }
  function key(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === "Tab") {
      setOpen(false);
      return;
    }
    if (event.key === "Escape") {
      if (open) {
        event.preventDefault();
        event.stopPropagation();
        setOpen(false);
      }
      return;
    }
    if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      if (!open) {
        setOpen(true);
        setActive(event.key === "End" ? options.length - 1 : selectedIndex);
        return;
      }
      setActive((index) =>
        event.key === "Home"
          ? 0
          : event.key === "End"
            ? options.length - 1
            : (index + (event.key === "ArrowDown" ? 1 : -1) + options.length) %
              options.length,
      );
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (open) choose(active);
      else {
        setActive(selectedIndex);
        setOpen(true);
      }
      return;
    }
    if (
      event.key.length === 1 &&
      !event.ctrlKey &&
      !event.metaKey &&
      !event.altKey
    ) {
      const now = Date.now();
      const text =
        (now - search.current.at < 700 ? search.current.text : "") +
        event.key.toLowerCase();
      search.current = { text, at: now };
      const found = options.findIndex(
        (option) =>
          option.label.toLowerCase().startsWith(text) ||
          option.description?.toLowerCase().startsWith(text),
      );
      if (found >= 0) {
        event.preventDefault();
        setActive(found);
        setOpen(true);
      }
    }
  }
  return (
    <div className="custom-select" ref={root}>
      <span id={`${id}-label`} className="field-label">
        {label}
      </span>
      <button
        type="button"
        ref={button}
        role="combobox"
        aria-label={label}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-activedescendant={open ? `${id}-option-${active}` : undefined}
        className="select-trigger"
        onKeyDown={key}
        onBlur={(event) => {
          if (!root.current?.contains(event.relatedTarget)) setOpen(false);
        }}
        onClick={() => {
          setActive(selectedIndex);
          setOpen((state) => !state);
        }}
      >
        <span className="select-value">
          <span>{selected?.label || "Select a link"}</span>
          {selected?.description && (
            <span className="select-description">{selected.description}</span>
          )}
        </span>
        <ChevronDown size={14} className={open ? "chevron-open" : ""} />
      </button>
      {open && (
        <div
          role="listbox"
          id={`${id}-list`}
          aria-labelledby={`${id}-label`}
          className="select-menu"
        >
          {options.map((option, index) => (
            <div
              role="option"
              id={`${id}-option-${index}`}
              key={option.value}
              aria-selected={value === option.value}
              className={`select-option ${index === active ? "is-active" : ""}`}
              onMouseEnter={() => setActive(index)}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(index)}
            >
              <span>
                <strong>{option.label}</strong>
                {option.description && <small>{option.description}</small>}
              </span>
              {value === option.value && <Check size={14} />}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
