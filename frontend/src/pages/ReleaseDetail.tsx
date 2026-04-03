import { FormEvent, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  addFile,
  addLink,
  addNote,
  aiChat,
  aiHistory,
  deleteMaterial,
  downloadMaterialFile,
  getRelease,
  listMaterials,
  type AIHistoryItem,
  type Material,
  type Release,
} from "../api/client";
import { Shell } from "../components/Shell";

export default function ReleaseDetail() {
  const { id } = useParams<{ id: string }>();
  const [release, setRelease] = useState<Release | null>(null);
  const [materials, setMaterials] = useState<Material[]>([]);
  const [history, setHistory] = useState<AIHistoryItem[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [linkUrl, setLinkUrl] = useState("");
  const [noteText, setNoteText] = useState("");
  const [aiPrompt, setAiPrompt] = useState("");
  const [includeMaterials, setIncludeMaterials] = useState(true);
  const [aiReply, setAiReply] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    (async () => {
      try {
        const [rel, mats, hist] = await Promise.all([
          getRelease(id),
          listMaterials(id),
          aiHistory(id),
        ]);
        if (!cancelled) {
          setRelease(rel);
          setMaterials(mats);
          setHistory(hist);
        }
      } catch (e) {
        if (!cancelled) setLoadError(e instanceof Error ? e.message : "Ошибка");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [id]);

  async function refreshMaterials() {
    if (!id) return;
    const mats = await listMaterials(id);
    setMaterials(mats);
  }

  async function refreshHistory() {
    if (!id) return;
    const hist = await aiHistory(id);
    setHistory(hist);
  }

  async function onAddLink(e: FormEvent) {
    e.preventDefault();
    if (!id) return;
    setBusy(true);
    try {
      await addLink(id, linkUrl.trim());
      setLinkUrl("");
      await refreshMaterials();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Ошибка");
    } finally {
      setBusy(false);
    }
  }

  async function onAddNote(e: FormEvent) {
    e.preventDefault();
    if (!id) return;
    setBusy(true);
    try {
      await addNote(id, noteText);
      setNoteText("");
      await refreshMaterials();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Ошибка");
    } finally {
      setBusy(false);
    }
  }

  async function onAddFile(e: FormEvent) {
    e.preventDefault();
    if (!id) return;
    const input = (e.target as HTMLFormElement).elements.namedItem("file") as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      await addFile(id, file);
      input.value = "";
      await refreshMaterials();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Ошибка");
    } finally {
      setBusy(false);
    }
  }

  async function onDeleteMaterial(m: Material) {
    if (!id) return;
    if (!confirm("Удалить материал?")) return;
    setBusy(true);
    try {
      await deleteMaterial(id, m.id);
      await refreshMaterials();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Ошибка");
    } finally {
      setBusy(false);
    }
  }

  async function onAiSubmit(e: FormEvent) {
    e.preventDefault();
    if (!id) return;
    setBusy(true);
    setAiReply(null);
    try {
      const r = await aiChat(id, aiPrompt, includeMaterials);
      setAiReply(r.response);
      await refreshHistory();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Ошибка");
    } finally {
      setBusy(false);
    }
  }

  if (!id) return null;
  if (loadError) {
    return (
      <Shell title="Ошибка" showNav>
        <p className="text-red-400">{loadError}</p>
        <Link to="/" className="text-accent mt-4 inline-block">
          На главную
        </Link>
      </Shell>
    );
  }
  if (!release) {
    return (
      <Shell title="Загрузка…" showNav>
        <p className="text-ink-muted">Загрузка выпуска…</p>
      </Shell>
    );
  }

  return (
    <Shell title={release.title} subtitle="Материалы выпуска и демо-режим ассистента." showNav>
      <div className="mb-6">
        <Link to="/" className="text-sm text-accent hover:underline">
          Все выпуски
        </Link>
      </div>

      <section className="mb-12">
        <h2 className="text-lg font-medium text-ink mb-4">Материалы</h2>
        <div className="grid gap-6 md:grid-cols-3">
          <form onSubmit={onAddLink} className="rounded-xl border border-surface-muted bg-surface-card p-4 space-y-3">
            <h3 className="text-sm font-medium text-ink">Ссылка</h3>
            <input
              type="url"
              required
              placeholder="https://…"
              value={linkUrl}
              onChange={(e) => setLinkUrl(e.target.value)}
              className="w-full rounded-lg border border-surface-muted bg-surface px-3 py-2 text-sm text-ink"
            />
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-lg bg-surface-muted py-2 text-sm font-medium text-ink hover:bg-surface-muted/80"
            >
              Добавить ссылку
            </button>
          </form>
          <form onSubmit={onAddNote} className="rounded-xl border border-surface-muted bg-surface-card p-4 space-y-3">
            <h3 className="text-sm font-medium text-ink">Заметка</h3>
            <textarea
              required
              rows={4}
              placeholder="Текст заметки…"
              value={noteText}
              onChange={(e) => setNoteText(e.target.value)}
              className="w-full rounded-lg border border-surface-muted bg-surface px-3 py-2 text-sm text-ink resize-y min-h-[100px]"
            />
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-lg bg-surface-muted py-2 text-sm font-medium text-ink hover:bg-surface-muted/80"
            >
              Сохранить заметку
            </button>
          </form>
          <form onSubmit={onAddFile} className="rounded-xl border border-surface-muted bg-surface-card p-4 space-y-3">
            <h3 className="text-sm font-medium text-ink">Файл</h3>
            <input name="file" type="file" className="text-sm text-ink-muted file:mr-2 file:rounded file:border-0 file:bg-surface-muted file:px-2 file:py-1" />
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-lg bg-surface-muted py-2 text-sm font-medium text-ink hover:bg-surface-muted/80"
            >
              Загрузить
            </button>
            <p className="text-xs text-ink-muted">PDF, DOCX и др., до 25 МБ.</p>
          </form>
        </div>

        <ul className="mt-6 space-y-2">
          {materials.length === 0 ? (
            <li className="text-ink-muted text-sm">Пока нет материалов.</li>
          ) : null}
          {materials.map((m) => (
            <li
              key={m.id}
              className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-surface-muted bg-surface px-4 py-3 text-sm"
            >
              <div>
                <span className="text-xs uppercase tracking-wide text-ink-muted">{m.type}</span>
                {m.type === "link" && m.link_url ? (
                  <a href={m.link_url} target="_blank" rel="noreferrer" className="block text-accent hover:underline break-all">
                    {m.link_url}
                  </a>
                ) : null}
                {m.type === "note" && m.note_text ? (
                  <p className="text-ink whitespace-pre-wrap mt-1">{m.note_text}</p>
                ) : null}
                {m.type === "file" && m.file_original_name ? (
                  <div className="mt-1 flex items-center gap-2">
                    <span className="text-ink">{m.file_original_name}</span>
                    <button
                      type="button"
                      onClick={() => downloadMaterialFile(id, m.id, m.file_original_name ?? "file")}
                      className="text-accent hover:underline"
                    >
                      Скачать
                    </button>
                  </div>
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => onDeleteMaterial(m)}
                className="text-xs text-ink-muted hover:text-red-400"
              >
                Удалить
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className="border-t border-surface-muted pt-10">
        <h2 className="text-lg font-medium text-ink mb-2">Ассистент (демо)</h2>
        <p className="text-sm text-ink-muted mb-6">
          Запросы и ответы сохраняются. Реальный вызов GPT можно подключить на бэкенде позже.
        </p>
        <form onSubmit={onAiSubmit} className="max-w-2xl space-y-4">
          <textarea
            required
            rows={3}
            placeholder="Например: набросай структуру поста про акцию"
            value={aiPrompt}
            onChange={(e) => setAiPrompt(e.target.value)}
            className="w-full rounded-lg border border-surface-muted bg-surface-card px-3 py-2 text-ink"
          />
          <label className="flex items-center gap-2 text-sm text-ink-muted cursor-pointer">
            <input
              type="checkbox"
              checked={includeMaterials}
              onChange={(e) => setIncludeMaterials(e.target.checked)}
              className="rounded border-surface-muted"
            />
            Учитывать материалы выпуска в контексте
          </label>
          <button
            type="submit"
            disabled={busy}
            className="rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
          >
            Отправить
          </button>
        </form>
        {aiReply ? (
          <div className="mt-6 max-w-2xl rounded-xl border border-surface-muted bg-surface-card p-4">
            <p className="text-xs text-ink-muted mb-2">Ответ</p>
            <pre className="text-sm text-ink whitespace-pre-wrap font-sans">{aiReply}</pre>
          </div>
        ) : null}

        <div className="mt-10">
          <h3 className="text-sm font-medium text-ink mb-3">История запросов</h3>
          {history.length === 0 ? (
            <p className="text-sm text-ink-muted">Пока пусто.</p>
          ) : (
            <ul className="space-y-4 max-w-2xl">
              {history.map((h) => (
                <li key={h.id} className="rounded-lg border border-surface-muted bg-surface p-4 text-sm">
                  <p className="text-xs text-ink-muted mb-1">
                    {new Date(h.created_at).toLocaleString("ru-RU")}
                    {h.materials_context_included ? " · с материалами" : ""}
                  </p>
                  <p className="text-ink font-medium mb-2">{h.prompt}</p>
                  <pre className="text-ink-muted whitespace-pre-wrap font-sans text-xs">{h.response}</pre>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </Shell>
  );
}
