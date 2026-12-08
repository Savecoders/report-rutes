"""Auditable, versioned POI overrides, Quito aliases, and disambiguation groups.

Never alters the source files inside docs/. Every entry clearly flags whether its
duration/price comes from Guide §3-4 verbatim ('guide_exact') or an explicit
default tier ('default_tier' / 'unlisted').
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from ruta_patrimonial.domain.models import PoiType


@dataclass(frozen=True, slots=True)
class PoiOverride:
    poi_type: PoiType
    duration_min: int
    duration_source: Literal["guide_exact", "default_tier"]
    price_usd: float
    price_source: Literal["guide_exact", "default_tier", "unlisted"]
    price_note: str | None = None
    is_large_museum: bool = False
    is_lunch_spot: bool = False
    indoor: bool = True
    slope_zone: bool = False
    wheelchair_recommended: bool = False
    aliases: tuple[str, ...] = field(default_factory=tuple)


# 23 exact matches from Guide §3 + 19 Historic Center default-tier + 6 adjacent in-BBox = 48
POI_OVERRIDES: dict[str, PoiOverride] = {
    # --- 7 Churches / Convents explicitly named in Guide §3 (30 min) ---
    "ATR-085": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="guide_exact",
        price_usd=5.0,
        price_source="guide_exact",
        price_note="Iglesia con museo/recorrido guiado (Guía §4)",
        indoor=True,
        aliases=(
            "Iglesia de la Compañía de Jesús",
            "La Compañía",
            "Compañía de Jesús",
            "Templo de la Compañía",
        ),
    ),
    "ATR-094": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="guide_exact",
        price_usd=5.0,
        price_source="guide_exact",
        price_note="Recorrido guiado/convento (Guía §4; templo abierto en culto)",
        indoor=True,
        aliases=(
            "Iglesia de San Francisco",
            "San Francisco",
            "Iglesia y Convento de San Francisco",
        ),
    ),
    "ATR-099": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="guide_exact",
        price_usd=5.0,
        price_source="guide_exact",
        price_note="Tarifa referencial iglesia con recorrido/museo (Guía §4)",
        indoor=True,
        aliases=("Santo Domingo", "Convento de Santo Domingo"),
    ),
    "ATR-092": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="guide_exact",
        price_usd=5.0,
        price_source="guide_exact",
        price_note="Tarifa referencial iglesia con recorrido/museo (Guía §4)",
        indoor=True,
        aliases=("La Merced", "Basílica de la Merced", "Convento de la Merced"),
    ),
    "ATR-100": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="guide_exact",
        price_usd=5.0,
        price_source="guide_exact",
        price_note="Tarifa referencial iglesia con recorrido/museo (Guía §4)",
        indoor=True,
        aliases=("San Agustín", "Convento de San Agustín"),
    ),
    "ATR-083": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="guide_exact",
        price_usd=0.0,
        price_source="unlisted",
        price_note="Sin museo adjunto; tarifa de entrada no listada en Guía §4",
        indoor=True,
        aliases=("El Sagrario", "Capilla de El Sagrario"),
    ),
    "ATR-091": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="guide_exact",
        price_usd=5.0,
        price_source="guide_exact",
        price_note="Recorrido guiado USD 5,00; gratis en horario de culto (Guía §4)",
        indoor=True,
        wheelchair_recommended=True,
        aliases=("La Catedral", "Catedral de Quito", "Catedral Metropolitana"),
    ),
    # --- 4 Small Museums explicitly named in Guide §3 (40 min, USD 3.00) ---
    "ATR-024": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="guide_exact",
        price_usd=3.0,
        price_source="guide_exact",
        indoor=True,
        aliases=("María Augusta Urrutia", "Casa Urrutia"),
    ),
    "ATR-016": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="guide_exact",
        price_usd=3.0,
        price_source="guide_exact",
        indoor=True,
        aliases=("Manuela Sáenz", "Museo Manuela Sáenz", "Manuelita Sáenz"),
    ),
    "ATR-020": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="guide_exact",
        price_usd=3.0,
        price_source="guide_exact",
        indoor=True,
        aliases=("Casa del Pasillo", "Museo Escuela del Pasillo"),
    ),
    "ATR-013": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="guide_exact",
        price_usd=3.0,
        price_source="guide_exact",
        indoor=True,
        aliases=("Camilo Egas", "Casa Museo Camilo Egas"),
    ),
    # --- 5 Large Museums explicitly named in Guide §3 (75 min, USD 4.00) ---
    "ATR-018": PoiOverride(
        poi_type="museo_grande",
        duration_min=75,
        duration_source="guide_exact",
        price_usd=4.0,
        price_source="guide_exact",
        is_large_museum=True,
        indoor=True,
        aliases=("Museo de la Ciudad", "Antiguo Hospital San Juan de Dios"),
    ),
    "ATR-004": PoiOverride(
        poi_type="museo_grande",
        duration_min=75,
        duration_source="guide_exact",
        price_usd=4.0,
        price_source="guide_exact",
        is_large_museum=True,
        indoor=True,
        wheelchair_recommended=True,
        aliases=("MET", "Metropolitano", "Centro Cultural Metropolitano"),
    ),
    "ATR-009": PoiOverride(
        poi_type="museo_grande",
        duration_min=75,
        duration_source="guide_exact",
        price_usd=4.0,
        price_source="guide_exact",
        is_large_museum=True,
        indoor=True,
        aliases=("Museo de Cera", "Alberto Mena Caamaño", "Museo Mena Caamaño"),
    ),
    "ATR-211": PoiOverride(
        poi_type="museo_grande",
        duration_min=75,
        duration_source="guide_exact",
        price_usd=4.0,
        price_source="guide_exact",
        is_large_museum=True,
        indoor=True,
        aliases=("Casa del Alabado", "Museo de Arte Precolombino", "El Alabado"),
    ),
    "ATR-031": PoiOverride(
        poi_type="museo_grande",
        duration_min=75,
        duration_source="guide_exact",
        price_usd=4.0,
        price_source="guide_exact",
        is_large_museum=True,
        indoor=True,
        slope_zone=True,
        aliases=("Yaku", "Yaku Parque Museo del Agua", "Museo del Agua"),
    ),
    # --- 3 Plazas explicitly named in Guide §3 (15 min, gratis) ---
    "ATR-148": PoiOverride(
        poi_type="plaza",
        duration_min=15,
        duration_source="guide_exact",
        price_usd=0.0,
        price_source="guide_exact",
        indoor=False,
        wheelchair_recommended=True,
        aliases=(
            "Plaza de la Independencia",
            "Plaza Independencia",
            "Parque de la Independencia",
        ),
    ),
    "ATR-150": PoiOverride(
        poi_type="plaza",
        duration_min=15,
        duration_source="guide_exact",
        price_usd=0.0,
        price_source="guide_exact",
        indoor=False,
        wheelchair_recommended=True,
        aliases=("Parque Santo Domingo", "Plaza Santo Domingo"),
    ),
    "ATR-151": PoiOverride(
        poi_type="plaza",
        duration_min=15,
        duration_source="guide_exact",
        price_usd=0.0,
        price_source="guide_exact",
        indoor=False,
        wheelchair_recommended=True,
        aliases=("Plaza Santa Clara", "Plazoleta Santa Clara"),
    ),
    # --- 2 Markets explicitly named in Guide §3 (45 min, gratis, almuerzo) ---
    "ATR-130": PoiOverride(
        poi_type="mercado",
        duration_min=45,
        duration_source="guide_exact",
        price_usd=0.0,
        price_source="guide_exact",
        price_note="Entrada gratis; consumo de plato típico corre por cuenta del turista",
        is_lunch_spot=True,
        indoor=True,
        aliases=("Mercado Central", "Comida típica Mercado Central"),
    ),
    "ATR-131": PoiOverride(
        poi_type="mercado",
        duration_min=45,
        duration_source="guide_exact",
        price_usd=0.0,
        price_source="guide_exact",
        price_note="Entrada gratis; consumo de plato típico corre por cuenta del turista",
        is_lunch_spot=True,
        indoor=True,
        aliases=("Mercado San Francisco",),
    ),
    # --- Basílica (60 min, USD 3.00 torres) ---
    "ATR-051": PoiOverride(
        poi_type="basilica",
        duration_min=60,
        duration_source="guide_exact",
        price_usd=3.0,
        price_source="guide_exact",
        price_note="Incluye subida a las torres (Guía §3-4)",
        indoor=True,
        aliases=("La Basílica", "Basílica de Quito", "Voto Nacional"),
    ),
    # --- El Panecillo (45 min, taxi desde ATR-150) ---
    "ATR-008": PoiOverride(
        poi_type="monumento",
        duration_min=45,
        duration_source="guide_exact",
        price_usd=0.0,
        price_source="unlisted",
        price_note="Tarifa de entrada no definida en Guía §4; taxi USD 3,00/trayecto desde Plaza de Santo Domingo (§7)",
        indoor=False,
        slope_zone=True,
        aliases=("El Panecillo", "Virgen del Panecillo", "Virgen de Quito"),
    ),
    # --- 19 Historic Center POIs not listed in Guide §3 (explicit default_tier) ---
    "ATR-001": PoiOverride(
        poi_type="centro_cultural",
        duration_min=40,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="default_tier",
        price_note="La ficha indica eventos gratuitos; duración asignada por tier por defecto",
        indoor=True,
        aliases=("Antiguo Círculo Militar", "Círculo Militar"),
    ),
    "ATR-006": PoiOverride(
        poi_type="museo_grande",
        duration_min=75,
        duration_source="default_tier",
        price_usd=4.0,
        price_source="default_tier",
        price_note="Complejo museográfico grande (tier por defecto, San Juan)",
        is_large_museum=True,
        indoor=True,
        slope_zone=True,
        aliases=("CAC", "Centro de Arte Contemporáneo", "Antiguo Hospital Militar"),
    ),
    "ATR-010": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        price_note="Tier museo pequeño por defecto",
        indoor=True,
        aliases=("MAE", "Museo de Arquitectura"),
    ),
    "ATR-011": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        price_note="Tier museo pequeño por defecto",
        indoor=True,
        aliases=("Arte Colonial",),
    ),
    "ATR-014": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        price_note="Tier museo pequeño por defecto",
        indoor=True,
        aliases=("Carmen Alto", "Monasterio del Carmen Alto"),
    ),
    "ATR-015": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        price_note="Tier museo pequeño por defecto",
        indoor=True,
        aliases=("Casa de Sucre", "Museo Casa de Sucre"),
    ),
    "ATR-019": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        price_note="Tier museo pequeño por defecto",
        indoor=True,
        aliases=("Museo Padre Almeida", "Convento de San Diego"),
    ),
    "ATR-022": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        price_note="Tier museo pequeño por defecto",
        indoor=True,
        aliases=("Museo Fray Pedro Bedón", "Museo de Santo Domingo"),
    ),
    "ATR-023": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        price_note="Tier museo pequeño por defecto",
        indoor=True,
        aliases=("Museo Fray Pedro Gocial", "Museo de San Francisco"),
    ),
    "ATR-025": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        price_note="Tier museo pequeño por defecto",
        indoor=True,
        aliases=("Museo Miguel de Santiago", "Museo de San Agustín"),
    ),
    "ATR-027": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        price_note="Tier museo pequeño por defecto",
        indoor=True,
        aliases=("Museo Muñoz Mariño", "Museo de la Acuarela y el Dibujo"),
    ),
    "ATR-029": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        price_note="Tier museo pequeño por defecto (Museo Numismático)",
        indoor=True,
        aliases=("Museo Numismático", "Museo Banco Central"),
    ),
    "ATR-034": PoiOverride(
        poi_type="centro_cultural",
        duration_min=40,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        price_note="Precio no listado en Guía §4 (La Loma Grande)",
        indoor=True,
        slope_zone=True,
        aliases=("Mama Cuchara", "La Loma Grande"),
    ),
    "ATR-037": PoiOverride(
        poi_type="teatro",
        duration_min=40,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        price_note="Precio según función; no listado en Guía §4",
        indoor=True,
        aliases=("Teatro Bolívar",),
    ),
    "ATR-038": PoiOverride(
        poi_type="teatro",
        duration_min=40,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        price_note="Precio y horario según función; no listado en Guía §4",
        indoor=True,
        aliases=("Teatro Nacional Sucre",),
    ),
    "ATR-039": PoiOverride(
        poi_type="teatro",
        duration_min=40,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        price_note="Precio y horario según función; no listado en Guía §4",
        indoor=True,
        aliases=("Teatro Variedades Ernesto Albán",),
    ),
    "ATR-081": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        price_note="Solo abre en diciembre bajo reservación",
        indoor=True,
        aliases=("Carmen Bajo",),
    ),
    "ATR-084": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        price_note="Abre únicamente bajo activaciones culturales",
        indoor=True,
        aliases=("El Tejar", "Convento de El Tejar"),
    ),
    "ATR-098": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        price_note="Abierta solo para eucaristías (07:00 L-V); no visitable con fines turísticos (Rec §3)",
        indoor=True,
        aliases=("Monasterio de Santa Clara", "Convento de Santa Clara"),
    ),
    # --- 6 Adjacent POIs inside the 1.8 km GraphML bounding box (non-CH parish) ---
    "ATR-003": PoiOverride(
        poi_type="centro_cultural",
        duration_min=45,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        price_note="Fuera de parroquia Centro Histórico (Itchimbía); abre por eventos",
        indoor=True,
        slope_zone=True,
        aliases=("Palacio de Cristal", "Parque Itchimbía", "Itchimbía"),
    ),
    "ATR-054": PoiOverride(
        poi_type="centro_cultural",
        duration_min=40,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        indoor=True,
        aliases=("Casa Benjamín Carrión",),
    ),
    "ATR-066": PoiOverride(
        poi_type="iglesia_convento",
        duration_min=30,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        indoor=True,
        slope_zone=True,
        aliases=("Capilla de El Belén", "El Belén"),
    ),
    "ATR-144": PoiOverride(
        poi_type="museo_grande",
        duration_min=60,
        duration_source="default_tier",
        price_usd=0.0,
        price_source="unlisted",
        indoor=True,
        slope_zone=True,
        aliases=("Templo de la Patria", "Cima de la Libertad"),
    ),
    "ATR-146": PoiOverride(
        poi_type="museo_pequeno",
        duration_min=40,
        duration_source="default_tier",
        price_usd=3.0,
        price_source="default_tier",
        indoor=True,
        aliases=("Observatorio Astronómico", "Parque La Alameda"),
    ),
    "ATR-147": PoiOverride(
        poi_type="museo_grande",
        duration_min=75,
        duration_source="default_tier",
        price_usd=4.0,
        price_source="default_tier",
        is_large_museum=True,
        indoor=True,
        aliases=("MIC", "Museo Interactivo de Ciencia"),
    ),
}

# Homonym groups that should trigger explicit disambiguation on pointed queries
AMBIGUOUS_GROUPS: dict[str, tuple[str, list[str]]] = {
    "san francisco": (
        "En el Centro Histórico hay tres lugares distintos llamados «San Francisco» "
        "(nota: la Plaza de San Francisco se cita en la guía pero no tiene ficha propia).",
        ["ATR-094", "ATR-023", "ATR-131"],
    ),
    "santo domingo": (
        "Existen tres fichas distintas para «Santo Domingo».",
        ["ATR-099", "ATR-022", "ATR-150"],
    ),
    "santa clara": (
        "Existen dos fichas distintas para «Santa Clara».",
        ["ATR-151", "ATR-098"],
    ),
    "san agustin": (
        "Existen dos fichas distintas para «San Agustín».",
        ["ATR-100", "ATR-025"],
    ),
    "el carmen": (
        "Existen dos conventos/museos del Carmen en el Centro Histórico.",
        ["ATR-014", "ATR-081"],
    ),
}

# Entities referenced in user speech or KB that have NO dedicated ficha in the Geoportal file
UNLISTED_PLACE_NOTES: dict[str, str] = {
    "la ronda": (
        "La calle La Ronda no tiene ficha propia en el catálogo de atractivos. "
        "Según Recomendaciones al Visitante §6, debe evitarse para personas con movilidad reducida."
    ),
    "plaza de san francisco": (
        "La Plaza de San Francisco se menciona en la Guía §3 (15 min, gratis), "
        "pero no tiene ficha independiente en el catálogo; las fichas cercanas son "
        "Convento de San Francisco (ATR-094), Museo Fray Pedro Gocial (ATR-023) y Mercado de San Francisco (ATR-131)."
    ),
    "carondelet": (
        "El Palacio de Carondelet no tiene ficha propia en el catálogo de atractivos; "
        "se encuentra frente a la Plaza Grande (ATR-148)."
    ),
    "palacio de carondelet": (
        "El Palacio de Carondelet no tiene ficha propia en el catálogo de atractivos; "
        "se encuentra frente a la Plaza Grande (ATR-148)."
    ),
}

# Bounding zones inside the graph where slope speed (2.5 km/h) applies (Guide §2)
# (lat_min, lat_max, lon_min, lon_max, zone_name)
SLOPE_ZONES: tuple[tuple[float, float, float, float, str], ...] = (
    (-0.2335, -0.2245, -78.5230, -78.5140, "El Panecillo"),
    (-0.2210, -0.2115, -78.5235, -78.5130, "San Juan"),
    (-0.2275, -0.2225, -78.5125, -78.5045, "La Loma Grande"),
    (-0.2245, -0.2145, -78.5050, -78.4968, "El Itchimbía"),
)

# Duplicate IDs confirmed in fichas_atractivos_turisticos.txt (same name & coords)
KNOWN_DUPLICATES: dict[str, str] = {
    "ATR-058": "ATR-057",  # Complejo Arqueológico Tulipe
}
