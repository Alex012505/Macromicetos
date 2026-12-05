#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
import_morfologia.py — Importa SOLO la matriz morfológica real a ecological.morphology_fact.

Este script es independiente de import_corte1.py: no crea taxones, no toca
ocurrencias, multimedia, bibliografía ni etnomicología. Solo:

  1. Lee las hojas Ascomycota y Basidiomycota de la matriz morfológica.
  2. Normaliza los encabezados (mayúsculas, tildes y erratas como
     "superificie del estípite").
  3. Empareja cada especie con shared.taxon_ref por nombre científico.
  4. Inserta o actualiza rasgos por (taxon_id, measurement_type).

Garantías:
  - NUNCA borra filas de morphology_fact.
  - Es idempotente: si el valor ya existe, no cambia nada.
  - Si hay varias filas para el mismo (taxón, rasgo), actualiza solo la
    primera y deja las demás intactas.
  - Omite valores vacíos, "No aplica" y "No Reportado" (este último se puede
    conservar con --incluir-no-reportado).

Uso (desde Macromicetos o con ruta absoluta):
    Backend\\.venv\\Scripts\\python.exe import_morfologia.py --dry-run
    Backend\\.venv\\Scripts\\python.exe import_morfologia.py

Opciones útiles:
    --matriz RUTA          Archivo .xlsx (por defecto, la matriz real).
    --hoja NOMBRE          Hoja a leer (repetible). Por defecto Ascomycota y Basidiomycota.
    --backend-src RUTA     Backend/src del aplicativo (por defecto, junto a este script).
    --incluir-no-reportado Guarda también los valores "No Reportado".
    --report RUTA.csv      Escribe un CSV con las especies no emparejadas.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import unicodedata
import uuid
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

# Evita el UnicodeEncodeError de cp1252 en consolas de Windows.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # pragma: no cover - consolas muy antiguas
            pass

DEFAULT_MATRIX = (
    r"C:\Users\Andro\DatosCorte1\Capas_BD"
    r"\Matriz morfológica macroscópica de macromicetos reportados en la Orinoquía Colombiana.xlsx"
)
DEFAULT_SHEETS = ("Ascomycota", "Basidiomycota")

# Encabezado normalizado -> nombre del enum morphology_type_enum.
# Las claves se comparan después de _norm_text(), que quita tildes y espacios extra.
HEADER_TARGETS = {
    "especie": "species",
    "tipo de himenio": "tipo_himenio",
    "tipo de lamelas": "tipo_laminas",
    "tipo de laminas": "tipo_laminas",
    "forma del pileo": "forma_sombrero",
    "forma del sombrero": "forma_sombrero",
    "superficie del pileo": "superficie_sombrero",
    "superficie del sombrero": "superficie_sombrero",
    "color del pileo": "color_sombrero",
    "color del sombrero": "color_sombrero",
    "forma del estipite": "forma_pie",
    "forma del pie": "forma_pie",
    "color del estipite": "color_pie",
    "color del pie": "color_pie",
    "superficie del estipite": "superficie_pie",
    "superficie del pie": "superficie_pie",
    "anillo": "presencia_anillo",
    "tipo de anillo": "tipo_anillo",
    "volva": "presencia_volva",
    "habito de crecimiento": "habito_crecimiento",
}

TRAIT_LABELS = {
    "tipo_himenio": "tipo de himenio",
    "tipo_laminas": "tipo de lamelas",
    "forma_sombrero": "forma del píleo",
    "superficie_sombrero": "superficie del píleo",
    "color_sombrero": "color del píleo",
    "forma_pie": "forma del estípite",
    "color_pie": "color del estípite",
    "superficie_pie": "superficie del estípite",
    "presencia_anillo": "anillo",
    "tipo_anillo": "tipo de anillo",
    "presencia_volva": "volva",
    "habito_crecimiento": "hábito de crecimiento",
}

VALID_TRAITS = tuple(TRAIT_LABELS)

# Valores que no aportan un rasgo morfológico real.
SKIP_VALUES = {
    "no aplica",
    "no aplica.",
    "no aplicable",
    "no reportado",
    "no reportada",
    "no reportados",
    "no reportadas",
    "n/a",
    "na",
    "nan",
    "none",
    "null",
    "-",
    "—",
    "–",
}
SKIP_NO_REPORTADO = {
    "no reportado",
    "no reportada",
    "no reportados",
    "no reportadas",
    "no reportado.",
}


def _norm_text(value) -> str:
    """Minúsculas, sin tildes, espacios colapsados y erratas conocidas corregidas."""
    s = str(value).replace("\xa0", " ").strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.replace("superificie", "superficie")
    s = re.sub(r"\s+", " ", s)
    return s


def _clean_value(value) -> str | None:
    if value is None:
        return None
    s = str(value).replace("\xa0", " ").strip()
    return s or None


def _is_skipped(value: str | None, incluir_no_reportado: bool) -> bool:
    if value is None:
        return True
    key = _norm_text(value).strip(" .,;:-–—")
    if not key:
        return True
    if key in SKIP_VALUES:
        return not (incluir_no_reportado and key in SKIP_NO_REPORTADO)
    return False


