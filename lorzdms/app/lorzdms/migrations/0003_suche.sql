-- Natürlichsprachige Suche: Suchindex um Personen, Stichworte, Zusammenfassung und Tags erweitern.
-- Spaltenreihenfolge ist für die bm25-Gewichte relevant (siehe search/query.py).
DROP TABLE IF EXISTS documents_fts;

CREATE VIRTUAL TABLE documents_fts USING fts5(
    title, filename, sender, document_type, persons, keywords, summary, body,
    tokenize = 'unicode61 remove_diacritics 2'
);

INSERT INTO documents_fts(rowid, title, filename, sender, document_type, persons, keywords, summary, body)
SELECT d.id,
       COALESCE(d.title, ''),
       d.original_filename || ' ' || COALESCE(d.target_name, ''),
       COALESCE(d.sender, ''),
       COALESCE(d.document_type, ''),
       CASE WHEN json_valid(d.metadata) THEN
         COALESCE(json_extract(d.metadata, '$.recipient'), '') || ' ' ||
         COALESCE((SELECT group_concat(value, ' ') FROM json_each(json_extract(d.metadata, '$.persons'))), '')
       ELSE '' END,
       CASE WHEN json_valid(d.tags) THEN COALESCE((SELECT group_concat(value, ' ') FROM json_each(d.tags)), '') ELSE '' END,
       CASE WHEN json_valid(d.metadata) THEN COALESCE(json_extract(d.metadata, '$.summary'), '') ELSE '' END,
       COALESCE(t.text, '')
FROM documents d LEFT JOIN document_text t ON t.document_id = d.id
WHERE t.document_id IS NOT NULL OR d.title IS NOT NULL;
