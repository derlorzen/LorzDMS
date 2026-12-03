"""Feste Untertypen. Feste Listen halten Filter einheitlich; die KI darf nur daraus wählen.

Je Untertyp: Bereich und Suchbegriffe (Kleinschreibung, Wortanfänge) für den Regel-Parser.
"""

from __future__ import annotations

SUBTYPES: dict[str, tuple[str, list[str]]] = {
    # Gesundheit
    "Arztbericht": ("Gesundheit", ["arztbericht", "arztbrief", "befundbericht", "entlassbericht", "entlassungsbericht", "arztberichte", "arztbriefe"]),
    "Laborbefund": ("Gesundheit", ["laborbefund", "labor", "befund"]),
    "Bildgebender Befund": ("Gesundheit", ["röntgen", "mrt", "ct-befund", "ultraschall", "sonografie", "radiolog"]),
    "Krankenhausbericht": ("Gesundheit", ["krankenhausbericht", "klinikbericht", "op-bericht", "operationsbericht"]),
    "Rezept": ("Gesundheit", ["rezept", "verordnung", "medikationsplan"]),
    "Überweisung": ("Gesundheit", ["überweisung"]),
    "Arbeitsunfähigkeitsbescheinigung": ("Gesundheit", ["arbeitsunfähig", "krankmeldung", "au-bescheinigung", "krankschreibung"]),
    "Impfnachweis": ("Gesundheit", ["impf"]),
    "Arztrechnung": ("Gesundheit", ["arztrechnung", "privatrechnung", "liquidation"]),
    "Heil- und Kostenplan": ("Gesundheit", ["kostenplan", "heil- und kostenplan"]),
    "Krankenkassenschreiben": ("Gesundheit", ["krankenkasse"]),
    # Finanzen
    "Rechnung": ("Finanzen", ["rechnung"]),
    "Gutschrift": ("Finanzen", ["gutschrift"]),
    "Quittung": ("Finanzen", ["quittung", "kassenbon", "beleg"]),
    "Kontoauszug": ("Finanzen", ["kontoauszug"]),
    "Mahnung": ("Finanzen", ["mahnung", "zahlungserinnerung"]),
    "Kreditunterlage": ("Finanzen", ["kredit", "darlehen"]),
    "Depot- und Anlageunterlage": ("Finanzen", ["depot", "wertpapier", "fonds"]),
    # Verträge und Versicherungen
    "Vertrag": ("Verträge", ["vertrag", "verträge"]),
    "Versicherungsschein": ("Versicherung", ["versicherungsschein", "police", "versicherungspolice"]),
    "Beitragsrechnung": ("Versicherung", ["beitragsrechnung", "beitragsmitteilung", "beitragsanpassung"]),
    "Leistungsabrechnung": ("Versicherung", ["leistungsabrechnung", "erstattung", "leistungsmitteilung"]),
    "Schadenmeldung": ("Versicherung", ["schaden"]),
    "Kündigung": ("Verträge", ["kündigung"]),
    "Kündigungsbestätigung": ("Verträge", ["kündigungsbestätigung"]),
    "Angebot": ("Verträge", ["angebot"]),
    "Auftragsbestätigung": ("Verträge", ["auftragsbestätigung", "bestellbestätigung"]),
    # Steuern und Arbeit
    "Steuerbescheid": ("Steuern", ["steuerbescheid"]),
    "Steuererklärung": ("Steuern", ["steuererklärung"]),
    "Lohnsteuerbescheinigung": ("Steuern", ["lohnsteuerbescheinigung"]),
    "Spendenbescheinigung": ("Steuern", ["spende"]),
    "Gehaltsabrechnung": ("Arbeit", ["gehaltsabrechnung", "lohnabrechnung", "entgeltabrechnung", "gehalt"]),
    "Arbeitsvertrag": ("Arbeit", ["arbeitsvertrag"]),
    "Arbeitszeugnis": ("Arbeit", ["arbeitszeugnis"]),
    # Familie, Schule, Behörden
    "Zeugnis": ("Familie", ["zeugnis"]),
    "Schul- und Kitaschreiben": ("Familie", ["schule", "kita", "kindergarten", "elternbrief"]),
    "Bescheid": ("Behörde", ["bescheid"]),
    "Antrag": ("Behörde", ["antrag"]),
    "Ausweis oder Urkunde": ("Behörde", ["ausweis", "urkunde", "reisepass", "geburtsurkunde"]),
    # Wohnen und Sonstiges
    "Nebenkostenabrechnung": ("Wohnen", ["nebenkosten", "betriebskosten", "heizkosten"]),
    "Verbrauchsabrechnung": ("Wohnen", ["stromrechnung", "gasrechnung", "jahresabrechnung", "abschlag"]),
    "Garantie oder Gewährleistung": ("Einkauf", ["garantie", "gewährleistung"]),
    "Lieferschein": ("Einkauf", ["lieferschein"]),
    "Bescheinigung": ("Sonstiges", ["bescheinigung", "nachweis"]),
    "Schreiben": ("Sonstiges", ["schreiben", "brief"]),
    "Sonstiges": ("Sonstiges", []),
}


def subtype_lines() -> str:
    by_area: dict[str, list[str]] = {}
    for name, (area, _) in SUBTYPES.items():
        by_area.setdefault(area, []).append(name)
    return "\n".join(f"- {area}: {', '.join(names)}" for area, names in by_area.items())
