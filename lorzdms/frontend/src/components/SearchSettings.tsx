import { useEffect, useState } from "react";
import { api, SearchSettings as S } from "../api";
import { t } from "../i18n";
import { ErrorBox, Field, Notice, Section, useAction, useApi } from "../ui";

type Row = { name: string; aliases: string };

export default function SearchSettings() {
  const s = useApi<S>("search/settings");
  const act = useAction();
  const [rows, setRows] = useState<Row[]>([]);
  const [cfg, setCfg] = useState({ enabled: false, base_url: "", model: "", api_key: "" });
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => {
    if (!s.data) return;
    setRows(s.data.household_members.map((m) => ({ name: m.name, aliases: m.aliases.join(", ") })));
    setCfg({ enabled: s.data.enabled, base_url: s.data.base_url, model: s.data.model, api_key: "" });
  }, [s.data]);
  if (!s.data) return <ErrorBox error={s.error} />;
  const d = s.data;
  const save = () => act.run(async () => {
    const household_members = rows.filter((r) => r.name.trim()).map((r) => ({
      name: r.name.trim(), aliases: r.aliases.split(",").map((a) => a.trim()).filter(Boolean),
    }));
    await api.send("PUT", "search/settings", { ...cfg, api_key: cfg.api_key || null, household_members });
    setMsg("Sucheinstellungen gespeichert");
    s.reload();
  });
  const test = () => act.run(async () => {
    const r = await api.send<{ ok: boolean; model: string; seconds: number }>("POST", "search/test");
    setMsg(r.ok ? `KI-Suche erreichbar (${r.model}, ${r.seconds} s)` : "KI antwortet, aber nicht wie erwartet");
  });
  const enrich = (limit: number) => act.run(async () => {
    const r = await api.send<{ queued: number }>("POST", "search/enrich", { limit, only_missing: true, use_ai: true });
    setMsg(`${r.queued} Dokumente zur Verschlagwortung eingereiht`);
    s.reload();
  });
  const missing = d.documents_with_text - d.documents_enriched;
  return (
    <Section title="Suche in natürlicher Sprache" actions={<button className="btn btn-primary" onClick={save} disabled={act.busy}>{t("save")}</button>}>
      <div className="space-y-3">
        <ErrorBox error={act.error} />
        {msg && <Notice tone="ok">{msg}</Notice>}
        <div>
          <div className="h2">Familienmitglieder</div>
          <p className="text-xs muted">Dokumente werden diesen Personen zugeordnet („von Anton“). Weitere Schreibweisen mit Komma trennen, auch frühere Nachnamen.</p>
          <div className="mt-2 space-y-2">
            {rows.map((r, i) => (
              <div key={i} className="flex gap-2">
                <input className="input w-32 shrink-0" placeholder="Name" aria-label="Name" value={r.name}
                  onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
                <input className="input" placeholder="Vorname Nachname, Vorname Geburtsname" aria-label="Schreibweisen" value={r.aliases}
                  onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, aliases: e.target.value } : x)))} />
                <button className="btn" aria-label={`${r.name || "Eintrag"} entfernen`} onClick={() => setRows(rows.filter((_, j) => j !== i))}>×</button>
              </div>
            ))}
            <button className="btn" onClick={() => setRows([...rows, { name: "", aliases: "" }])}>+ Person</button>
          </div>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={cfg.enabled} onChange={(e) => setCfg({ ...cfg, enabled: e.target.checked })} />
          KI für Suche und Stichworte nutzen (OpenAI-kompatibel, Standard NVIDIA)
        </label>
        {cfg.enabled && <>
          <Field label="Basis-URL"><input className="input" autoComplete="off" spellCheck={false} value={cfg.base_url} onChange={(e) => setCfg({ ...cfg, base_url: e.target.value })} /></Field>
          <Field label="Modell"><input className="input" autoComplete="off" spellCheck={false} value={cfg.model} onChange={(e) => setCfg({ ...cfg, model: e.target.value })} /></Field>
          <Field label={`API-Key${d.has_own_key ? " (gespeichert – leer lassen zum Beibehalten)" : " (leer: NVIDIA-OCR-Key wird mitgenutzt)"}`}>
            <input className="input" type="password" name="lorzdms-search-key" autoComplete="new-password" data-1p-ignore data-lpignore="true" value={cfg.api_key} onChange={(e) => setCfg({ ...cfg, api_key: e.target.value })} />
          </Field>
        </>}
        <div className={`text-sm ${d.ai_available ? "text-emerald-700 dark:text-emerald-400" : "muted"}`}>
          {d.ai_available ? "KI-Suche aktiv." : `KI-Suche inaktiv: ${d.ai_reason ?? "–"}. Die Suche nutzt dann eine einfache Übersetzung ohne KI.`}
          {d.ai_available && <button className="btn ml-2" onClick={test} disabled={act.busy}>Verbindung testen</button>}
        </div>
        <p className="text-xs muted">Beim Import gehen Textauszüge (max. 8.000 Zeichen) an den Dienst, um Untertyp, Stichworte und Kurzzusammenfassung zu ermitteln. Bei der Suche geht nur die Frage samt Namens-, Typ- und Tag-Liste hinaus. Externe KI muss unter „Verarbeitung“ freigegeben sein.</p>
        <div className="border-t border-slate-200 pt-3 dark:border-slate-800">
          <div className="h2">Bestand verschlagworten</div>
          <p className="text-sm">{d.documents_enriched} von {d.documents_with_text} Dokumenten sind per KI verschlagwortet{d.enrich_jobs_open ? `, ${d.enrich_jobs_open} in Arbeit` : ""}.</p>
          <p className="text-xs muted">Text liegt schon vor, es wird nichts neu gescannt. Erst eine Testmenge prüfen, dann den Rest.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button className="btn" disabled={act.busy || missing <= 0} onClick={() => enrich(25)}>Testmenge (25)</button>
            <button className="btn" disabled={act.busy || missing <= 0} onClick={() => enrich(5000)}>Alle fehlenden ({Math.max(missing, 0)})</button>
            <button className="btn" onClick={() => s.reload()}>Aktualisieren</button>
          </div>
        </div>
      </div>
    </Section>
  );
}
