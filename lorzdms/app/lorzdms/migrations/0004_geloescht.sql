-- Gelöschte Dokumente: Merkliste der Quellen, damit z. B. Spam aus Gmail nicht erneut importiert wird.
CREATE TABLE deleted_documents (
    id INTEGER PRIMARY KEY,
    source_kind TEXT NOT NULL,
    source_ref TEXT NOT NULL,
    original_filename TEXT,
    sha256 TEXT,
    deleted_at TEXT NOT NULL,
    deleted_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    UNIQUE (source_kind, source_ref)
);
