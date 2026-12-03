# Changelog

## 0.3.2 – 2026-12-03

- **Prüfung: „Erneut analysieren“ für markierte Dokumente** (neben „bestätigen“ und „löschen“). Die Dokumente verschwinden kurz aus der Liste und kommen nach der Analyse mit neuem Vorschlag zurück. Einzeln geht das weiter über den Knopf in der Detailansicht.

## 0.3.1 – 2026-12-03

- **Prüfung: „Alle markieren“** über der Liste (mit Zwischenstand, wenn nur ein Teil markiert ist). Markieren geht jetzt auch bei Dokumenten ohne Ordnervorschlag; „Vorschläge bestätigen“ zählt nur die freigebbaren.
- **Löschen** einzelner Dokumente (Knopf in der Detailansicht) und aller markierten (in der Prüfung), jeweils mit Sicherheitsabfrage. Gedacht für Spam und Fehlimporte. Gelöscht werden Eintrag, Text, Suchindex, Fristen und lokale Arbeitsdateien. Die Quelle bleibt unverändert (Gmail nur lesend, Drive-Dateien werden nie gelöscht); eine Merkliste verhindert, dass dieselbe Mail-Anlage oder Drive-Datei beim nächsten Abgleich wieder importiert wird. Ein bewusster erneuter Upload bleibt möglich.
- Löschen geht nur vor der Ablage (Prüfung, beobachtet, ausgeschlossen, Duplikat, fehlgeschlagen, Quarantäne). Bereits archivierte Dokumente lassen sich hier nicht löschen.

## 0.3.0 – 2026-12-03

- **Suche in natürlicher Sprache** („Frag LorzDMS“ in der Dokumentübersicht), z. B. „zeige mir Arztberichte mit Blutbild von Anton“. Die Frage wird in Filter übersetzt (Person, Art, Typ, Tag, Stichworte, Absender, Zeitraum), die als Chips erscheinen und einzeln entfernt werden können. Stichworte sind mit ODER verknüpft; bei 0 Treffern zeigt LorzDMS, wie viele es ohne Stichworte wären.
- Übersetzung per KI (OpenAI-kompatibel, Standard NVIDIA build.nvidia.com, Modell `nvidia/nemotron-3.5-lightning-30b-a3b`). Dabei geht nur die Frage samt Namens-, Typ- und Tag-Liste hinaus, keine Dokumentinhalte. Ohne KI greift eine einfache Übersetzung nach Regeln.
- **Familienmitglieder** (Einstellungen → Suche) mit beliebigen Schreibweisen, auch früheren Nachnamen. Dokumente werden beim Import zugeordnet: über Empfänger und genannte Personen, im Fließtext nur bei vollem Namen; die KI entscheidet im Zweifel aus der festen Liste. Bei genau einer Person wird das Feld `person` gesetzt, falls leer.
- **Suchmerkmale beim Import**: Untertyp aus fester Liste (z. B. Arztbericht, Laborbefund, Rezept, Steuerbescheid), 5–15 Stichworte inkl. Oberbegriffen, die nicht wörtlich im Text stehen (z. B. „Blutbild“ bei Hämoglobin/Leukozyten), und eine Kurzzusammenfassung. Ein KI-Fehler blockiert die Ablage nie.
- **Bestand verschlagworten**: Testmenge (25) oder alle fehlenden Dokumente als Hintergrundjobs, ohne neues OCR; bei Rate-Limits wird später wiederholt.
- Suchindex um Personen, Stichworte/Tags/Untertyp und Zusammenfassung erweitert (gewichtete Relevanz) und wird nach der Analyse aktualisiert, nicht erst nach der Ablage. Beim Update wird der Index einmalig neu aufgebaut.

## 0.2.0 – 2026-11-27

