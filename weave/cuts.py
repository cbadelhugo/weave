"""`weave analyze-cuts` — detecta segmentos a eliminar con heurísticas locales.

Tres niveles de agresividad: conservative · balanced (default) · aggressive.
Cada nivel ajusta thresholds y amplía patrones detectados.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict, field
from pathlib import Path

from .transcribe import Transcript, Segment

# Muletillas base (todos los niveles)
MULETILLAS_BASE = [
    r"\beh+\b", r"\bem+\b", r"\bah+\b", r"\bmm+\b", r"\bo sea\b", r"\bsabes\b",
    r"\bcomo que\b", r"\bdigamos\b", r"\bbueno\b(?!\s+(día|tarde|noche))",
    r"\bentonces\b(?=[\s,])", r"\bpues\b", r"\bya\b(?=\s)", r"\bno\?\s*$",
    r"\bverdad\?\s*$", r"\bcierto\?\s*$",
]
# Muletillas extendidas (solo en agresivo)
MULETILLAS_EXTRA = [
    r"\btipo\b", r"\bla verdad\b", r"\ben plan\b", r"\bla cosa es\b",
    r"\bel tema es\b", r"\blo que pasa\b", r"\beste\.\.\.", r"\bo séase\b",
    r"\bquiero decir\b", r"\bes decir\b(?=\s)", r"\bmás bien\b",
    r"\bnada\b(?=\s*$)", r"\by tal\b", r"\by todo eso\b", r"\by eso\b(?=[\s,])",
    r"\bclaro\b(?=[\s,])",
]

# Patrones de "Zoom chatter" — contenido propio de la llamada en vivo,
# no útil para YouTube. Cuando uno de estos aparece en un segmento, marca
# el segmento ENTERO para eliminación (no es muletilla, es un trozo a sacar).
ZOOM_CHATTER_PATTERNS = [
    # Chat / comentarios en vivo
    r"\b(en|al)\s+(el\s+)?chat\b",
    r"\bpongan\s+.{0,30}\b(chat|comentarios)\b",
    r"\bescriban(me)?\b",
    r"\bcoment(en|án)dome\b",
    r"\b(d[eé]jen|escriban)\s+.{0,20}\b(chat|coment)",
    r"\breacci(o|ó)n(es)?\s+.{0,15}\bchat\b",

    # Saludos grupales / bienvenidas
    r"\bbienvenid[oa]s?\b",
    r"\b(buenos|buenas)\s+(d[ií]as|tardes|noches)\b",
    r"\bhola\s+a\s+(todos|todas|tod[xe]s)\b",
    r"\b(gracias por|gracias a)\s+.{0,15}(conectarse|venir|estar aqu[ií]|acompa[ñn]ar)",

    # Verificaciones técnicas
    r"\bme\s+(escuchan|oyen|ven)\b",
    r"\b(no\s+te|no\s+los?)\s+(oigo|escucho|veo)\b",
    r"\bno\s+se\s+(escucha|oye|ve)\b",
    r"\b(se|me)\s+(escucha|oye|ve)\s+(bien|mal|nada|algo|raro)?\b",
    r"\bse\s+(me\s+)?(escucha|oye|ve)\b",
    r"\bse\s+(corta|cort[óo]|congel[oó])\b",
    r"\b(activen|prendan?|enciendan|abran)\s+.{0,15}\b(c[áa]mara|micr[oó]fono|micro)\b",
    r"\bmute(ado|arme)?\b",
    r"\b(audio|micro|c[áa]mara)\s+est[áa]\s+(bien|fallando|cortado)",

    # Compartir pantalla / audio (típico de "no estás compartiendo audio")
    r"\bno\s+(est[áa]s?|estamos?)\s+compartiendo\s+(audio|pantalla|sonido)\b",
    r"\b(est[áa]s?|estamos?)\s+compartiendo\s+(audio|pantalla|sonido)\b",
    r"\b(comparte|comparten|compartan|compartir|comparti[éeí]ndo)\s+(audio|pantalla|sonido|el\s+sonido)",
    r"\bpuedes?\s+compartir\s+(audio|pantalla|sonido)",
    r"\b(se\s+)?ve\s+(la\s+)?pantalla\b",
    r"\b(no\s+)?(veo|vemos)\s+(la\s+)?pantalla\b",

    # Cierre de llamada / despedidas en bucle
    r"\bchao\s+chao\b",
    r"\bnos\s+vemos\s+(pronto|luego|en\s+un)",
    r"\bhasta\s+(luego|pronto|la\s+pr[óo]xima)\b",
    r"\bgracias\s+por\s+(venir|conectarse|acompa[ñn]arnos|estar)",

    # Esperas
    r"\b(vamos\s+a|d[ée]jenme|d[ée]nme|esperen)\s+(un|unos)?\s*(segundo|momento|minuto)",
    r"\bmientras\s+(llega|llegan|se\s+(conecta|conectan)|esperamos|empezamos)",
    r"\b(estamos\s+)?esperando\s+a\s+que\s+",
    r"\bm[áa]s\s+gente\s+se\s+(va\s+a\s+)?conect",

    # Referencias a la grabación / participantes en vivo
    r"\blos\s+que\s+est[áa]n\s+(en\s+vivo|aqu[ií]|conectad[oa]s)",
    r"\b(esto\s+)?se\s+(va\s+a\s+)?graba(r|ndo)\b",
    r"\bse\s+queda(n|r[áa]n?)\s+despu[eé]s\b",
    r"\bcompartan\s+.{0,15}\b(link|enlace)",
    r"\b(suban|alcen)\s+la\s+mano\b",
    r"\bquienes\s+son\s+(nuevas?|nuevos?)\b",
    r"\b(presenten|present[áa]ndose)\s+.{0,20}\bchat\b",

    # Llamadas a interacción de llamada
    r"\b(d[ée]nme|p[óo]nganme)\s+un\s+(coraz[oó]n|like|emoji)",
    r"\bcoment[ae]n?\s+.{0,15}(qui[eé]n|d[oó]nde|c[oó]mo).{0,15}\bson\b",
]
ZOOM_CHATTER_RE = re.compile("|".join(ZOOM_CHATTER_PATTERNS), re.IGNORECASE)


# Patrones de arranque en falso (todos los niveles)
FALSE_START_BASE = [
    r"^(no,?\s+)?perdón[,.]",
    r"^(no,?\s+)?espera[,.]",
    r"^a ver[,.]",
    r"^digo[,.]",
    r"^mejor dicho[,.]",
    r"^o sea[,.]",
]
# Patrones extendidos (solo agresivo)
FALSE_START_EXTRA = [
    r"^entonces[,.]?\s+(eh|este|emm?|bueno)",
    r"^bueno[,.]?\s+(eh|este|emm?)",
    r"^y nada[,.]",
    r"^en fin[,.]",
    r"^ya[,.]",
    r"^vale[,.]",
    r"^okay[,.]",
    r"^pues nada[,.]",
]


@dataclass
class AggressionProfile:
    """Parámetros que controlan qué tan agresivo es el corte."""
    name: str
    min_pause: float                 # gap mínimo entre segmentos para considerarlo corte
    pause_pad: float                 # padding alrededor de la pausa para no cortar respiraciones
    muletilla_max_duration: float    # un segmento es "muletilla" si dura ≤ esto y casi solo tiene muletillas
    muletilla_max_useful_words: int  # palabras útiles máximas tras quitar muletillas
    muletillas: list[str] = field(default_factory=list)
    false_starts: list[str] = field(default_factory=list)
    detect_low_density: bool = False  # segmentos cortos con baja densidad léxica
    low_density_max_duration: float = 2.0
    low_density_max_unique: int = 3
    detect_zoom_chatter: bool = False  # patrones específicos de llamada Zoom
    zoom_chatter_extend_neighbors: bool = False  # también cortar vecinos inmediatos si están relacionados


CONSERVATIVE = AggressionProfile(
    name="conservative",
    min_pause=2.5, pause_pad=0.2,
    muletilla_max_duration=1.0, muletilla_max_useful_words=1,
    muletillas=MULETILLAS_BASE,
    false_starts=FALSE_START_BASE,
)

BALANCED = AggressionProfile(
    name="balanced",
    min_pause=1.5, pause_pad=0.15,
    muletilla_max_duration=1.5, muletilla_max_useful_words=2,
    muletillas=MULETILLAS_BASE,
    false_starts=FALSE_START_BASE,
)

AGGRESSIVE = AggressionProfile(
    name="aggressive",
    min_pause=0.6, pause_pad=0.08,
    muletilla_max_duration=2.5, muletilla_max_useful_words=3,
    muletillas=MULETILLAS_BASE + MULETILLAS_EXTRA,
    false_starts=FALSE_START_BASE + FALSE_START_EXTRA,
    detect_low_density=True,
    low_density_max_duration=2.2,
    low_density_max_unique=3,
    detect_zoom_chatter=True,
    zoom_chatter_extend_neighbors=True,
)

PROFILES = {"conservative": CONSERVATIVE, "balanced": BALANCED, "aggressive": AGGRESSIVE}


@dataclass
class Cut:
    """Un tramo a eliminar del video."""
    start: float          # segundo de inicio del corte
    end: float            # segundo de fin del corte
    reason: str           # categoría: "pause" | "muletilla" | "repetition" | "false_start" | "short_utterance"
    detail: str = ""      # detalle humano para reporte

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass
class CutAnalysis:
    cuts: list[Cut]
    original_duration: float
    cut_duration: float
    final_duration: float

    @property
    def reduction_pct(self) -> float:
        return (self.cut_duration / self.original_duration * 100) if self.original_duration else 0.0

    def to_dict(self) -> dict:
        return {
            "cuts": [asdict(c) for c in self.cuts],
            "original_duration": self.original_duration,
            "cut_duration": self.cut_duration,
            "final_duration": self.final_duration,
            "reduction_pct": self.reduction_pct,
        }


def _detect_long_pauses(segments: list[Segment], profile: AggressionProfile) -> list[Cut]:
    """Pausas >min_gap segundos entre segmentos."""
    cuts: list[Cut] = []
    for prev, curr in zip(segments, segments[1:]):
        gap = curr.start - prev.end
        if gap >= profile.min_pause:
            cuts.append(Cut(
                start=prev.end + profile.pause_pad,
                end=curr.start - profile.pause_pad,
                reason="pause",
                detail=f"pausa de {gap:.1f}s",
            ))
    return cuts


def _detect_muletillas(segments: list[Segment], profile: AggressionProfile) -> list[Cut]:
    """Segmentos cortos cuyo contenido es esencialmente muletilla."""
    muletilla_re = re.compile("|".join(profile.muletillas), re.IGNORECASE)
    cuts: list[Cut] = []
    for s in segments:
        text = s.text.strip().lower()
        if not text:
            continue
        cleaned = muletilla_re.sub("", text)
        cleaned = re.sub(r"[^\w\s]", "", cleaned).strip()
        if ((s.end - s.start) <= profile.muletilla_max_duration
                and len(cleaned.split()) <= profile.muletilla_max_useful_words
                and muletilla_re.search(text)):
            cuts.append(Cut(start=s.start, end=s.end, reason="muletilla",
                            detail=f'"{s.text.strip()}"'))
    return cuts


def _detect_false_starts(segments: list[Segment], profile: AggressionProfile) -> list[Cut]:
    """Arranques en falso al inicio de un segmento. Solo recorta el inicio, no todo."""
    fs_re = re.compile("|".join(profile.false_starts), re.IGNORECASE)
    cuts: list[Cut] = []
    for s in segments:
        text = s.text.strip()
        m = fs_re.search(text)
        if not m:
            continue
        # Si el match cubre prácticamente todo el segmento, lo cortamos entero
        if m.end() >= len(text) * 0.7:
            cuts.append(Cut(start=s.start, end=s.end, reason="false_start",
                            detail=f'"{text}"'))
        else:
            # Estimar cuánto del segmento ocupa el match (proporcional a caracteres)
            frac = m.end() / len(text)
            cut_end = s.start + (s.end - s.start) * frac
            cuts.append(Cut(start=s.start, end=cut_end, reason="false_start",
                            detail=f'arranque "{text[:m.end()]}…"'))
    return cuts


def _detect_low_density(segments: list[Segment], profile: AggressionProfile) -> list[Cut]:
    """Segmentos cortos con muy pocas palabras únicas — divagaciones cortas."""
    cuts: list[Cut] = []
    for s in segments:
        text = s.text.strip().lower()
        duration = s.end - s.start
        if duration > profile.low_density_max_duration or not text:
            continue
        words = re.findall(r"\w+", text)
        if not words:
            continue
        unique = set(words)
        if len(unique) <= profile.low_density_max_unique and len(words) >= 1:
            # Saltar si tiene contenido sustantivo (palabras de 5+ letras únicas)
            substantive = [w for w in unique if len(w) >= 5]
            if len(substantive) <= 1:
                cuts.append(Cut(start=s.start, end=s.end, reason="low_density",
                                detail=f'"{s.text.strip()}"'))
    return cuts


def _detect_zoom_chatter(segments: list[Segment], extend_neighbors: bool = True) -> list[Cut]:
    """Detecta segmentos típicos de llamada Zoom (bienvenidas, esperas, chat, técnico).

    Si extend_neighbors=True, también marca el segmento inmediatamente anterior y siguiente
    si están muy cerca (<2s) — porque el chatter de Zoom suele venir en clusters.
    """
    flagged: set[int] = set()
    matches: list[tuple[int, str]] = []
    for i, s in enumerate(segments):
        text = s.text.strip()
        m = ZOOM_CHATTER_RE.search(text)
        if m:
            flagged.add(i)
            matches.append((i, m.group(0)))

    if extend_neighbors:
        more = set()
        for i in flagged:
            # vecino anterior si está cerca
            if i > 0:
                gap_prev = segments[i].start - segments[i-1].end
                if gap_prev <= 2.0:
                    more.add(i - 1)
            # vecino siguiente
            if i < len(segments) - 1:
                gap_next = segments[i+1].start - segments[i].end
                if gap_next <= 2.0:
                    more.add(i + 1)
        flagged |= more

    cuts: list[Cut] = []
    matches_dict = dict(matches)
    for i in flagged:
        s = segments[i]
        hint = matches_dict.get(i)
        detail = f'patrón Zoom: "{hint}"' if hint else f'arrastre: "{s.text.strip()[:50]}…"'
        cuts.append(Cut(start=s.start, end=s.end, reason="zoom_chatter", detail=detail))
    return cuts


def _detect_repetitions(segments: list[Segment]) -> list[Cut]:
    """Repeticiones consecutivas: el siguiente segmento empieza igual que el anterior."""
    cuts: list[Cut] = []
    for prev, curr in zip(segments, segments[1:]):
        a = prev.text.strip().lower()
        b = curr.text.strip().lower()
        if not a or not b:
            continue
        # primeras 4 palabras
        a4 = " ".join(a.split()[:4])
        b4 = " ".join(b.split()[:4])
        if a4 == b4 and len(a4) > 8:
            # quitamos el anterior (cortado / falsa toma)
            cuts.append(Cut(
                start=prev.start,
                end=prev.end,
                reason="repetition",
                detail=f'repite "{a4}…"',
            ))
    return cuts


def _merge_overlapping(cuts: list[Cut]) -> list[Cut]:
    """Combina cuts que se solapan o tocan en uno solo."""
    if not cuts:
        return []
    cuts = sorted(cuts, key=lambda c: c.start)
    merged: list[Cut] = [cuts[0]]
    for c in cuts[1:]:
        last = merged[-1]
        if c.start <= last.end:
            # solape
            if c.end > last.end:
                last.end = c.end
            # consolidamos reason si difiere
            if c.reason != last.reason and last.reason != "mixed":
                last.reason = "mixed"
                last.detail = f"{last.detail} + {c.detail}"
        else:
            merged.append(c)
    return merged


def analyze(transcript: Transcript, profile: AggressionProfile | str = BALANCED) -> CutAnalysis:
    """Corre todas las heurísticas según el perfil de agresividad."""
    if isinstance(profile, str):
        profile = PROFILES[profile]
    segments = transcript.segments
    all_cuts: list[Cut] = []
    all_cuts += _detect_long_pauses(segments, profile)
    all_cuts += _detect_muletillas(segments, profile)
    all_cuts += _detect_false_starts(segments, profile)
    all_cuts += _detect_repetitions(segments)
    if profile.detect_low_density:
        all_cuts += _detect_low_density(segments, profile)
    if profile.detect_zoom_chatter:
        all_cuts += _detect_zoom_chatter(segments, profile.zoom_chatter_extend_neighbors)
    merged = _merge_overlapping(all_cuts)
    cut_total = sum(c.duration for c in merged)
    return CutAnalysis(
        cuts=merged,
        original_duration=transcript.duration,
        cut_duration=cut_total,
        final_duration=transcript.duration - cut_total,
    )


def write_analysis(analysis: CutAnalysis, out_path: Path) -> None:
    out_path.write_text(json.dumps(analysis.to_dict(), ensure_ascii=False, indent=2))
