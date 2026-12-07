"""Carregamento em lote dos relacionamentos de obras.

As listagens de fragmentos, compilações e do Acervo acessam sempre os mesmos
relacionamentos: a obra específica de cada recurso, seus autores e a
jurisdição. Sem ``selectinload`` em cadeia, cada linha dispara novas consultas
(N+1). Este módulo concentra a lista para que os três repositórios carreguem
exatamente o mesmo grafo.
"""

from sqlalchemy.orm import selectinload

from src.domains import (
    AcademicMonograph,
    AudioDocument,
    Author,
    Authorship,
    AudiovisualDocument,
    BibliographicResource,
    CartographicDocument,
    CaseLaw,
    CorrespondenceMonograph,
    EditorialMonograph,
    JournalArticle,
    Magazine,
    MiscDigitalDocument,
    MonographicProceedings,
    MusicalScore,
    NewspaperArticle,
    Patent,
    PeriodicalCollection,
    PeriodicalProceedings,
    Statute,
    ThreeDimensionalDocument,
    VisualDocument,
)

_WORK_MODELS = (
    EditorialMonograph,
    AcademicMonograph,
    CorrespondenceMonograph,
    PeriodicalCollection,
    Magazine,
    JournalArticle,
    NewspaperArticle,
    MonographicProceedings,
    PeriodicalProceedings,
    Patent,
    Statute,
    CaseLaw,
    AudiovisualDocument,
    AudioDocument,
    VisualDocument,
    ThreeDimensionalDocument,
    CartographicDocument,
    MusicalScore,
    MiscDigitalDocument,
)

_PARTIAL_WORK_MODELS = (
    EditorialMonograph,
    AcademicMonograph,
    CorrespondenceMonograph,
    PeriodicalCollection,
    JournalArticle,
    NewspaperArticle,
    MonographicProceedings,
    PeriodicalProceedings,
    AudioDocument,
    MusicalScore,
)

# A convenção de ``WorkMixin.bibliographic_resource`` usa o nome da tabela
# sem o plural para o ``back_populates``.
_WORK_RELATIONSHIPS = tuple(
    getattr(BibliographicResource, model.__tablename__.removesuffix('s'))
    for model in _WORK_MODELS
)


def work_models() -> tuple:
    """Modelos concretos de obra, para buscas por colunas em SQL."""
    return _WORK_MODELS


def _authors_root():
    return selectinload(
        BibliographicResource.authorships
    ).selectinload(
        Authorship.author
    ).selectinload(
        Author.jurisdiction
    )


def _authors_path(path):
    return path.selectinload(
        BibliographicResource.authorships
    ).selectinload(
        Authorship.author
    ).selectinload(
        Author.jurisdiction
    )


def _add_works(options: list, path) -> None:
    options.extend(
        path.selectinload(relationship)
        for relationship in _WORK_RELATIONSHIPS
    )


def related_resource_options(path) -> tuple:
    """Opções para carregar um ``BibliographicResource`` ligado por ``path``."""
    options = [path, _authors_path(path)]
    _add_works(options, path)
    return tuple(options)


def root_resource_options() -> tuple:
    """Opções para a consulta raiz de ``BibliographicResource``.

    Além das obras específicas e dos autores, carrega antecipadamente o pai de
    cada obra parcial e o trabalho específico desse pai — ambos usados pela
    formatação de referências depois que a sessão é encerrada.
    """
    options = [_authors_root()]
    options.extend(
        selectinload(relationship) for relationship in _WORK_RELATIONSHIPS
    )
    for model in _PARTIAL_WORK_MODELS:
        relationship = getattr(
            BibliographicResource,
            model.__tablename__.removesuffix('s'),
        )
        parent = selectinload(relationship).selectinload(
            model.parent_bibliographic_resource
        )
        options.append(parent)
        options.append(_authors_path(parent))
        _add_works(options, parent)
    return tuple(options)
