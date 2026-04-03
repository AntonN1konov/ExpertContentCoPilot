import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { forgotPassword } from "../api/client";
import { AuthCard } from "../components/Shell";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [resetToken, setResetToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setMessage(null);
    setResetToken(null);
    try {
      const r = await forgotPassword(email.trim());
      setMessage(r.message);
      setResetToken(r.reset_token);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Ошибка");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col items-center justify-center px-4 py-12">
      <Link to="/" className="mb-8 text-xl font-semibold text-ink">
        ExpertContentCoPilot
      </Link>
      <AuthCard>
        <h1 className="text-xl font-semibold text-ink mb-2">Восстановление пароля</h1>
        <p className="text-sm text-ink-muted mb-6">
          Укажите email. В демо-режиме токен сброса показывается на этой странице (в продакшене пришёл бы письмом).
        </p>
        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label htmlFor="email" className="block text-sm text-ink-muted mb-1">
              Email
            </label>
            <input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-lg border border-surface-muted bg-surface px-3 py-2 text-ink focus:outline-none focus:ring-2 focus:ring-accent"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-accent py-2.5 font-medium text-white hover:bg-accent-hover disabled:opacity-50 transition-colors"
          >
            {loading ? "Отправка…" : "Отправить"}
          </button>
        </form>
        {message ? (
          <div className="mt-6 rounded-lg border border-surface-muted bg-surface p-3 text-sm text-ink-muted">
            {message}
          </div>
        ) : null}
        {resetToken ? (
          <div className="mt-4 rounded-lg border border-accent/30 bg-accent/10 p-3 text-sm break-all">
            <p className="text-ink-muted mb-1">Токен для сброса (демо):</p>
            <code className="text-ink text-xs">{resetToken}</code>
            <p className="mt-3">
              <Link
                to={`/reset-password?token=${encodeURIComponent(resetToken)}`}
                className="text-accent hover:underline"
              >
                Перейти к новому паролю
              </Link>
            </p>
          </div>
        ) : null}
        <p className="mt-6 text-center text-sm text-ink-muted">
          <Link to="/login" className="text-accent hover:underline">
            Назад ко входу
          </Link>
        </p>
      </AuthCard>
    </div>
  );
}
