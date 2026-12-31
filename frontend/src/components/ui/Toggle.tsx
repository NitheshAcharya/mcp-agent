import { useId } from 'react';

export interface ToggleProps {
  id?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  description?: string;
  disabled?: boolean;
}

export function Toggle({
  id,
  checked,
  onChange,
  label,
  description,
  disabled = false,
}: ToggleProps) {
  const generatedId = useId();
  const toggleId = id ?? generatedId;

  return (
    <div className="ui-toggle-row">
      <div className="ui-toggle-text">
        <label className="ui-toggle-label" htmlFor={toggleId}>
          {label}
        </label>
        {description ? (
          <span className="ui-toggle-desc">{description}</span>
        ) : null}
      </div>
      <button
        id={toggleId}
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        className={['ui-switch', checked ? 'is-checked' : '']
          .filter(Boolean)
          .join(' ')}
        onClick={() => onChange(!checked)}
      >
        <span className="ui-switch-thumb" aria-hidden="true" />
      </button>
    </div>
  );
}
