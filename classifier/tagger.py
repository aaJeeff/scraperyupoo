"""
Clasificador automático de títulos de productos de camisetas de fútbol.

Detecta:
  - Equipo o selección
  - Año o temporada
  - Tipo de camiseta (local, visitante, arquero, etc.)
  - Categoría (Selecciones / Clubes / Shorts / Rompevientos / etc.)

Devuelve una estructura que se usa para armar la ruta de carpeta.

Estructura de ruta: Categoria/Equipo/Año  (sin subcarpeta por tipo)
"""

import re
import config
from dataclasses import dataclass
from classifier.match_utils import normalize, word_match
from classifier.product_rules import detect_special_root_category
from classifier.season import normalize_season
from classifier.team_aliases import canonicalize_team

# ── Selecciones nacionales ──────────────────────────────────────────────────
SELECCIONES: dict[str, list[str]] = {
    "Argentina":   ["argentina", "arg", "albiceleste"],
    "Brasil":      ["brasil", "brazil", "bra", "canarinha", "seleção"],
    "Francia":     ["france", "francia", "fra"],
    "Alemania":    ["germany", "alemania", "deutschland", "german"],
    "España":      ["spain", "españa", "esp"],
    "Italia":      ["italy", "italia", "ita", "azzurri"],
    "Portugal":    ["portugal", "por"],
    "Inglaterra":  ["england", "inglaterra", "eng"],
    "Uruguay":     ["uruguay", "uru", "celeste"],
    "Colombia":    ["colombia", "col"],
    "Chile":       ["chile"],
    "Mexico":      ["mexico", "méxico"],
    "Holanda":     ["netherlands", "holanda", "ned", "holland"],
    "Belgica":     ["belgium", "bélgica", "belgica", "bel"],
    "Croacia":     ["croatia", "croacia", "cro"],
    "Senegal":     ["senegal", "sen"],
    "Marruecos":   ["morocco", "marruecos", "mar"],
    "Japon":       ["japan", "japón", "japon", "jpn"],
    "Corea":       ["south korea", "corea", "kor"],
    "USA":         ["usa", "estados unidos", "united states", "usmnt"],
    "Australia":   ["australia", "aus"],
    "Camerun":     ["cameroon", "camerún", "camerun", "cmr"],
    "Ghana":       ["ghana", "gha"],
    "Nigeria":     ["nigeria", "nga"],
    "Ecuador":     ["ecuador", "ecu"],
    "Paraguay":    ["paraguay", "par"],
    "Bolivia":     ["bolivia", "bol"],
    "Peru":        ["peru", "perú"],
    "Venezuela":   ["venezuela", "ven"],
    "Costa Rica":  ["costa rica"],
    "Panama":      ["panama", "panamá"],
    "Dinamarca":   ["denmark", "dinamarca", "den"],
    "Suecia":      ["sweden", "suecia", "swe"],
    "Suiza":       ["switzerland", "suiza", "sui"],
    "Austria":     ["austria", "aut"],
    "Escocia":     ["scotland", "escocia", "sco"],
    "Gales":       ["wales", "gales", "wal"],
    "Serbia":      ["serbia", "srb"],
    "Polonia":     ["poland", "polonia", "pol"],
    "Ucrania":     ["ukraine", "ucrania", "ukr"],
    "Turquia":     ["turkey", "turquía", "turquia", "tur"],
    "Irlanda":     ["ireland", "irlanda", "irl"],
    "Republica Checa": ["czech", "república checa", "cze"],
    "Hungria":     ["hungary", "hungría", "hun"],
    "Grecia":      ["greece", "grecia", "gre"],
    "Rumania":     ["romania", "rumanía", "rou"],
    "Eslovaquia":  ["slovakia", "eslovaquia", "svk"],
    "Eslovenia":   ["slovenia", "eslovenia", "svn"],
    "Georgia":     ["georgia"],
    "Nueva Zelanda": ["new zealand", "all whites"],
}

