"""As listagens em lote não podem disparar consultas proporcionais às linhas."""

from sqlalchemy import event
from sqlalchemy.orm import Session

from src.db import Base
from src.db.sqlite_runtime import create_sqlite_engine
from src.domains import (
    Author,
    Authorship,
    BibliographicResource,
    Compilation,
    CompilationWork,
    EditorialMonograph,
    Fragment,
)
from src.repositories.compilation_repository import CompilationRepository
from src.repositories.fragment_repository import FragmentRepository
from src.repositories.work_repository import WorkRepository


def _seed(engine, work_count: int) -> None:
    with Session(engine) as session:
        parent = BibliographicResource(
            editorial_monograph=EditorialMonograph(title='Obra principal')
        )
        session.add(parent)
        session.flush()

        compilation = Compilation(name='Compilação completa')
        session.add(compilation)
        session.flush()

        for index in range(work_count):
            author = Author(
                given_names=f'Nome {index}',
                last_name=f'Sobrenome {index}',
                given_names_initials=f'N{index}.',
                last_name_initial='S.',
            )
            resource = BibliographicResource(
                editorial_monograph=EditorialMonograph(
                    title=f'Obra {index}',
                    is_partial=True,
                    parent_bibliographic_resource_id=parent.id,
                ),
                authorships=[Authorship(author=author)],
            )
            session.add(resource)
            session.flush()
            session.add(Fragment(
                fragment_type='quote',
                excerpt=f'Trecho {index}',
                bib_res_id=resource.id,
                location_type='Página',
                location_value='1',
            ))
            session.add(CompilationWork(
                compilation_id=compilation.id,
                bib_res_id=resource.id,
                position=index,
            ))
        session.commit()


def _count_selects(engine, action) -> int:
    statements = []

    def before_cursor_execute(
        _connection, _cursor, statement, _parameters, _context, _executemany
    ):
        if statement.lstrip().upper().startswith('SELECT'):
            statements.append(statement)

    event.listen(engine, 'before_cursor_execute', before_cursor_execute)
    try:
        with Session(engine) as session:
            action(session)
    finally:
        event.remove(engine, 'before_cursor_execute', before_cursor_execute)
    return len(statements)


def _measure(work_count: int) -> dict[str, int]:
    engine = create_sqlite_engine('sqlite://')
    try:
        Base.metadata.create_all(bind=engine)
        _seed(engine, work_count)
        return {
            'works': _count_selects(
                engine,
                lambda session: WorkRepository(session).list_works(),
            ),
            'fragments': _count_selects(
                engine,
                lambda session: FragmentRepository(session).list_fragments(),
            ),
            'compilations': _count_selects(
                engine,
                lambda session: CompilationRepository(session).list_compilations(),
            ),
        }
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_listings_do_not_emit_n_plus_one_queries():
    few = _measure(2)
    many = _measure(6)

    assert many == few
