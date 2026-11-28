"""Classificação de áreas de vagas via regex.

Mapeia palavras-chave do texto para códigos de área e, destes, para a
taxonomia do estagio_shared (JobArea enum).
"""
import re
from typing import Dict, List

from estagio_shared.taxonomy import JobArea

REGEX_AREA_PATTERNS: list[tuple[str, list[str]]] = [
    ("IT", [r"\bti\b", r"\bsoftware\b", r"\bdesenvolv", r"\bprogramaç", r"\bweb\b", r"\bcloud\b", r"\bdevops\b", r"\bsistemas\b", r"\btecnologia\b", r"\binformática\b"]),
    ("DATA", [r"\bdados\b", r"\bdata\b", r"\banalytics\b", r"\bintelligence\b", r"\bbi\b", r"\bpower bi\b", r"\bsql\b", r"\bia\b", r"\bmachine learning\b"]),
    ("ENGINEERING", [r"\bengenhar", r"\beng\b", r"\bprojetos industriais\b", r"\bautomação\b", r"\bmanutenção industrial\b", r"\bobras\b", r"\belétrica\b", r"\bmecânica\b", r"\bcivil\b", r"\bquímica\b"]),
    ("MARKETING", [r"\bmarketing\b", r"\bcomunicação\b", r"\bmídias\b", r"\bmidias\b", r"\bbranding\b", r"\bseo\b", r"\bconteúdo\b", r"\bredes sociais\b"]),
    ("FINANCE", [r"\bfinan", r"\bcontáb", r"\bcontab", r"\btesouraria\b", r"\bauditoria\b", r"\bcontroladoria\b", r"\bfiscal\b", r"\bcrédito\b", r"\bcobrança\b"]),
    ("BUSINESS", [r"\badministra", r"\badm\b", r"\bcompras\b", r"\bcomercial\b", r"\bvendas\b", r"\bnegócios\b", r"\bnegocios\b", r"\bconsultoria\b", r"\bplanejamento\b", r"\batendimento\b"]),
    ("HUMAN_RESOURCES", [r"\brecursos humanos\b", r"\brh\b", r"\bgestão de pessoas\b", r"\bpeople\b", r"\btalentos\b", r"\bdepartamento pessoal\b", r"\bdp\b"]),
    ("DESIGN", [r"\bdesign\b", r"\bux\b", r"\bui\b", r"\bproduto\b", r"\bgrafico\b", r"\bgráfico\b"]),
    ("LEGAL", [r"\bdireito\b", r"\bjurídic\b", r"\bjuridico\b", r"\bcompliance\b"]),
    ("OPERATIONS", [r"\blogística\b", r"\blogistica\b", r"\boperaç", r"\bsupply chain\b", r"\boperacion\b", r"\balmoxarifado\b", r"\bprodução\b"]),
]

_AREA_MAP: Dict[str, JobArea] = {
    "IT": JobArea.TI_SOFTWARE,
    "DATA": JobArea.DADOS,
    "ENGINEERING": JobArea.ENGENHARIA_OUTRAS,
    "OPERATIONS": JobArea.OUTROS,
    "MARKETING": JobArea.MARKETING,
    "FINANCE": JobArea.FINANCAS,
    "BUSINESS": JobArea.NEGOCIOS,
    "HUMAN_RESOURCES": JobArea.RH,
    "LEGAL": JobArea.DIREITO,
    "DESIGN": JobArea.DESIGN,
}

ALLOWED_AREAS = list(_AREA_MAP.keys())


def _map_area_code(code: str) -> JobArea:
    return _AREA_MAP.get(code.upper(), JobArea.OUTROS)


def regex_fallback_classify(text: str) -> List[str]:
    if not text:
        return []
    text_lower = text.lower()
    areas: List[str] = []
    for area_code, patterns in REGEX_AREA_PATTERNS:
        for p in patterns:
            if re.search(p, text_lower):
                if area_code not in areas:
                    areas.append(area_code)
                break
    return areas