def _name_key(name: str | None) -> str:
    """Clave estable para comparar nombres científicos."""
    s = _norm_text(name or "")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _binomial_key(name: str | None) -> str:
    parts = _name_key(name).split()
    return " ".join(parts[:2])


def map_columns(columns) -> dict[str, str]:
    """Devuelve {columna_real: destino} solo para columnas reconocidas."""
    mapping: dict[str, str] = {}
    for column in columns:
        target = HEADER_TARGETS.get(_norm_text(column))
        if target and target not in mapping.values():
            mapping[column] = target
    return mapping


def read_matrix(path: Path, sheets: tuple[str, ...], incluir_no_reportado: bool):
    """Devuelve (registros, incidencias, columnas_por_hoja).

    registros: lista de dicts {species, trait, value, sheet, row}
    incidencias: contadores de columnas no reconocidas y valores omitidos.
    """
    if not path.is_file():
        raise SystemExit(f"No existe la matriz: {path}")

    xl = pd.ExcelFile(path)
    available = {s.strip().lower(): s for s in xl.sheet_names}
    records: list[dict] = []
    issues = Counter()
    columns_info: dict[str, dict[str, str]] = {}
    duplicated_species: dict[str, int] = defaultdict(int)

    for requested in sheets:
        real_sheet = available.get(requested.strip().lower())
        if real_sheet is None:
            issues[f"hoja_ausente:{requested}"] += 1
            continue

        df = pd.read_excel(path, sheet_name=real_sheet, dtype=str, keep_default_na=False)
        df.columns = [str(c).strip() for c in df.columns]
        column_map = map_columns(df.columns)
        columns_info[real_sheet] = {col: target for col, target in column_map.items()}

        species_column = next((col for col, target in column_map.items() if target == "species"), None)
        if species_column is None:
            issues[f"sin_columna_especie:{real_sheet}"] += 1
            continue

        unrecognized = [c for c in df.columns if c not in column_map]
        for column in unrecognized:
            issues[f"columna_ignorada:{column}"] += 1

        for row_number, (_, row) in enumerate(df.iterrows(), start=2):
            species = _clean_value(row.get(species_column))
            if not species:
                issues["fila_sin_especie"] += 1
                continue

            seen_traits: set[str] = set()
            for column, trait in column_map.items():
                if trait == "species":
                    continue
                value = _clean_value(row.get(column))
                if _is_skipped(value, incluir_no_reportado):
                    issues[f"omitido:{trait}:{_norm_text(value) if value else 'vacio'}"] += 1
                    continue
                if trait in seen_traits:
                    issues[f"columna_duplicada:{trait}"] += 1
                    continue
                seen_traits.add(trait)
                records.append({
                    "species": species,
                    "trait": trait,
                    "value": value,
                    "sheet": real_sheet,
                    "row": row_number,
                })

            duplicated_species[_name_key(species)] += 1

    duplicated = {k: v for k, v in duplicated_species.items() if v > 1}
    return records, issues, columns_info, duplicated


def load_backend(backend_src: Path):
    src = str(backend_src.resolve())
    if src not in sys.path:
        sys.path.insert(0, src)
    from database.Base import SessionLocal  # noqa: E402
    from models.MorphologyFact import MorphologyFact  # noqa: E402
    from models.TaxonRef import TaxonRef  # noqa: E402
    return SessionLocal, TaxonRef, MorphologyFact


def build_taxon_index(session, TaxonRef):
    """Índice por nombre normalizado y, como respaldo, por binomio."""
    exact: dict[str, object] = {}
    binomial: dict[str, object] = {}
    for taxon in session.query(TaxonRef).all():
        key = _name_key(taxon.scientific_name)
        if key and key not in exact:
            exact[key] = taxon
        bkey = _binomial_key(taxon.scientific_name)
        if bkey and bkey not in binomial:
            binomial[bkey] = taxon
    return exact, binomial


