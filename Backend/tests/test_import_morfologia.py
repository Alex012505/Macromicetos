"""Pruebas del importador independiente de morfología (sin tocar la BD)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import import_morfologia as morfo


def test_map_columns_mapea_encabezados_reales_y_erratas():
    columns = [
        "Especie",
        "tipo de himenio",
        "tipo de lamelas",
        "forma del Pileo",
        "superficie del Pileo",
        "color del pileo",
        "forma del estípite",
        "color del estípite",
        "superificie del estípite",
        "anillo",
        "tipo de anillo",
        "volva",
        "habito de crecimiento",
        "Filo",
        "referencia bibliografica",
    ]
    mapping = morfo.map_columns(columns)
    assert mapping == {
        "Especie": "species",
        "tipo de himenio": "tipo_himenio",
        "tipo de lamelas": "tipo_laminas",
        "forma del Pileo": "forma_sombrero",
        "superficie del Pileo": "superficie_sombrero",
        "color del pileo": "color_sombrero",
        "forma del estípite": "forma_pie",
        "color del estípite": "color_pie",
        "superificie del estípite": "superficie_pie",
        "anillo": "presencia_anillo",
        "tipo de anillo": "tipo_anillo",
        "volva": "presencia_volva",
        "habito de crecimiento": "habito_crecimiento",
    }


def test_map_columns_solo_devuelve_los_doce_rasgos_validos():
    mapping = morfo.map_columns([
        "tipo de himenio", "tipo de lamelas", "forma del Pileo",
        "superficie del Pileo", "color del pileo", "forma del estípite",
        "color del estípite", "superificie del estípite", "anillo",
        "tipo de anillo", "volva", "habito de crecimiento",
    ])
    targets = set(mapping.values())
    assert len(targets) == 12
    assert targets <= set(morfo.VALID_TRAITS)


def test_valores_omitidos():
    assert morfo._is_skipped(None, False)
    assert morfo._is_skipped("   ", False)
    assert morfo._is_skipped("No aplica", False)
    assert morfo._is_skipped("No Reportado", False)
    assert not morfo._is_skipped("No Reportado", True)
    assert not morfo._is_skipped("Ausente", False)
    assert not morfo._is_skipped("No presenta", False)


def test_claves_de_nombre_cientifico():
    assert morfo._name_key("  Agaricus   campestris ") == "agaricus campestris"
    assert morfo._binomial_key("Agaricus campestris L.") == "agaricus campestris"
    assert morfo._name_key("Peziza  spp.") == "peziza spp"
