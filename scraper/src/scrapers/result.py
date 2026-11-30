"""Resultado de um scraper: as vagas válidas e o que o ETL precisa saber da coleta."""


class ScrapedJobs(list):
    """Lista de vagas válidas com métricas da coleta.

    - raw: vagas recebidas da origem antes da validação
    - complete: a coleta leu a listagem inteira (todas as páginas, sem erro nem limite).
      Só com coleta completa é seguro fechar no backend as vagas que deixaram de aparecer;
      uma coleta parcial faria vagas abertas parecerem encerradas.

    É uma lista para que quem só precisa das vagas continue tratando o retorno como lista.
    """

    def __init__(self, jobs=(), *, raw: int = 0, complete: bool = False):
        super().__init__(jobs)
        self.raw = raw
        self.complete = complete


def is_complete(jobs) -> bool:
    return bool(getattr(jobs, "complete", False))


def raw_count(jobs) -> int:
    return int(getattr(jobs, "raw", len(jobs)))