# ── Clubes ──────────────────────────────────────────────────────────────────
CLUBES: dict[str, list[str]] = {
    # España
    "Barcelona":         ["barcelona", "barça", "barca", "fcb"],
    "Real Madrid":       ["real madrid", "madrid", "rmcf"],
    "Atletico Madrid":   ["atletico madrid", "atlético", "atletico", "atm"],
    "Sevilla":           ["sevilla", "sev"],
    "Valencia":          ["valencia", "val"],
    "Villarreal":        ["villarreal"],
    "Athletic Bilbao":   ["athletic bilbao", "athletic club"],
    "Real Sociedad":     ["real sociedad"],
    "Betis":             ["betis", "real betis"],
    # Inglaterra
    "Manchester United": ["manchester united", "man utd", "man united", "mufc"],
    "Manchester City":   ["manchester city", "man city", "mcfc"],
    "Liverpool":         ["liverpool", "lfc"],
    "Chelsea":           ["chelsea", "cfc"],
    "Arsenal":           ["arsenal", "afc"],
    "Tottenham":         ["tottenham", "spurs", "thfc"],
    "Leicester":         ["leicester"],
    "Everton":           ["everton"],
    "Aston Villa":       ["aston villa"],
    "Newcastle":         ["newcastle"],
    "West Ham":          ["west ham"],
    # Italia
    "Juventus":          ["juventus", "juve", "jfc"],
    "Inter Milan":       ["inter milan", "inter", "internazionale"],
    "AC Milan":          ["ac milan", "milan", "acm"],
    "Napoli":            ["napoli", "ssn"],
    "Roma":              ["roma", "as roma"],
    "Lazio":             ["lazio"],
    "Fiorentina":        ["fiorentina"],
    "Atalanta":          ["atalanta"],
    # Alemania
    "Bayern Munich":     ["bayern", "fcb münchen", "münchen", "munich"],
    "Borussia Dortmund": ["dortmund", "bvb"],
    "RB Leipzig":        ["rb leipzig", "leipzig"],
    "Bayer Leverkusen":  ["leverkusen"],
    "Borussia Mönchengladbach": ["gladbach", "mönchengladbach"],
    # Francia
    "PSG":               ["psg", "paris saint-germain", "paris saint germain"],
    "Marseille":         ["marseille", "om"],
    "Lyon":              ["lyon", "ol"],
    "Monaco":            ["monaco", "asm"],
    # Holanda
    "Ajax":              ["ajax"],
    "PSV":               ["psv"],
    "Feyenoord":         ["feyenoord"],
    # Portugal
    "Benfica":           ["benfica", "slb"],
    "Porto":             ["porto", "fcp"],
    "Sporting CP":       ["sporting", "sporting cp"],
    # Argentina
    "Boca Juniors":      ["boca", "boca juniors", "xeneize"],
    "River Plate":       ["river", "river plate", "millonario"],
    "Racing":            ["racing club", "la academia"],
    "Independiente":     ["independiente"],
    "San Lorenzo":       ["san lorenzo"],
    "Estudiantes":       ["estudiantes"],
    "Lanus":             ["lanús", "lanus"],
    "Velez":             ["vélez", "velez"],
    "Huracan":           ["huracán", "huracan"],
    "Newells":           ["newell's", "newells"],
    "Central":           ["central", "rosario central"],
    "Talleres":          ["talleres"],
    # Brasil
    "Flamengo":          ["flamengo", "fla"],
    "Santos":            ["santos"],
    "Palmeiras":         ["palmeiras"],
    "Sao Paulo":         ["são paulo", "sao paulo", "spfc"],
    "Corinthians":       ["corinthians"],
    "Gremio":            ["grêmio", "gremio"],
    "Internacional":     ["internacional"],
    "Cruzeiro":          ["cruzeiro"],
    "Atletico Mineiro":  ["atlético mineiro", "atletico mineiro"],
    # Otros
    "Celtic":            ["celtic"],
    "Rangers":           ["rangers"],
    "Galatasaray":       ["galatasaray"],
    "Fenerbahce":        ["fenerbahçe", "fenerbahce"],
    "Besiktas":          ["beşiktaş", "besiktas"],
    "Anderlecht":        ["anderlecht"],
    "Club Brugge":       ["brugge", "club brugge"],
    "Shakhtar":          ["shakhtar"],
    "Dynamo Kyiv":       ["dynamo kyiv", "dynamo kiev"],
    "Red Bull Salzburg": ["salzburg", "rb salzburg"],
    "Chivas":            ["chivas", "chivas de guadalajara", "guadalajara"],
    # F1 / merchandising
    "Ferrari":           ["ferrari", "scuderia ferrari"],
    "McLaren":           ["mclaren"],
    "Mercedes-AMG":      ["mercedes-amg", "mercedes amg", "petronas"],
}

# ── Tipos de camiseta ───────────────────────────────────────────────────────
TIPOS: dict[str, list[str]] = {
    "Local":      ["home", "local", "titular"],
    "Visitante":  ["away", "away kit", "visitante"],
    "Tercera":    ["third", "tercera", "alternate"],
    "Arquero":    ["goalkeeper", "gk", "portero", "arquero"],
    "Retro":      ["retro", "vintage", "classic", "clásica", "clasica"],
    "Especial":   ["special", "special edition", "edición especial", "cup", "copa"],
    "Training":   ["training", "entrenamiento", "pre-match", "warm"],
}

# ── Regex de año / temporada ────────────────────────────────────────────────
_RE_SEASON       = re.compile(r"\b(20\d{2}[-/]20\d{2}|20\d{2}[-/]\d{2}|199\d[-/]20\d{2}|199\d[-/]\d{2})\b")
_RE_SHORT_SEASON = re.compile(r"\b(\d{2})/(\d{2})\b")
_RE_YEAR         = re.compile(r"\b(19[6-9]\d|20[0-2]\d)\b")


