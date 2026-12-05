import {
  useId,
  useState,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";

interface FieldShell {
  label: string;
  hint?: ReactNode;
  error?: string | null;
  optional?: boolean;
  className?: string;
}

function Shell({
  id,
  label,
  hint,
  error,
  optional,
  className,
  children,
}: FieldShell & { id: string; children: ReactNode }) {
  return (
    <div className={["field", error && "field--invalid", className].filter(Boolean).join(" ")}>
      <label className="field__label" htmlFor={id}>
        {label}
        {optional && <span className="field__optional"> (optional)</span>}
      </label>
      {children}
      {hint && !error && (
        <p className="field__hint" id={`${id}-hint`}>
          {hint}
        </p>
      )}
      {error && (
        <p className="field__error" id={`${id}-err`} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

const describedBy = (id: string, hint: unknown, error: unknown) =>
  error ? `${id}-err` : hint ? `${id}-hint` : undefined;

export function TextField({
  label,
  hint,
  error,
  optional,
  className,
  suffix,
  ...rest
}: FieldShell & { suffix?: ReactNode } & Omit<InputHTMLAttributes<HTMLInputElement>, "className">) {
  const id = useId();
  const input = (
    <input
      id={id}
      className="field__control"
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy(id, hint, error)}
      {...rest}
    />
  );
  return (
    <Shell id={id} label={label} hint={hint} error={error} optional={optional} className={className}>
      {suffix ? (
        <div className="field__row">
          {input}
          <span className="field__suffix">{suffix}</span>
        </div>
      ) : (
        input
      )}
    </Shell>
  );
}

export function PasswordField({
  label,
  hint,
  error,
  className,
  ...rest
}: FieldShell & Omit<InputHTMLAttributes<HTMLInputElement>, "className" | "type">) {
  const id = useId();
  const [shown, setShown] = useState(false);
  return (
    <Shell id={id} label={label} hint={hint} error={error} className={className}>
      <div className="field__row">
        <input
          id={id}
          className="field__control"
          type={shown ? "text" : "password"}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(id, hint, error)}
          autoCapitalize="none"
          spellCheck={false}
          {...rest}
        />
        <button type="button" className="btn btn--sm" onClick={() => setShown((s) => !s)} aria-pressed={shown}>
          {shown ? "Hide" : "Show"}
        </button>
      </div>
    </Shell>
  );
}

export function SelectField({
  label,
  hint,
  error,
  optional,
  className,
  children,
  ...rest
}: FieldShell & Omit<SelectHTMLAttributes<HTMLSelectElement>, "className">) {
  const id = useId();
  return (
    <Shell id={id} label={label} hint={hint} error={error} optional={optional} className={className}>
      <select
        id={id}
        className="field__control"
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, hint, error)}
        {...rest}
      >
        {children}
      </select>
    </Shell>
  );
}

export function TextArea({
  label,
  hint,
  error,
  optional,
  className,
  ...rest
}: FieldShell & Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "className">) {
  const id = useId();
  return (
    <Shell id={id} label={label} hint={hint} error={error} optional={optional} className={className}>
      <textarea
        id={id}
        className="field__control"
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, hint, error)}
        {...rest}
      />
    </Shell>
  );
}

/** A radio group drawn as round buttons. Real radios underneath: arrow keys and screen readers work. */
export function Segmented<T extends string>({
  legend,
  value,
  onChange,
  options,
  name,
  hideLegend,
  error,
}: {
  legend: string;
  value: T | "";
  onChange: (value: T) => void;
  options: readonly { value: T; label: string }[];
  name?: string;
  hideLegend?: boolean;
  error?: string | null;
}) {
  const auto = useId();
  const group = name ?? auto;
  return (
    <fieldset style={{ border: 0, margin: 0, padding: 0, minWidth: 0 }} className={error ? "field field--invalid" : "field"}>
      <legend className={hideLegend ? "sr-only" : "field__label"} style={{ padding: 0, marginBottom: "0.45rem" }}>
        {legend}
      </legend>
      <div className="seg">
        {options.map((option) => (
          <label className="seg__item" key={option.value}>
            <input
              type="radio"
              name={group}
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
    </fieldset>
  );
}