- **Fristen und Erinnerungen**: Fälligkeitsdaten und erkannte Fristen (Zahlung, Kündigung, Widerspruch, Antwort, Termin, Wiedervorlage) werden bei der Analyse als Fristen übernommen; berechnete Fristen sind als „bitte prüfen“ markiert. Fristen lassen sich manuell anlegen, erledigen, verwerfen und verschieben. Verworfene Fristen tauchen bei erneuter Analyse nicht wieder auf.
- Erinnerungen über Home Assistant (`persistent_notification.create` oder `notify.<dienst>`): eine am Vorlauftag (Standard 3 Tage), eine am Fälligkeitstag, frühestens ab einer einstellbaren Uhrzeit. Übertragen werden nur Titel und Datum der Frist. Dafür braucht die App jetzt die Berechtigung `homeassistant_api`.
- **Vorgänge**: bündeln Dokumente und Fristen. Mit einer Referenz (Aktenzeichen, Vertrags-, Versicherungs- oder Kundennummer) werden neue Dokumente automatisch einem offenen Vorgang zugeordnet.
- **Tags**: in der Dokumentansicht bearbeiten, Dokumente nach Tag filtern, Tags umbenennen, zusammenführen und entfernen.
- Übersicht zeigt überfällige und anstehende Fristen.
- **Tags automatisch**: Der Decider ordnet jedes Dokument einem Lebensbereich zu (z. B. Auto, Gesundheit, Wohnen, Steuern) und ergänzt das Steuerjahr. Ungültige KI- oder Regel-Tags werden verworfen statt gespeichert.
- **Neue Dokumentübersicht**: Kacheln mit Vorschau der ersten Seite (umschaltbar auf Liste), Filter für Typ, Absender, Ordner inkl. Unterordnern, Jahr, Tag und Status, Sortierung nach Datum oder Absender.
- Decider: Lange Dokumente werden auf die ersten 24.000 Zeichen gekürzt analysiert statt abgelehnt (wie bei den übrigen KI-Providern); das Dokument wird als „nur Anfang analysiert“ markiert.
- Fix: Seitenvorschauen werden nacheinander gerendert (pdfium ist nicht threadsicher; viele gleichzeitige Vorschauen konnten die Weboberfläche abstürzen lassen).
- Beim Update werden künftige Fälligkeitsdaten und Fristen aus bereits analysierten Dokumenten einmalig übernommen; vergangene nicht.

## 0.1.8 – 2026-11-27

- Gmail: In der History gemeldete, inzwischen gelöschte Nachrichten (HTTP 404) werden übersprungen. Vorher blieb der
  Gmail-Abgleich dauerhaft hängen, weil der Cursor nicht weiterrückte.

## 0.1.7 – 2026-11-27

- Nativer OpenRouter-Provider für Perplexity Decider v1.3 (free): Ordnerklassifizierung, Dokumenttyp und Vertraulichkeit über Decisions; belegte Metadaten über Extractions.
- Feste API-Endpunkte und Modellkennung; keine Chat-Completions, keine erdachten Metadaten, explizite Nicht-Zuordnung und Prüfung bei API-Fehlern. Externe KI-Freigabe, bestehende Ablageregeln und Konfidenzgrenzen bleiben unverändert.

## 0.1.6 – 2026-11-27

- Eigene OCR-Einstellung für NVIDIA Nemotron OCR v2 (multilingual) mit separatem verschlüsseltem API-Key und ausdrücklicher Freigabe der Bildübertragung.
- PDF-Seiten werden bei Bedarf einzeln gerendert, Bilder direkt verarbeitet; eingebetteter Text bleibt erhalten. Kein Chat-Completions-Aufruf, kein OCR-PDF-Derivat.
- Die Oberfläche wird im App-Image aus dem Frontend-Quellcode gebaut.

## 0.1.5 – 2026-11-27

- „Erneut versuchen“ verarbeitet alle Dokumente im Zustand „Fehler“ neu, auch wenn ihr Job bereits regulär beendet ist

## 0.1.4 – 2026-11-27

- „Erneut versuchen“ setzt endgültig fehlgeschlagene Dokumente auf den passenden Schritt zurück und verarbeitet sie
  wirklich neu (vorher endeten die Jobs sofort wieder im Zustand „Fehler“)
- Erneute Analyse wiederholt die Textextraktion, wenn noch kein Text vorliegt

## 0.1.3 – 2026-11-27

- OCR: Tesseract-Daten für die Seitenausrichtung (osd) fehlten im Image, dadurch schlug die OCR für Scans fehl.
  Paket ergänzt; ohne osd wird die automatische Drehung übersprungen statt abzubrechen
- CI: Smoke-Test führt jetzt eine echte OCR im Image aus

## 0.1.2 – 2026-11-27

- Einstellungen: Browser-Autofill füllt die KI-Provider-Felder (Modell, API-Key) nicht mehr mit gespeicherten Zugangsdaten

## 0.1.1 – 2026-11-26

- KI-Provider: Apps im Supervisor-App-Netz (172.30.33.0/24, z. B. die Ollama-App) sind als lokale Provider erreichbar;
  gesperrt bleiben nur die Supervisor-Infrastruktur (172.30.32.0/24) und Cloud-Metadaten

## 0.1.0 – 2026-11-26 (Vorabversion)

- Erste installierbare Version als Home-Assistant-App (amd64, aarch64)
- Quellen: Gmail (lesend, History-API), Google-Drive-Eingangsordner, lokaler Eingang, Upload
- Pipeline mit Zustandsmaschine und Journal: Validierung, SHA-256-Duplikate, Textextraktion, lokale OCR,
  Regeln/KI, Ablage in Google Drive (Verschieben mit Erhalt der Datei-ID bzw. Upload), Verifikation, Bereinigung
- Beobachtungsmodus (Standard), Prüfmodus, automatischer Modus erst nach Testlauf
- Weboberfläche über Ingress mit Einrichtungsassistent
- Konsistenter Datenbank-Snapshot für Home-Assistant-Backups