@dataclass
class ProductTag:
    equipo: str = "Desconocido"
    categoria: str = "Varios"   # Selecciones | Clubes | Shorts | Rompevientos | Varios
    anio: str = "sin_año"
    tipo: str = ""
    slug_carpeta: str = ""       # ruta final

    def build_path(self, use_prefix: bool = True) -> str:
        """
        Ruta plana: Categoria/Equipo/Año (o General si no hay año).
        Sin subcarpetas por tipo ni por álbum — compatible con datos existentes.
        """
        parts = []
        if use_prefix:
            parts.append(self.categoria)
        parts.append(_safe_name(self.equipo))
        parts.append(self.anio if self.anio != "sin_año" else config.NO_YEAR_FOLDER)
        self.slug_carpeta = "/".join(parts)
        return self.slug_carpeta


def _safe_name(s: str) -> str:
    """Elimina caracteres no válidos para nombres de carpeta."""
    s = re.sub(r'[<>:"/\\|?*]', "", s)
    return s.strip()


def _normalize(text: str) -> str:
    return normalize(text)


def _word_match(keyword: str, text: str) -> bool:
    return word_match(keyword, text)


def _best_entity_match(title: str, catalog: dict[str, list[str]]) -> tuple[str, int] | None:
    """
    Busca la mejor coincidencia en un catálogo.
    Gana la keyword más larga (más específica).
    """
    t = _normalize(title)
    best_name: str | None = None
    best_score = 0

    for nombre, keywords in catalog.items():
        candidates = [_normalize(nombre), *[_normalize(k) for k in keywords if k]]
        seen: set[str] = set()
        for kw in candidates:
            if kw in seen:
                continue
            seen.add(kw)
            if not _word_match(kw, t):
                continue
            score = len(kw)
            if t.startswith(kw):
                score += 10
            if score > best_score:
                best_score = score
                best_name = nombre

    if best_name is None:
        return None
    return best_name, best_score


def tag_product(title: str, use_prefix: bool = True) -> ProductTag:
    """
    Analiza el título de un producto y devuelve un ProductTag
    con equipo, categoría, año y tipo.
    """
    tag = ProductTag()
    t = _normalize(title)

    # 1. Detectar año / temporada (parser robusto con regla de siglo)
    season = normalize_season(title)
    if season:
        tag.anio = season

    # 2. Detectar tipo de camiseta
    for tipo_name, keywords in TIPOS.items():
        for kw in keywords:
            if kw and _word_match(kw, t):
                tag.tipo = tipo_name
                break
        if tag.tipo:
            break

    # 3. Categoría raíz: especial (Shorts, Rompevientos…) o Selecciones/Clubes
    special = detect_special_root_category(title)
    if special:
        tag.categoria = special
    else:
        sel_match = _best_entity_match(title, SELECCIONES)
        club_match = _best_entity_match(title, CLUBES)

        if sel_match and club_match:
            if sel_match[1] >= club_match[1]:
                tag.equipo, _ = sel_match
                tag.categoria = "Selecciones"
            else:
                tag.equipo, _ = club_match
                tag.categoria = "Clubes"
        elif sel_match:
            tag.equipo, _ = sel_match
            tag.categoria = "Selecciones"
        elif club_match:
            tag.equipo, _ = club_match
            tag.categoria = "Clubes"

    # 4. Equipo dentro de categorías especiales
    if tag.equipo == "Desconocido" and tag.categoria not in ("Selecciones", "Clubes", "Varios"):
        sel_match = _best_entity_match(title, SELECCIONES)
        club_match = _best_entity_match(title, CLUBES)
        if sel_match and club_match:
            tag.equipo = sel_match[0] if sel_match[1] >= club_match[1] else club_match[0]
        elif sel_match:
            tag.equipo, _ = sel_match
        elif club_match:
            tag.equipo, _ = club_match

    # 5. Fallback: extraer nombre del inicio del título
    if tag.equipo == "Desconocido":
        tag.equipo = _fallback_name_from_title(title)
        if tag.equipo != "Desconocido" and tag.categoria in ("Varios",):
            tag.categoria = "Clubes"

    # 6. Canonicalizar nombre de equipo (alias explícitos, conservador)
    tag.equipo = canonicalize_team(tag.equipo)

    tag.build_path(use_prefix)
    return tag


def _fallback_name_from_title(title: str) -> str:
    """
    Extrae un nombre legible del inicio del título, antes de año o tallas.
    Ej: 'Mercedes-AMG 2026 Petronas F1 POLO' → 'Mercedes-AMG Petronas F1'
    """
    cleaned = title.strip()
    cut = re.split(
        r"\b(19|20)\d{2}\b|\b\d{2}/\d{2}\b|\bS-|\bSIZE|\bJERSEY|\bSHIRT|\bPOLO|\bHOODIE|\bJACKET",
        cleaned,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    cut = re.sub(r"\s+", " ", cut).strip(" -/")
    if len(cut) >= 3:
        return _safe_name(cut)[:60]
    return "Desconocido"
