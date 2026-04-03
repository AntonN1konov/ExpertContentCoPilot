import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { createRelease } from "../api/client";
import { Shell } from "../components/Shell";

export default function ReleaseNew() {
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const r = await createRelease(title.trim());
      navigate(`/releases/${r.id}`, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка");
    } finally {
      setLoading(false);
    }
  }

  return (
    <Shell title="Новый выпуск" subtitle="Задайте название — материалы добавите на следующем шаге.">
      <form onSubmit={onSubmit} className="max-w-lg space-y-4">
        <div>
          <label htmlFor="title" className="block text-sm text-ink-muted mb-1">
            Название
          </label>
          <input
            id="title"
            type="text"
            required
            placeholder="Например: Мастер-классы"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full rounded-lg border border-surface-muted bg-surface-card px-3 py-2 text-ink placeholder:text-ink-muted/40 focus:outline-none focus:ring-2 focus:ring-accent"
          />
        </div>
        {error ? <p className="text-sm text-red-400">{error}</p> : null}
        <div className="flex gap-3">
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
          >
            {loading ? "Создание…" : "Создать и открыть"}
          </button>
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="rounded-lg border border-surface-muted px-4 py-2.5 text-sm text-ink-muted hover:text-ink"
          >
            Отмена
          </button>
        </div>
      </form>
    </Shell>
  );
}
