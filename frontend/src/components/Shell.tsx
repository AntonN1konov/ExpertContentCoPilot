import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export function Shell({
  title,
  subtitle,
  children,
  showNav = true,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
  showNav?: boolean;
}) {
  const { logout } = useAuth();
  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-surface-muted bg-surface-card/80 backdrop-blur-sm">
        <div className="max-w-5xl mx-auto px-4 py-4 flex items-center justify-between gap-4">
          <Link to="/" className="text-lg font-semibold text-ink tracking-tight">
            ExpertContentCoPilot
          </Link>
          {showNav ? (
            <div className="flex items-center gap-3">
              <Link
                to="/"
                className="text-sm text-ink-muted hover:text-ink transition-colors"
              >
                Выпуски
              </Link>
              <button
                type="button"
                onClick={() => logout()}
                className="text-sm text-ink-muted hover:text-ink transition-colors"
              >
                Выйти
              </button>
            </div>
          ) : null}
        </div>
      </header>
      <main className="flex-1 max-w-5xl w-full mx-auto px-4 py-10">
        <div className="mb-8">
          <h1 className="text-2xl font-semibold text-ink">{title}</h1>
          {subtitle ? <p className="mt-1 text-ink-muted text-sm">{subtitle}</p> : null}
        </div>
        {children}
      </main>
    </div>
  );
}

export function AuthCard({ children }: { children: ReactNode }) {
  return (
    <div className="max-w-md mx-auto rounded-2xl border border-surface-muted bg-surface-card p-8 shadow-xl shadow-black/20">
      {children}
    </div>
  );
}
