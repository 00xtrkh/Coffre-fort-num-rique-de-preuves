import { useState } from "react";

const ICONES = {
  shield: (
    <>
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
      <path d="m9 12 2 2 4-4" />
    </>
  ),
  fingerprint: (
    <>
      <path d="M12 10a2 2 0 0 0-2 2c0 2 .5 3.5 1 5" />
      <path d="M12 6a6 6 0 0 0-6 6c0 1 .1 2 .4 3" />
      <path d="M12 2a10 10 0 0 0-10 10c0 1.5.3 3 .8 4.3" />
      <path d="M16 8a6 6 0 0 1 2 4.5c0 1.5-.2 3-.6 4.5" />
      <path d="M20 4a10 10 0 0 1 2 8c0 1.6-.2 3.1-.6 4.6" />
      <path d="M8 6a6 6 0 0 1 8 0" />
      <path d="M12 14v4" />
    </>
  ),
  scan: (
    <>
      <path d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2" />
      <path d="M9 9h.01M15 9h.01M9 15c.8.8 1.8 1.2 3 1.2s2.2-.4 3-1.2" />
    </>
  ),
  key: (
    <>
      <circle cx="7.5" cy="15.5" r="3.5" />
      <path d="m10 13 8.5-8.5M15 5l2 2M17 3l2 2" />
    </>
  ),
  check: <path d="m5 12 4 4L19 6" />,
  alert: (
    <>
      <path d="M12 3 2 21h20L12 3z" />
      <path d="M12 9v5M12 17h.01" />
    </>
  ),
  lock: (
    <>
      <rect x="4" y="10" width="16" height="10" rx="2" />
      <path d="M8 10V7a4 4 0 0 1 8 0v3" />
    </>
  ),
  activity: <path d="M3 12h4l3 8 4-16 3 8h4" />,
  copy: (
    <>
      <rect x="9" y="9" width="11" height="11" rx="2" />
      <path d="M5 15V5a2 2 0 0 1 2-2h10" />
    </>
  ),
  user: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c0-4 4-6 8-6s8 2 8 6" />
    </>
  ),
  refresh: (
    <>
      <path d="M21 12a9 9 0 1 1-3-6.7" />
      <path d="M21 3v6h-6" />
    </>
  ),
  chevron: <path d="m9 18 6-6-6-6" />,
  download: (
    <>
      <path d="M12 3v12" />
      <path d="m7 10 5 5 5-5" />
      <path d="M5 21h14" />
    </>
  ),
  upload: (
    <>
      <path d="M12 21V9" />
      <path d="m7 14 5-5 5 5" />
      <path d="M5 3h14" />
    </>
  ),
  logout: (
    <>
      <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
      <path d="m16 17 5-5-5-5" />
      <path d="M21 12H9" />
    </>
  ),
};

export function Icon({ name, size = 18, className = "" }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      {ICONES[name] || ICONES.shield}
    </svg>
  );
}

export function Badge({ tone = "neutral", children }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function Alert({ tone = "danger", title, children }) {
  return (
    <div className={`alert alert-${tone}`} role="alert">
      <Icon name={tone === "success" ? "check" : "alert"} size={18} />
      <div>
        {title && <strong>{title}</strong>}
        {children && <div>{children}</div>}
      </div>
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <header className="page-head">
      <div className="page-head-copy">
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-sub">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Card({ title, subtitle, icon, actions, children, className = "" }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          <div className="card-title">
            {icon && (
              <span className="card-icon">
                <Icon name={icon} />
              </span>
            )}
            <div>
              {title && <h2>{title}</h2>}
              {subtitle && <p>{subtitle}</p>}
            </div>
          </div>
          {actions && <div className="card-actions">{actions}</div>}
        </header>
      )}
      <div className="card-body">{children}</div>
    </section>
  );
}

export function Button({
  variant = "primary",
  size = "md",
  icon,
  children,
  ...props
}) {
  return (
    <button type="button" className={`btn btn-${variant} btn-${size}`} {...props}>
      {icon && <Icon name={icon} size={17} />}
      {children}
    </button>
  );
}

export function Field({ label, hint, htmlFor, action, children }) {
  return (
    <div className="field">
      {(label || action) && (
        <div className="field-head">
          {label ? <label htmlFor={htmlFor}>{label}</label> : <span />}
          {action}
        </div>
      )}
      {children}
      {hint && <p className="field-hint">{hint}</p>}
    </div>
  );
}

export function Help({ title = "Aide et sécurité", children }) {
  return (
    <details className="details help">
      <summary>{title}</summary>
      <div className="help-body">{children}</div>
    </details>
  );
}

export function Stepper({ steps, current }) {
  return (
    <ol className="stepper">
      {steps.map((etape, index) => {
        const etat =
          index < current ? "done" : index === current ? "active" : "todo";
        return (
          <li key={etape} className={`step step-${etat}`}>
            <span className="step-bullet">
              {etat === "done" ? <Icon name="check" size={15} /> : index + 1}
            </span>
            <span className="step-label">{etape}</span>
          </li>
        );
      })}
    </ol>
  );
}

export function CopyButton({ value, label = "Copier" }) {
  const [copie, setCopie] = useState(false);

  async function copier() {
    try {
      await navigator.clipboard.writeText(value || "");
      setCopie(true);
      setTimeout(() => setCopie(false), 1500);
    } catch {
      setCopie(false);
    }
  }

  return (
    <button type="button" className="btn btn-ghost btn-sm" onClick={copier}>
      <Icon name={copie ? "check" : "copy"} size={15} />
      {copie ? "Copié" : label}
    </button>
  );
}

export function IconLink({ href, children, download }) {
  return (
    <a className="icon-link" href={href} download={download}>
      <Icon name="download" size={15} />
      {children}
    </a>
  );
}
