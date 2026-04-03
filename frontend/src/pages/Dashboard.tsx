import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { listReleases, type Release } from "../api/client";
import { Shell } from "../components/Shell";

export default function Dashboard() {
  const [items, setItems] = useState<Release[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const r = await listReleases();
        if (!cancelled) setItems(r);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Ошибка загрузки");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <Shell
      title="Ваши выпуски"
      subtitle="Каждый выпуск — отдельный контекст для материалов и работы с ассистентом."
    >
      <div className="flex flex-wrap gap-3 mb-8">
        <Link
          to="/releases/new"
          className="inline-flex items-center rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white hover:bg-accent-hover transition-colors"
        >
          Создать новый выпуск
        </Link>
      </div>
      {loading ? <p className="text-ink-muted">Загрузка…</p> : null}
      {error ? <p className="text-red-400">{error}</p> : null}
      {!loading && !error && items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-surface-muted bg-surface-card/50 p-12 text-center">
          <p className="text-ink-muted mb-4">Пока нет выпусков. Создайте первый.</p>
          <Link to="/releases/new" className="text-accent font-medium hover:underline">
            Создать выпуск
          </Link>
        </div>
      ) : null}
      <ul className="space-y-3">
        {items.map((r) => (
          <li key={r.id}>
            <Link
              to={`/releases/${r.id}`}
              className="block rounded-xl border border-surface-muted bg-surface-card px-5 py-4 hover:border-accent/40 transition-colors"
            >
              <span className="font-medium text-ink">{r.title}</span>
              <span className="block text-xs text-ink-muted mt-1">
                Обновлён {new Date(r.updated_at).toLocaleString("ru-RU")}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Shell>
  );
}
