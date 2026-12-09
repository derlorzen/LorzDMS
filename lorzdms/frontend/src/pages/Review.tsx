import { useEffect, useRef, useState } from "react";
import { api, Doc, Me } from "../api";
import { t } from "../i18n";
import DocDetail, { DELETABLE } from "../components/DocDetail";
import { ErrorBox, Notice, StateBadge, useAction, useApi } from "../ui";

type BatchResult = { results: { id: number; ok: boolean; error?: string }[] };

export default function Review({ id, go, me }: { id?: number; go: (to: string) => void; me: Me }) {
  const list = useApi<{ total: number; items: Doc[] }>("documents?state=needs_review,observed&limit=200");
  const [selected, setSelected] = useState<number[]>([]);
  const act = useAction();
  const items = list.data?.items ?? [];
  const current = id ?? items[0]?.id;
  const canEdit = me.role === "admin" || me.role === "editor";

  // Auswahl auf noch vorhandene Dokumente beschränken (nach Neuladen/Löschen)
  useEffect(() => {
    const ids = new Set(items.map((d) => d.id));
    setSelected((s) => (s.every((x) => ids.has(x)) ? s : s.filter((x) => ids.has(x))));
  }, [list.data]);

  // Neu analysierte Dokumente sind kurz nicht in der Liste: nachladen, bis sie zurück sind (max. 5 Minuten)
  const [pending, setPending] = useState<{ ids: number[]; since: number }>({ ids: [], since: 0 });
  useEffect(() => {
    const back = new Set(items.map((d) => d.id));
    setPending((p) => (p.ids.some((x) => back.has(x)) ? { ...p, ids: p.ids.filter((x) => !back.has(x)) } : p));
  }, [list.data]);
  useEffect(() => {
    if (!pending.ids.length) return;
    const timer = window.setInterval(() => {
      if (Date.now() - pending.since > 5 * 60 * 1000) setPending({ ids: [], since: 0 });
      else list.reload();
    }, 5000);
    return () => window.clearInterval(timer);
  }, [pending, list.reload]);

  const approvable = selected.filter((x) => items.find((d) => d.id === x)?.target_folder_drive_id);
  const deletable = selected.filter((x) => DELETABLE.includes(items.find((d) => d.id === x)?.state ?? ""));
  const allSelected = items.length > 0 && selected.length === items.length;
  const someSelected = selected.length > 0 && !allSelected;
  const allBox = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (allBox.current) allBox.current.indeterminate = someSelected;
  }, [someSelected]);

  const report = (r: BatchResult, verb: string) => {
    const failed = r.results.filter((x) => !x.ok);
    setSelected([]);
    list.reload();
    if (failed.length) act.setError(`${failed.length} nicht ${verb}: ${failed[0].error}`);
  };
  const approveBatch = () =>
    act.run(async () => report(await api.send<BatchResult>("POST", "documents/approve-batch", { ids: approvable }), "freigegeben"));
  const reprocessBatch = () =>
    act.run(async () => {
      const r = await api.send<BatchResult>("POST", "documents/reprocess-batch", { ids: selected });
      setPending({ ids: r.results.filter((x) => x.ok).map((x) => x.id), since: Date.now() });
      report(r, "neu analysiert");
    });
  const deleteBatch = () => {
    const n = deletable.length;
    if (!window.confirm(`${n === 1 ? "1 Dokument" : `${n} Dokumente`} wirklich löschen?\n\n` +
      "Sie werden aus LorzDMS entfernt und beim nächsten Abgleich nicht erneut importiert. " +
      "Die Quellen (z. B. Gmail-Nachrichten) bleiben unverändert. Das lässt sich nicht rückgängig machen.")) return;
    act.run(async () => {
      const r = await api.send<BatchResult>("POST", "documents/delete-batch", { ids: deletable });
      if (current && r.results.some((x) => x.ok && x.id === current)) go("review");
      report(r, "gelöscht");
    });
  };

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="h1">{t("review")} <span className="muted text-sm font-normal">({list.data?.total ?? 0})</span></h1>
        {canEdit && selected.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {approvable.length > 0 && (
              <button className="btn btn-primary" disabled={act.busy} onClick={approveBatch}>{approvable.length} Vorschläge bestätigen</button>
            )}
            <button className="btn" disabled={act.busy} onClick={reprocessBatch}>{selected.length} {t("reanalyze").toLowerCase()}</button>
            {deletable.length > 0 && (
              <button className="btn btn-danger" disabled={act.busy} onClick={deleteBatch}>{deletable.length} löschen</button>
            )}
          </div>
        )}
      </div>
      <ErrorBox error={list.error || act.error} />
      {pending.ids.length > 0 && <Notice>{pending.ids.length} Dokument(e) werden neu analysiert und erscheinen danach wieder in der Liste …</Notice>}
      {items.length === 0 ? (
        <Notice tone="ok">Keine Dokumente zur Prüfung.</Notice>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[18rem_1fr]">
          <div className="panel flex max-h-[80vh] flex-col overflow-hidden text-sm">
            {canEdit && (
              <label className="flex cursor-pointer items-center gap-2 border-b border-slate-200 px-3 py-2 dark:border-slate-800">
                <input ref={allBox} type="checkbox" checked={allSelected}
                  onChange={(e) => setSelected(e.target.checked ? items.map((d) => d.id) : [])} />
                <span>Alle markieren</span>
                {selected.length > 0 && <span className="muted ml-auto text-xs">{selected.length} von {items.length}</span>}
              </label>
            )}
            <ul className="divide-y divide-slate-100 overflow-auto dark:divide-slate-800">
              {items.map((d) => (
                <li key={d.id} className={`flex items-start gap-2 px-3 py-2 ${d.id === current ? "bg-brand-50 dark:bg-brand-700/20" : ""}`}>
                  {canEdit && (
                    <input type="checkbox" className="mt-1" aria-label="auswählen" checked={selected.includes(d.id)}
                      onChange={(e) => setSelected(e.target.checked ? [...selected, d.id] : selected.filter((x) => x !== d.id))} />
                  )}
                  <button className="min-w-0 flex-1 text-left" onClick={() => go(`review/${d.id}`)}>
                    <div className="truncate">{d.target_name ?? d.original_filename}</div>
                    <div className="flex items-center gap-2 text-xs muted">
                      <StateBadge state={d.state} />
                      {d.confidence != null && <span>{Math.round(d.confidence * 100)} %</span>}
                      <span className="truncate">{d.target_folder_path ?? "kein Ordner"}</span>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          </div>
          {current && <DocDetail key={current} id={current} me={me} onDone={list.reload} onDeleted={() => go("review")} />}
        </div>
      )}
    </>
  );
}
