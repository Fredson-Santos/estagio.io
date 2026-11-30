"""Cursos para as landing pages /estagio/<curso> ("estágio pedagogia", "estágio enfermagem").

No Search Console, boa parte das buscas por área é por curso, que a taxonomia de áreas não cobre.
Uma vaga é do curso quando o título cita o curso, ou quando a descrição pede o curso
("cursando Pedagogia", "estudantes de Enfermagem"). Citação solta na descrição não conta:
"Administração, Economia, Engenharias..." aparece em centenas de vagas de outros cursos.

Os cursos são calculados uma vez, na ingestão, e gravados em jobs.courses ("|pedagogia|letras|").
Calcular na consulta (unaccent + regex na descrição) levava ~45s para as facetas.
"""
import re
import unicodedata

from sqlalchemy.sql.elements import ColumnElement

from app.db.models import Job

# slug → (nome, radical sem acento e em minúsculas)
COURSES: dict[str, tuple[str, str]] = {
    "pedagogia": ("Pedagogia", "pedagog"),
    "enfermagem": ("Enfermagem", "enfermag"),
    "farmacia": ("Farmácia", "farmac"),
    "arquitetura": ("Arquitetura", "arquitet"),
    "jornalismo": ("Jornalismo", "jornalis"),
    "engenharia-civil": ("Engenharia Civil", "engenharia civil"),
    "engenharia-de-producao": ("Engenharia de Produção", "engenharia de produc"),
    "engenharia-mecanica": ("Engenharia Mecânica", "engenharia mecanic"),
    "engenharia-eletrica": ("Engenharia Elétrica", "engenharia eletric"),
    "administracao": ("Administração", "administra"),
    "contabilidade": ("Contabilidade", "contab"),
    "economia": ("Economia", "economi"),
    "psicologia": ("Psicologia", "psicolog"),
    "veterinaria": ("Medicina Veterinária", "veterinar"),
    "quimica": ("Química", "quimic"),
    "letras": ("Letras", "letras"),
    "publicidade": ("Publicidade", "publicidade"),
    "comunicacao": ("Comunicação", "comunicac"),
    "logistica": ("Logística", "logistic"),
    "nutricao": ("Nutrição", "nutric"),
    "educacao-fisica": ("Educação Física", "educacao fisica"),
    "biomedicina": ("Biomedicina", "biomedic"),
    "fisioterapia": ("Fisioterapia", "fisioterap"),
    "servico-social": ("Serviço Social", "servico social"),
}

# Frases que indicam o curso exigido na descrição
_REQUIREMENT = r"(cursando|graduacao em|graduando em|estudantes? de|curso de|superior em)[^.;]{0,40}"
_DESCRIPTION_RES = {slug: re.compile(_REQUIREMENT + re.escape(stem)) for slug, (_, stem) in COURSES.items()}


def _normalize(text: str | None) -> str:
    text = unicodedata.normalize("NFD", text or "")
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower()


def match_courses(title: str | None, description: str | None) -> list[str]:
    """Slugs dos cursos da vaga, pelo título ou pelo curso pedido na descrição."""
    t = _normalize(title)
    d = _normalize(description)
    return [
        slug
        for slug, (_, stem) in COURSES.items()
        if stem in t or _DESCRIPTION_RES[slug].search(d)
    ]


def encode_courses(slugs: list[str]) -> str | None:
    """Formato da coluna jobs.courses: "|pedagogia|letras|" (LIKE '%|pedagogia|%' funciona em qualquer banco)."""
    return f"|{'|'.join(slugs)}|" if slugs else None


def decode_courses(value: str | None) -> list[str]:
    return [s for s in (value or "").split("|") if s]


def course_condition(slug: str) -> ColumnElement[bool]:
    return Job.courses.like(f"%|{slug}|%")
