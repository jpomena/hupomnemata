"""Item 5 da auditoria: navegação conta sem carregar o acervo inteiro."""

from src.controllers.core_controller import CoreController
from src.db.db import SessionLocal
from src.domains import (
    BibliographicResource,
    Compilation,
    CompilationWork,
    EditorialMonograph,
    Fragment,
    Magazine,
)
from src.services import CompilationService, FragmentService, WorkService


def _seed():
    with SessionLocal() as session:
        work = BibliographicResource(
            editorial_monograph=EditorialMonograph(title='Obra')
        )
        magazine = BibliographicResource(
            magazine=Magazine(title='Revista')
        )
        session.add_all([work, magazine])
        session.flush()
        session.add(Fragment(
            bib_res_id=work.id,
            excerpt='Trecho',
            fragment_type='quote',
        ))
        compilation = Compilation(name='Caderno')
        session.add(compilation)
        session.flush()
        session.add(CompilationWork(
            compilation_id=compilation.id,
            bib_res_id=work.id,
            position=0,
        ))
        session.commit()
        return work.id, compilation.id


def _controller():
    controller = CoreController.__new__(CoreController)
    controller.service = WorkService()
    controller.fragment_service = FragmentService()
    controller.compilation_service = CompilationService()
    return controller


def _fail(*_args, **_kwargs):
    raise AssertionError('a navegação carregou a lista completa')


def test_sidebar_data_uses_counts_and_invalidates_cache(clean_db, monkeypatch):
    _, compilation_id = _seed()
    controller = _controller()
    monkeypatch.setattr(controller.service, 'list_works', _fail)
    monkeypatch.setattr(controller.fragment_service, 'list_fragments', _fail)
    monkeypatch.setattr(
        controller.compilation_service, 'list_compilations', _fail
    )

    data = controller.sidebar_data()
    assert data.works == 1
    assert data.fragments == 1
    assert data.compilations == [(compilation_id, 'Caderno')]

    original_count = controller.service.count_works
    calls = []

    def counting():
        calls.append(1)
        return original_count()

    monkeypatch.setattr(controller.service, 'count_works', counting)
    controller._invalidate_navigation_cache()
    controller.sidebar_data()
    controller.sidebar_data()
    assert len(calls) == 1

    controller._invalidate_navigation_cache()
    controller.sidebar_data()
    assert len(calls) == 2


def test_acervo_context_aggregates_and_loads_fragments_lazily(
    clean_db, monkeypatch
):
    work_id, compilation_id = _seed()
    controller = _controller()
    monkeypatch.setattr(controller.fragment_service, 'list_fragments', _fail)
    monkeypatch.setattr(
        controller.compilation_service, 'list_compilations', _fail
    )

    context = controller.acervo_context()

    assert context.fragment_counts == {work_id: 1}
    assert context.compilations == [(compilation_id, 'Caderno')]
    assert context.compilations_by_work == {
        work_id: [(compilation_id, 'Caderno')]
    }
    assert [record['excerpt'] for record in context.fragments_for(work_id)] == [
        'Trecho'
    ]
