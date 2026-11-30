from app.services.courses import decode_courses, encode_courses, match_courses


def test_match_by_title_ignoring_accents():
    assert match_courses("Estágio em Farmácia Hospitalar", "") == ["farmacia"]
    assert "engenharia-civil" in match_courses("ESTÁGIO ENGENHARIA CIVIL - OBRAS", None)


def test_match_by_course_required_in_description():
    desc = "Requisitos: estar cursando Pedagogia a partir do 3º semestre."
    assert match_courses("Estagiário Educação Infantil", desc) == ["pedagogia"]
    assert match_courses("Estágio", "Estudantes de Enfermagem ou Nutrição") == ["enfermagem", "nutricao"]


def test_loose_mentions_in_description_do_not_count():
    desc = "Áreas: Pedagogia, Letras, Administração. Benefícios: vale transporte."
    assert match_courses("Estágio Atendimento", desc) == []


def test_encode_decode():
    assert encode_courses(["pedagogia", "letras"]) == "|pedagogia|letras|"
    assert encode_courses([]) is None
    assert decode_courses("|pedagogia|letras|") == ["pedagogia", "letras"]
    assert decode_courses(None) == []