def match_taxon(species: str, exact: dict, binomial: dict):
    key = _name_key(species)
    taxon = exact.get(key)
    method = "exacto"
    if taxon is None:
        taxon = binomial.get(_binomial_key(species))
        method = "binomio"
    return taxon, method


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Importa solo la matriz morfológica real (sin borrar morphology_fact)."
    )
    parser.add_argument("--matriz", default=DEFAULT_MATRIX,
                        help="Ruta del archivo .xlsx de la matriz morfológica.")
    parser.add_argument("--hoja", action="append", default=None,
                        help="Hoja a leer (repetible). Por defecto Ascomycota y Basidiomycota.")
    parser.add_argument("--backend-src", default=str(Path(__file__).resolve().parent / "Backend" / "src"),
                        help="Ruta a Backend/src (por defecto, junto a este script).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Lee, empareja y reporta, pero no escribe en la base.")
    parser.add_argument("--incluir-no-reportado", action="store_true",
                        help='Conserva los valores "No Reportado" (por defecto se omiten).')
    parser.add_argument("--report", default=None,
                        help="Ruta de un CSV donde escribir las especies no emparejadas.")
    args = parser.parse_args()

    matrix = Path(args.matriz).expanduser()
    sheets = tuple(args.hoja) if args.hoja else DEFAULT_SHEETS

    print("=== Importador de morfología (solo morphology_fact) ===")
    print(f"Matriz: {matrix}")
    print(f"Hojas: {', '.join(sheets)}")
    print(f"Modo: {'SIMULACIÓN (sin escribir)' if args.dry_run else 'ESCRITURA'}")
    print()

    records, issues, columns_info, duplicated = read_matrix(
        matrix, sheets, args.incluir_no_reportado
    )

    for sheet, columns in columns_info.items():
        print(f"Hoja {sheet!r}: columnas reconocidas -> " +
              ", ".join(f"{col!r}={target}" for col, target in columns.items()))
    if duplicated:
        print(f"[aviso] Especies repetidas entre filas: {len(duplicated)}")
    print(f"Rasgos leídos con valor real: {len(records)}")
    print()

    SessionLocal, TaxonRef, MorphologyFact = load_backend(Path(args.backend_src))
    session = SessionLocal()
    try:
        exact, binomial = build_taxon_index(session, TaxonRef)

        species_traits: dict[str, list[dict]] = defaultdict(list)
        for record in records:
            species_traits[record["species"]].append(record)

        matched: dict[str, object] = {}
        unmatched: list[str] = []
        match_methods = Counter()
        for species in sorted(species_traits, key=lambda s: _norm_text(s)):
            taxon, method = match_taxon(species, exact, binomial)
            if taxon is None:
                unmatched.append(species)
            else:
                matched[species] = taxon
                match_methods[method] += 1

        print(f"Especies en la matriz con rasgos: {len(species_traits)}")
        print(f"Emparejadas con taxón existente: {len(matched)} "
              f"(exactas: {match_methods['exacto']}, por binomio: {match_methods['binomio']})")
        print(f"No emparejadas: {len(unmatched)}")
        if unmatched:
            print("  Especies sin taxón (se omiten):")
            for species in unmatched:
                print(f"    - {species}")

        if args.report:
            report_path = Path(args.report).expanduser()
            report_path.parent.mkdir(parents=True, exist_ok=True)
            with report_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["especie", "motivo"])
                for species in unmatched:
                    writer.writerow([species, "sin taxón en shared.taxon_ref"])
            print(f"Reporte escrito en: {report_path}")

        # Estado actual (solo lectura) para el resumen.
        total_antes = session.query(MorphologyFact).count()
        print(f"\nFilas actuales en ecological.morphology_fact: {total_antes}")

        # Índice de filas existentes por (taxon_id, measurement_type).
        existing: dict[tuple, list] = defaultdict(list)
        taxon_ids = [taxon.taxon_id for taxon in matched.values()]
        if taxon_ids:
            for fact in (session.query(MorphologyFact)
                         .filter(MorphologyFact.taxon_id.in_(taxon_ids))
                         .order_by(MorphologyFact.created_at, MorphologyFact.morphology_id)
                         .all()):
                existing[(fact.taxon_id, fact.measurement_type)].append(fact)

        inserted = 0
        updated = 0
        unchanged = 0
        unmatched_traits = sum(len(species_traits[species]) for species in unmatched)

        for species, taxon in matched.items():
            for record in species_traits[species]:
                key = (taxon.taxon_id, record["trait"])
                rows = existing.get(key, [])
                if any(row.measurement_value == record["value"] for row in rows):
                    unchanged += 1
                    continue
                if rows:
                    rows[0].measurement_value = record["value"]
                    updated += 1
                else:
                    fact = MorphologyFact(
                        morphology_id=uuid.uuid4(),
                        taxon_id=taxon.taxon_id,
                        occurrence_id=None,
                        measurement_type=record["trait"],
                        measurement_value=record["value"],
                    )
                    session.add(fact)
                    existing[key] = [fact]
                    inserted += 1

        omitted = sum(n for k, n in issues.items() if k.startswith("omitido:"))

        print("\nResumen de escritura:")
        print(f"  Insertados: {inserted}")
        print(f"  Actualizados (mismo taxón+rasgo): {updated}")
        print(f"  Sin cambio (valor ya presente): {unchanged}")
        print(f"  Valores omitidos (vacíos/No aplica/No Reportado): {omitted}")
        print(f"  Rasgos no aplicados por falta de taxón: {unmatched_traits}")

        if args.dry_run:
            session.rollback()
            print("\n[simulación] No se escribió nada en la base.")
        else:
            session.commit()
            total_despues = session.query(MorphologyFact).count()
            print(f"\nFilas en ecological.morphology_fact: {total_antes} -> {total_despues}")

        if issues:
            print("\nDetalle de columnas/valores ignorados:")
            for key, count in sorted(issues.items()):
                print(f"  {key}: {count}")

        return 0
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
