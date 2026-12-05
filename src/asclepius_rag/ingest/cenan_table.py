"""Parse the CENAN *Tablas peruanas de composición de alimentos* (TPCA) PDF.

Each table page has a header row of INFOODS tags (``<PROCNT>``, ``<FAT>``, ...). Their
x-positions are used as column anchors, so every numeric token is assigned to the
nearest column rather than relying on its position in the line, which makes the
parser robust to missing cells. Group S (prepared dishes) needs two extra steps:

* dish names wrap onto lines above/below the numbers: name-only lines are attached
  to the nearest value line;
* a dish appears several times (one row per analysed sample, code only on one of
  them): samples with the same name are averaged into one record.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

# INFOODS tag -> (field name, unit, Spanish label). <ENERC> appears twice: kcal then kJ.
TAG_FIELDS: dict[str, tuple[str, str, str]] = {
    "ENERC": ("energy_kcal", "kcal", "energía"),
    "ENERC#2": ("energy_kj", "kJ", "energía (kJ)"),
    "WATER": ("water_g", "g", "agua"),
    "PROCNT": ("protein_g", "g", "proteínas"),
    "FAT": ("fat_g", "g", "grasa total"),
    "CHOCDF": ("carbs_total_g", "g", "carbohidratos totales"),
    "CHOAVL": ("carbs_available_g", "g", "carbohidratos disponibles"),
    "FIBTG": ("fiber_g", "g", "fibra dietaria"),
    "ASH": ("ash_g", "g", "cenizas"),
    "CA": ("calcium_mg", "mg", "calcio"),
    "P": ("phosphorus_mg", "mg", "fósforo"),
    "ZN": ("zinc_mg", "mg", "zinc"),
    "FE": ("iron_mg", "mg", "hierro"),
    "NA": ("sodium_mg", "mg", "sodio"),
    "K": ("potassium_mg", "mg", "potasio"),
    "CARTBQ": ("beta_carotene_ug", "µg", "β-caroteno equivalentes"),
    "VITA": ("vitamin_a_ug", "µg", "vitamina A"),
    "THIA": ("thiamin_mg", "mg", "tiamina (B1)"),
    "RIBF": ("riboflavin_mg", "mg", "riboflavina (B2)"),
    "NIA": ("niacin_mg", "mg", "niacina"),
    "VITC": ("vitamin_c_mg", "mg", "vitamina C"),
    "FOL": ("folic_acid_ug", "µg", "ácido fólico"),
}
FIELD_INFO = {name: (unit, label) for name, unit, label in TAG_FIELDS.values()}
NUTRIENT_FIELDS = [name for name, _, _ in TAG_FIELDS.values()]

# Order and selection of nutrients written into the RAG text (most relevant first).
TEXT_FIELDS = [
    "energy_kcal", "protein_g", "fat_g", "carbs_available_g", "fiber_g", "water_g",
    "calcium_mg", "iron_mg", "zinc_mg", "sodium_mg", "potassium_mg",
    "vitamin_a_ug", "thiamin_mg", "riboflavin_mg", "niacin_mg", "vitamin_c_mg", "folic_acid_ug",
]

_TAG = re.compile(r"^<([A-Z]+)>$")
_VALUE = re.compile(r"^(?:•|-|\d+(?:[.,]\d+)?)$")
_GROUP_TITLE = re.compile(r"^([A-Z]) - (.+)$")


@dataclass
class FoodRecord:
    code: str | None
    name: str
    group: str
    page: int
    nutrients: dict[str, float] = field(default_factory=dict)
    n_samples: int = 1

    def to_text(self) -> str:
        parts = []
        for name in TEXT_FIELDS:
            if name in self.nutrients:
                unit, label = FIELD_INFO[name]
                parts.append(f"{label} {_fmt(self.nutrients[name])} {unit}")
        prepared = self.group.lower().startswith("alimentos preparados")
        basis = "por 100 g de preparación" if prepared else "por 100 g de parte comestible"
        if self.n_samples > 1:
            basis += f" (promedio de {self.n_samples} muestras de distintos estratos)"
        code = f"código {self.code}; " if self.code else ""
        return f"{self.name} ({code}grupo: {self.group}). Composición {basis}: {'; '.join(parts)}."


def _fmt(value: float) -> str:
    if value >= 100:
        return f"{value:.0f}"
    if value >= 10:
        return f"{value:.1f}".rstrip("0").rstrip(".")
    return f"{value:.2f}".rstrip("0").rstrip(".")


@dataclass
class _VisualLine:
    y: float
    words: list[tuple]  # PyMuPDF word tuples (x0, y0, x1, y1, text, ...)


def _visual_lines(words: list[tuple], tolerance: float = 2.5) -> list[_VisualLine]:
    lines: list[_VisualLine] = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        yc = (w[1] + w[3]) / 2
        if lines and abs(lines[-1].y - yc) <= tolerance:
            lines[-1].words.append(w)
        else:
            lines.append(_VisualLine(yc, [w]))
    for ln in lines:
        ln.words.sort(key=lambda w: w[0])
    return lines


def _columns(words: list[tuple]) -> list[tuple[float, str]]:
    """(x_center, field) for every tagged column on the page, left to right."""
    cols: list[tuple[float, str]] = []
    seen_energy = False
    for w in sorted(words, key=lambda w: w[0]):
        m = _TAG.match(w[4])
        if not m:
            continue
        tag = m.group(1)
        if tag == "ENERC":
            tag = "ENERC#2" if seen_energy else "ENERC"
            seen_energy = True
        if tag in TAG_FIELDS:
            cols.append(((w[0] + w[2]) / 2, TAG_FIELDS[tag][0]))
    # Folic acid has no tag; anchor it on the header word "fólico" if present.
    for w in words:
        if w[4].lower().startswith("fólico"):
            cols.append(((w[0] + w[2]) / 2, "folic_acid_ug"))
            break
    return sorted(cols)


def _parse_value(token: str) -> float | None:
    if token in ("•", "-"):
        return None
    return float(token.replace(",", "."))


def parse_page(page: pymupdf.Page, group: str) -> list[FoodRecord]:
    words = page.get_text("words")
    cols = _columns(words)
    if len(cols) < 10:  # not a composition table page
        return []

    first_col_x = cols[0][0]
    last_col_x = cols[-1][0]
    name_limit = first_col_x - 18  # name column ends before the first numeric column
    header_bottom = max(w[3] for w in words if _TAG.match(w[4]))
    units_row = [w for w in words if w[4] == "kcal" and w[1] > header_bottom - 40]
    if units_row:
        header_bottom = max(header_bottom, max(w[3] for w in units_row))

    value_rows: list[dict] = []
    fragments: list[tuple[float, str]] = []
    for line in _visual_lines([w for w in words if w[1] > header_bottom]):
        toks = line.words
        values = [w for w in toks if w[0] >= name_limit and _VALUE.match(w[4])
                  and (w[0] + w[2]) / 2 <= last_col_x + 25]
        left = [w for w in toks if w[2] <= name_limit + 5]
        code = None
        if len(left) >= 2 and re.fullmatch(r"[A-Z]{1,2}", left[0][4]) and left[1][4].isdigit():
            code = f"{left[0][4]} {left[1][4]}"
            left = left[2:]
        name = " ".join(w[4] for w in left)
        if len(values) >= 5:
            nutrients: dict[str, float] = {}
            for w in values:
                xc = (w[0] + w[2]) / 2
                field_name = min(cols, key=lambda c: abs(c[0] - xc))[1]
                parsed = _parse_value(w[4])
                if parsed is not None:
                    nutrients[field_name] = parsed
            value_rows.append({"y": line.y, "code": code, "name": name, "nutrients": nutrients})
        elif name and not values:
            fragments.append((line.y, name))

    # Attach wrapped name fragments to the closest value row (within ~1.5 lines).
    for y, text in fragments:
        if not value_rows:
            break
        row = min(value_rows, key=lambda r: abs(r["y"] - y))
        if abs(row["y"] - y) <= 12:
            row.setdefault("fragments", []).append((y, text))
    records = []
    for row in value_rows:
        pieces = [(row["y"], row["name"])] + row.get("fragments", [])
        name = " ".join(t for _, t in sorted(pieces) if t)
        name = " ".join(name.split())
        if not name:
            continue
        records.append(FoodRecord(row["code"], name, group, page.number + 1, row["nutrients"]))
    return records


def merge_samples(records: list[FoodRecord]) -> list[FoodRecord]:
    """Average consecutive rows describing the same food (group S samples)."""
    merged: list[FoodRecord] = []
    samples: list[list[FoodRecord]] = []
    for rec in records:
        prev = merged[-1] if merged else None
        same_food = (
            prev is not None
            and prev.name.lower() == rec.name.lower()
            and prev.group == rec.group
            and (prev.code is None or rec.code is None or prev.code == rec.code)
        )
        if same_food:
            samples[-1].append(rec)
            prev.code = prev.code or rec.code
        else:
            merged.append(FoodRecord(rec.code, rec.name, rec.group, rec.page))
            samples.append([rec])
    for rec, group in zip(merged, samples):
        rec.n_samples = len(group)
        for name in NUTRIENT_FIELDS:
            values = [s.nutrients[name] for s in group if name in s.nutrients]
            if values:
                rec.nutrients[name] = round(statistics.fmean(values), 2)
    return merged


def parse_cenan_pdf(pdf_path: Path, pages: tuple[int, int] | None = None) -> list[FoodRecord]:
    doc = pymupdf.open(pdf_path)
    first, last = pages or (1, doc.page_count)
    records: list[FoodRecord] = []
    group = ""
    for pno in range(first - 1, min(last, doc.page_count)):
        page = doc[pno]
        for raw in page.get_text().splitlines():
            m = _GROUP_TITLE.match(raw.strip())
            if m and m.group(2).isupper():
                group = m.group(2).strip().capitalize()
                break
        records.extend(parse_page(page, group))
    doc.close()
    return merge_samples(records)
