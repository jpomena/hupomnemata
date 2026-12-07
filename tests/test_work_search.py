"""Busca de obras, paleta e checagem de DOI não carregam o acervo inteiro."""

from sqlalchemy import event

from src.db import db as db_module
from src.domains import (
    Author,
    Authorship,
    BibliographicResource,
    EditorialMonograph,
    Fragment,
)
from src.repositories.work_repository import WorkRepository
from src.services.fragment_service import FragmentService
from src.services.metadata_service import IdentifierType, check_local_duplicate
from src.services.work_service import WorkService


def _add_work(session, title, author=None, **fields):
    resource = BibliographicResource(
        editorial_monograph=EditorialMonograph(title=title, **fields),
    )
    if author is not None:
        given_names, last_name = author
        resource.authorships.append(Authorship(author=Author(
            given_names=given_names,
            last_name=last_name,
            given_names_initials=given_names[0],
            last_name_initial=last_name[0],
        )))
    session.add(resource)
    session.flush()
    return resource.id


def _count_selects(engine, action):
    statements = []

    def before_cursor_execute(
        _connection, _cursor, statement, _parameters, _context, _executemany
    ):
        if statement.lstrip().upper().startswith('SELECT'):
            statements.append(statement)

    event.listen(engine, 'before_cursor_execute', before_cursor_execute)
    try:
        action()
    finally:
        event.remove(engine, 'before_cursor_execute', before_cursor_execute)
    return len(statements)


def test_search_works_filters_and_limits_in_sql(clean_db):
    with db_module.SessionLocal() as session:
        ids = [_add_work(session, f'Pesquisável {index}') for index in range(5)]
        session.commit()

    with db_module.SessionLocal() as session:
        repository = WorkRepository(session)
        assert repository.search_works('PESQUISÁVEL', limit=2) == [
            (ids[4], 'Pesquisável 4'),
            (ids[3], 'Pesquisável 3'),
        ]
        assert repository.search_works('') == []


def test_search_works_query_count_does_not_grow_with_the_corpus(clean_db):
    with db_module.SessionLocal() as session:
        for index in range(3):
            _add_work(session, f'Obra {index}')
        session.commit()
    few = _count_selects(
        clean_db, lambda: WorkService().search_works('Obra')
    )

    with db_module.SessionLocal() as session:
        for index in range(30):
            _add_work(session, f'Outra obra {index}')
        session.commit()
    many = _count_selects(
        clean_db, lambda: WorkService().search_works('Obra')
    )

    assert many == few


def test_check_local_duplicate_matches_doi_field_only(clean_db):
    with db_module.SessionLocal() as session:
        doi_id = _add_work(session, 'Obra com DOI', doi='10.1234/abc')
        _add_work(
            session,
            'Obra só com URL',
            url='https://doi.org/10.5555/url',
        )
        session.commit()

    assert check_local_duplicate(
        IdentifierType.DOI, '10.1234/ABC'
    ) == (doi_id, 'Obra com DOI')
    assert check_local_duplicate(IdentifierType.DOI, '10.5555/url') is None


def test_palette_search_matches_display_year(clean_db):
    with db_module.SessionLocal() as session:
        _add_work(session, 'Vigiar e Punir', display_year='1975')
        session.commit()

    hits = WorkService().search_palette_works('1975')
    assert [hit.specific_work.title for hit in hits] == ['Vigiar e Punir']


def test_palette_search_matches_authors_and_fragments_in_sql(clean_db):
    with db_module.SessionLocal() as session:
        recent_id = _add_work(
            session, 'Obra recente', author=('Ana', 'Silva')
        )
        for index in range(12):
            _add_work(session, f'Obra {index}')
        session.add(Fragment(
            fragment_type='quote',
            excerpt='Trecho sobre memória',
            bib_res_id=recent_id,
            location_type='Página',
            location_value='1',
        ))
        session.commit()

    assert len(WorkService().search_palette_works('', limit=5)) == 5
    author_hits = WorkService().search_palette_works('SILVA', limit=5)
    assert [hit.specific_work.title for hit in author_hits] == ['Obra recente']
    fragments = FragmentService().search_fragments('MEMÓRIA')
    assert [record['excerpt'] for record in fragments] == [
        'Trecho sobre memória'
    ]
