import {
  createContext,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  Check,
  Copy,
  LoaderCircle,
  X,
  ArrowRight,
  AlertCircle,
  Link2,
} from "lucide-react";
export function Button({
  children,
  secondary = false,
  busy = false,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  secondary?: boolean;
  busy?: boolean;
}) {
  return (
    <button
      {...props}
      disabled={props.disabled || busy}
      className={`${secondary ? "button secondary" : "button"} ${props.className || ""}`}
    >
      {busy && <LoaderCircle size={15} className="spin" />}
      {children}
    </button>
  );
}
export function IconButton({
  label,
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button {...props} className="icon-button" aria-label={label} title={label}>
      {children}
    </button>
  );
}
export function ErrorState({
  message,
  retry,
}: {
  message: string;
  retry?: () => void;
}) {
  return (
    <div className="error-state" role="alert">
      <AlertCircle size={17} />
      <span>{message}</span>
      {retry && (
        <button className="text-button" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}
export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Link2 size={23} />
      </div>
      <h2>{title}</h2>
      <p>{description}</p>
      {action}
    </div>
  );
}
export function Skeleton() {
  return (
    <div className="skeleton-list" role="status" aria-label="Loading">
      {[1, 2, 3, 4].map((i) => (
        <div className="skeleton-row" key={i}>
          <i />
          <span />
        </div>
      ))}
    </div>
  );
}
export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      <div className="header-actions">{actions}</div>
    </header>
  );
}
export function Status({ state }: { state: string }) {
  return (
    <span className={`status status-${state}`}>
      <i />
      {state.replaceAll("_", " ").replace(/^./, (s) => s.toUpperCase())}
    </span>
  );
}
const ToastContext = createContext<(message: string) => void>(() => {});
export function ToastProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (!message) return;
    const id = setTimeout(() => setMessage(""), 3500);
    return () => clearTimeout(id);
  }, [message]);
  return (
    <ToastContext value={setMessage}>
      {children}
      {message && (
        <div className="toast" role="status">
          <Check size={16} />
          {message}
        </div>
      )}
    </ToastContext>
  );
}
export const useToast = () => useContext(ToastContext);
export function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  const toast = useToast();
  useEffect(() => {
    if (!copied) return;
    const id = setTimeout(() => setCopied(false), 1800);
    return () => clearTimeout(id);
  }, [copied]);
  return (
    <IconButton
      label={copied ? "Copied" : "Copy short URL"}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          setCopied(true);
          toast("Link copied to clipboard");
        } catch {
          toast("Clipboard unavailable. Select and copy the link.");
        }
      }}
    >
      {copied ? <Check size={16} /> : <Copy size={16} />}
    </IconButton>
  );
}
export function Dialog({
  title,
  description,
  onClose,
  children,
  panel = false,
}: {
  title: string;
  description?: string;
  onClose: () => void;
  children: ReactNode;
  panel?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const heading = useId();
  useEffect(() => {
    const previous = document.activeElement as HTMLElement;
    ref.current?.showModal();
    return () => {
      ref.current?.close();
      previous?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={panel ? "dialog panel" : "dialog"}
      aria-labelledby={heading}
      aria-modal="true"
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="dialog-header">
        <div>
          <h2 id={heading}>{title}</h2>
          {description && <p>{description}</p>}
        </div>
        <IconButton label="Close dialog" onClick={onClose}>
          <X size={18} />
        </IconButton>
      </div>
      {children}
    </dialog>
  );
}
export function LoadMore({
  hasMore,
  busy,
  onClick,
}: {
  hasMore: boolean;
  busy: boolean;
  onClick: () => void;
}) {
  return hasMore ? (
    <div className="pagination">
      <Button secondary busy={busy} onClick={onClick}>
        Load more <ArrowRight size={14} />
      </Button>
    </div>
  ) : null;
}
