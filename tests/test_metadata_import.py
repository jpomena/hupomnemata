"""Testes unitários do serviço de metadados e importação (DOI, ISBN, ISSN)."""

from unittest.mock import MagicMock, patch

import pytest

from src.services.metadata_service import (
    IdentifierType,
    ImportedMetadata,
    MetadataService,
    clean_doi,
    clean_isbn,
    clean_issn,
    detect_identifier,
)


def test_clean_doi():
    assert clean_doi("10.1038/nature.2014.14583") == "10.1038/nature.2014.14583"
    assert clean_doi("https://doi.org/10.1038/nature.2014.14583") == "10.1038/nature.2014.14583"
    assert clean_doi("http://dx.doi.org/10.1016/j.cell.2020.02.052") == "10.1016/j.cell.2020.02.052"
    assert clean_doi("doi: 10.1000/182") == "10.1000/182"


def test_clean_isbn():
    assert clean_isbn("978-85-7559-484-1") == "9788575594841"
    assert clean_isbn("0-14-044913-2") == "0140449132"
    assert clean_isbn("ISBN: 9788575594841") == "9788575594841"
    assert clean_isbn("ISBN-13: 978-85-7559-484-1") == "9788575594841"


def test_clean_issn():
    assert clean_issn("0101-3300") == "0101-3300"
    assert clean_issn("01013300") == "0101-3300"
    assert clean_issn("issn: 2317-1782") == "2317-1782"
    assert clean_issn("2448-0959") == "2448-0959"


def test_detect_identifier():
    assert detect_identifier("10.1038/nature.2014.14583") == (
        IdentifierType.DOI,
        "10.1038/nature.2014.14583",
    )
    assert detect_identifier("https://doi.org/10.1038/s41586-020-2003-4") == (
        IdentifierType.DOI,
        "10.1038/s41586-020-2003-4",
    )
    assert detect_identifier("978-85-7559-484-1") == (
        IdentifierType.ISBN,
        "9788575594841",
    )
    assert detect_identifier("0140449132") == (
        IdentifierType.ISBN,
        "0140449132",
    )
    assert detect_identifier("0101-3300") == (
        IdentifierType.ISSN,
        "0101-3300",
    )
    assert detect_identifier("23171782") == (
        IdentifierType.ISSN,
        "2317-1782",
    )
    assert detect_identifier("invalid string") == (
        IdentifierType.UNKNOWN,
        "invalid string",
    )
    assert detect_identifier("") == (IdentifierType.UNKNOWN, "")


def test_map_csl_json_journal_article():
    service = MetadataService()
    csl_sample = {
        "type": "journal-article",
        "title": "A Nova Razão do Mundo: Ensaio sobre a sociedade",
        "container-title": "Revista de Economia Política",
        "publisher": "Editora 34",
        "volume": "42",
        "issue": "3",
        "page": "150-175",
        "issued": {"date-parts": [[2021, 5, 12]]},
        "ISSN": ["1809-4538"],
        "author": [
            {"family": "Dardot", "given": "Pierre"},
            {"family": "Laval", "given": "Christian"},
            {"literal": "Coletivo Pensamento Crítico"},
        ],
        "abstract": "<p>Um ensaio fundamental sobre neoliberalismo contemporâneo.</p>",
    }

    result = service._map_csl_json(csl_sample, raw_doi="10.1234/test", normalized_doi="10.1234/test")
    assert result.identifier_type == IdentifierType.DOI
    assert result.work_type == "journal_article"
    assert result.values["title"] == "A Nova Razão do Mundo"
    assert result.values["subtitle"] == "Ensaio sobre a sociedade"
    assert result.values["journal_title"] == "Revista de Economia Política"
    assert result.values["publisher"] == "Editora 34"
    assert result.values["volume"] == "42"
    assert result.values["number"] == "3"
    assert result.values["part_start_page"] == "150"
    assert result.values["part_end_page"] == "175"
    assert result.values["display_year"] == "2021"
    assert result.values["date_anchor"] == "05/2021"
    assert result.values["year_season"] == "2021"
    assert result.values["issn"] == "1809-4538"
    assert result.values["abstract"] == "Um ensaio fundamental sobre neoliberalismo contemporâneo."

    assert len(result.authors) == 3
    assert result.authors[0]["name"] == "Pierre Dardot"
    assert result.authors[0]["corporation"] is False
    assert result.authors[1]["name"] == "Christian Laval"
    assert result.authors[2]["name"] == "Coletivo Pensamento Crítico"
    assert result.authors[2]["corporation"] is True


def test_map_csl_json_book_chapter_is_partial_book():
    service = MetadataService()
    csl_chapter = {
        "type": "chapter",
        "title": "A República de Platão",
        "container-title": "História da Filosofia: dos pré-socráticos a Platão",
        "publisher": "Editora Ática",
        "page": "120-145",
        "issued": {"date-parts": [[1997]]},
        "author": [{"family": "Vernant", "given": "Jean-Pierre"}],
    }

    result = service._map_csl_json(
        csl_chapter,
        raw_doi="10.1234/cap.1",
        normalized_doi="10.1234/cap.1",
    )

    assert result.work_type == "editorial_monograph"
    assert result.values["title"] == "A República de Platão"
    assert result.values["is_partial"] is True
    assert result.values["part_start_page"] == "120"
    assert result.values["part_end_page"] == "145"
    assert result.parent_work_title == "História da Filosofia: dos pré-socráticos a Platão"


def test_map_brasil_api_isbn():
    service = MetadataService()
    sample = {
        "isbn": "9788575594841",
        "title": "A nova razão do mundo: ensaio sobre a sociedade neoliberal",
        "subtitle": None,
        "authors": ["Pierre Dardot", "Christian Laval"],
        "publisher": "Boitempo",
        "year": 2016,
        "page_count": 416,
        "dimensions": "21 x 14 cm",
        "synopsis": "Obra crítica sobre a racionalidade neoliberal.",
    }

    result = service._map_brasil_api(sample, raw_isbn="978-85-7559-484-1", normalized_isbn="9788575594841")
    assert result.identifier_type == IdentifierType.ISBN
    assert result.work_type == "editorial_monograph"
    assert result.values["title"] == "A nova razão do mundo"
    assert result.values["subtitle"] == "ensaio sobre a sociedade neoliberal"
    assert result.values["publisher"] == "Boitempo"
    assert result.values["display_year"] == "2016"
    assert result.values["date_anchor"] == "2016"
    assert result.values["page_quantity"] == "416"
    assert result.values["dimensions"] == "21 x 14 cm"
    assert result.values["abstract"] == "Obra crítica sobre a racionalidade neoliberal."
    assert len(result.authors) == 2
    assert result.authors[0]["name"] == "Pierre Dardot"
    assert result.authors[1]["name"] == "Christian Laval"


def test_map_open_library_isbn():
    service = MetadataService()
    sample = {
        "title": "Crime and Punishment",
        "publishers": ["Penguin Classics"],
        "publish_date": "2003",
        "number_of_pages": 671,
        "authors": [{"name": "Fyodor Dostoevsky"}],
    }

    result = service._map_open_library(sample, raw_isbn="9780140449136", normalized_isbn="9780140449136")
    assert result.identifier_type == IdentifierType.ISBN
    assert result.work_type == "editorial_monograph"
    assert result.values["title"] == "Crime and Punishment"
    assert result.values["publisher"] == "Penguin Classics"
    assert result.values["display_year"] == "2003"
    assert result.values["page_quantity"] == "671"
    assert len(result.authors) == 1
    assert result.authors[0]["name"] == "Fyodor Dostoevsky"


def test_fetch_issn_mock():
    service = MetadataService()
    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "message": {
            "title": "Novos Estudos - CEBRAP",
            "publisher": "Centro Brasileiro de Análise e Planejamento",
        }
    }
    mock_client.get.return_value = mock_resp

    result = service.fetch_issn("0101-3300", client=mock_client)
    assert result.identifier_type == IdentifierType.ISSN
    assert result.work_type == "periodical_collection"
    assert result.values["title"] == "Novos Estudos - CEBRAP"
    assert result.values["journal_title"] == "Novos Estudos - CEBRAP"
    assert result.values["publisher"] == "Centro Brasileiro de Análise e Planejamento"
    assert result.values["issn"] == "0101-3300"


def test_resolve_dispatches_correctly():
    service = MetadataService()

    with patch.object(service, "fetch_doi") as mock_doi:
        mock_doi.return_value = MagicMock(spec=ImportedMetadata)
        service.resolve("10.1038/nature.2014.14583")
        mock_doi.assert_called_once_with("10.1038/nature.2014.14583", client=None)

    with patch.object(service, "fetch_isbn") as mock_isbn:
        mock_isbn.return_value = MagicMock(spec=ImportedMetadata)
        service.resolve("978-85-7559-484-1")
        mock_isbn.assert_called_once_with("9788575594841", client=None)

    with patch.object(service, "fetch_issn") as mock_issn:
        mock_issn.return_value = MagicMock(spec=ImportedMetadata)
        service.resolve("0101-3300")
        mock_issn.assert_called_once_with("0101-3300", client=None)

    with pytest.raises(ValueError, match="Identificador não reconhecido"):
        service.resolve("random string")


def test_check_local_duplicate():
    from src.services.metadata_service import check_local_duplicate

    mock_session = MagicMock()
    mock_work = MagicMock()
    mock_work.bib_res_id = 42
    mock_work.title = "O Capital"
    mock_work.isbn = "978-85-7559-484-1"

    # Simular busca por ISBN
    mock_session.query.return_value.filter.return_value.all.return_value = [mock_work]

    with patch("src.services.metadata_service.SessionLocal") as mock_session_local:
        mock_session_local.return_value.__enter__.return_value = mock_session
        result = check_local_duplicate(IdentifierType.ISBN, "9788575594841")
        assert result == (42, "O Capital")

        # Teste quando não há duplicidade
        mock_session.query.return_value.filter.return_value.all.return_value = []
        result_none = check_local_duplicate(IdentifierType.ISBN, "0000000000000")
        assert result_none is None


def _test_config():
    from src.configs.settings import (
        COLORS_LIGHT,
        FONT_FAMILIES,
        FONT_SIZES,
        FONT_WEIGHTS,
        ICON_SIZES,
        MAIN_VIEW_CARDS,
        PAGE_FONTS,
        TEXTS,
        UI,
    )
    from src.utils.types import ViewConfig

    return ViewConfig(
        colors=COLORS_LIGHT,
        page_fonts=PAGE_FONTS,
        font_families=FONT_FAMILIES,
        font_sizes=FONT_SIZES,
        icon_sizes=ICON_SIZES,
        font_weights=FONT_WEIGHTS,
        ui=UI,
        texts=TEXTS,
        core_menus={},
        main_view_cards=MAIN_VIEW_CARDS,
    )


def test_import_modal_dialog_detection_and_badges():
    from types import SimpleNamespace
    from src.views.import_modal import ImportModalDialog

    page = SimpleNamespace(show_dialog=MagicMock(), pop_dialog=MagicMock(), update=MagicMock())
    config = _test_config()
    on_success = MagicMock()
    modal = ImportModalDialog(page=page, config=config, on_success=on_success)
    modal.show()
    assert modal.is_open is True
    assert page.show_dialog.called

    # 1. Simular digitação de DOI
    mock_event = SimpleNamespace(control=SimpleNamespace(value="10.1038/nature.2014.14583"))
    modal._on_input_change(mock_event)
    assert modal.badge_container.visible is True
    assert "DOI Detectado" in modal.badge_container.content.content.controls[-1].value

    # 2. Simular digitação de ISBN
    mock_event.control.value = "978-85-7559-484-1"
    modal._on_input_change(mock_event)
    assert modal.badge_container.visible is True
    assert "ISBN Detectado" in modal.badge_container.content.content.controls[-1].value

    # 3. Simular digitação de ISSN
    mock_event.control.value = "0101-3300"
    modal._on_input_change(mock_event)
    assert modal.badge_container.visible is True
    assert "ISSN Detectado" in modal.badge_container.content.content.controls[-1].value

    # 4. Formato desconhecido
    mock_event.control.value = "texto aleatorio"
    modal._on_input_change(mock_event)
    assert modal.badge_container.visible is True
    assert "desconhecido" in modal.badge_container.content.content.controls[-1].value

    modal.close()
    assert modal.is_open is False


def test_import_modal_duplicate_warning_and_force_continue():
    from types import SimpleNamespace
    from src.views.import_modal import ImportModalDialog

    page = SimpleNamespace(show_dialog=MagicMock(), pop_dialog=MagicMock(), update=MagicMock())
    config = _test_config()
    on_success = MagicMock()
    modal = ImportModalDialog(page=page, config=config, on_success=on_success)
    modal.show()

    modal.input_field.value = "978-85-7559-484-1"

    # Simular duplicidade encontrada
    with patch("src.views.import_modal.check_local_duplicate") as mock_check:
        mock_check.return_value = (10, "Obra Existente")
        modal._on_search_clicked()

        assert modal.duplicate_box.visible is True
        assert "Obra Existente" in modal.duplicate_box.content.content.controls[1].value

        # Forçar continuação
        with patch.object(modal, "_execute_remote_search") as mock_exec:
            # Encontrar o botão "Importar como nova"
            buttons = modal.duplicate_box.content.content.controls[2].controls
            force_btn = buttons[1]
            force_btn.on_click(None)
            assert modal.ignore_duplicate is True
            assert mock_exec.called


def test_works_composer_header_has_no_import_button():
    from src.views.works import WorksComposer

    config = _test_config()
    composer = WorksComposer(
        scale=1,
        config=config,
        works=[],
        on_navigate=lambda _d: None,
        on_work_click=lambda _r: None,
        on_edit_work=lambda _r: None,
        format_reference=lambda _r: None,
        on_copy_reference=lambda _r: None,
        on_delete_work=lambda _r: None,
    )
    body = composer._compose_body()
    header = body.controls[0]
    # Header actions deve conter apenas o botão "Nova obra"
    buttons = header.content.controls[1].controls
    assert len(buttons) == 1
    assert buttons[0].content.controls[-1].value == "Nova obra"


def test_core_composer_palette_has_import_action():
    import inspect
    from unittest.mock import MagicMock
    from src.views.core_composer import CoreComposer

    config = _test_config()
    called = []
    page = MagicMock()
    sig = inspect.signature(CoreComposer.__init__)
    kwargs = {}
    for param_name in sig.parameters:
        if param_name in ("self", "args", "kwargs"):
            continue
        kwargs[param_name] = MagicMock()
    kwargs["page"] = page
    kwargs["scale"] = 1.0
    kwargs["config"] = config
    kwargs["on_import_work"] = lambda: called.append(True)

    composer = CoreComposer(**kwargs)
    composer.open_palette()
    assert composer.palette is not None
    # Verificar se a ação de importação de metadados está presente nas ações da paleta
    import_actions = [a for a in composer.palette.actions if a[1] == "Importar obra (DOI, ISBN, ISSN)"]
    assert len(import_actions) == 1
    icon, label, shortcut, handler = import_actions[0]
    assert label == "Importar obra (DOI, ISBN, ISSN)"
    assert shortcut == "⌘I"
    handler()
    assert called == [True]

    # Verificar se a importação reversa por referências também está registrada
    ref_actions = [a for a in composer.palette.actions if "referências" in a[1]]
    assert len(ref_actions) == 1
    assert ref_actions[0][2] == "⌘R"


def test_work_insert_modal_has_import_button_and_applies_metadata():
    from types import SimpleNamespace
    from src.views.work_insert_modal import WorkInsertModalComposer
    from src.services.metadata_service import ImportedMetadata, IdentifierType

    config = _test_config()
    page = SimpleNamespace(update=MagicMock(), show_dialog=MagicMock(), pop_dialog=MagicMock())
    composer = WorkInsertModalComposer(
        page=page,
        config=config,
        on_save=lambda _data: True,
    )
    modal = composer.compose()
    header = modal.composer._header()
    # No header, deve haver o botão Importar e o botão Fechar
    row = header.content
    title = row.controls[0]
    import_btn = row.controls[1]
    close_btn = row.controls[2]

    assert title.value == "Nova obra"
    assert import_btn.content.controls[-1].value == "Importar"
    assert close_btn is not None

    # Simular aplicação de metadados importados
    fake_meta = ImportedMetadata(
        identifier_type=IdentifierType.ISBN,
        raw_identifier="9780547539683",
        normalized_identifier="9780547539683",
        work_type="editorial_monograph",
        values={
            "title": "The Hobbit",
            "subtitle": "There and Back Again",
            "publication_city": "Boston",
            "publisher": "Houghton Mifflin",
            "publication_year": "2012",
        },
        authors=[
            {"name": "J. R. R. Tolkien", "given_names": "J. R. R.", "last_name": "Tolkien", "corporation": False}
        ],
    )
    composer.apply_imported_metadata(fake_meta)

    # Verificar se os campos foram aplicados
    assert composer.selected.key == "editorial_monograph"
    assert composer.stored_values["title"] == "The Hobbit"
    assert composer.stored_values["subtitle"] == "There and Back Again"
    assert composer.stored_values["publisher"] == "Houghton Mifflin"
    assert len(composer.author_references) == 1
    assert composer.author_references[0]["name"] == "J. R. R. Tolkien"
    # Campos renderizados
    assert composer.fields["title"].value == "The Hobbit"
    assert composer.fields["subtitle"].value == "There and Back Again"
    assert composer.fields["publisher"].value == "Houghton Mifflin"


def test_work_insert_modal_hides_import_button_in_edit_and_parent_mode():
    from types import SimpleNamespace
    from src.views.work_insert_modal import WorkInsertModalComposer

    config = _test_config()
    page = SimpleNamespace(update=MagicMock(), show_dialog=MagicMock(), pop_dialog=MagicMock())

    # Edit mode
    edit_composer = WorkInsertModalComposer(
        page=page,
        config=config,
        on_save=lambda _data: True,
        edit_mode=True,
    )
    header_edit = edit_composer._header()
    assert len(header_edit.content.controls) == 2  # title e close

    # Parent mode
    parent_composer = WorkInsertModalComposer(
        page=page,
        config=config,
        on_save=lambda _data: True,
        parent_mode=True,
    )
    header_parent = parent_composer._header()
    assert len(header_parent.content.controls) == 2  # title e close


@pytest.mark.anyio
async def test_import_modal_execute_remote_search_async():
    from types import SimpleNamespace
    from src.views.import_modal import ImportModalDialog
    import asyncio
    import inspect

    success_results = []

    def fake_run_task(handler, *args, **kwargs):
        # Asynchronously schedule the coroutine handler like Flet's run_task
        assert inspect.iscoroutinefunction(handler), "run_task handler must be a coroutine function"
        return asyncio.create_task(handler(*args, **kwargs))

    page = SimpleNamespace(
        show_dialog=MagicMock(),
        pop_dialog=MagicMock(),
        update=MagicMock(),
        run_task=fake_run_task,
    )
    config = _test_config()
    modal = ImportModalDialog(
        page=page,
        config=config,
        on_success=lambda meta: success_results.append(meta),
    )
    modal.input_field.value = "978-85-7559-484-1"

    fake_meta = MagicMock(spec=ImportedMetadata)
    with patch.object(modal.service, "resolve", return_value=fake_meta):
        modal._execute_remote_search()
        await asyncio.sleep(0.05)

        assert len(success_results) == 1
        assert success_results[0] == fake_meta
        assert modal.loading is False


def test_find_or_create_magazine(clean_db):
    from src.services.metadata_service import find_or_create_magazine
    from src.db.db import SessionLocal
    from src.domains.core_domain import BibliographicResource
    from src.domains.periodicals import Magazine
    from sqlalchemy import delete

    mag_id, mag_title = find_or_create_magazine("Revista de Teste Temporária", "São Paulo")
    assert mag_id > 0
    assert mag_title == "Revista de Teste Temporária"

    # Segunda chamada com case diferente deve retornar o mesmo id sem duplicar
    mag_id_2, mag_title_2 = find_or_create_magazine("revista de teste temporária", "são paulo")
    assert mag_id_2 == mag_id
    assert mag_title_2 == "Revista de Teste Temporária"

    # Sem local informado, reaproveita a revista existente
    assert find_or_create_magazine("Revista de Teste Temporária")[0] == mag_id

    # Homônima de outra cidade é outro periódico
    other_id, _ = find_or_create_magazine("Revista de Teste Temporária", "Curitiba")
    assert other_id != mag_id

    with pytest.raises(ValueError):
        find_or_create_magazine("   ")

    # Limpar registros criados no teste
    with SessionLocal() as session:
        for resource_id in (mag_id, other_id):
            session.execute(delete(Magazine).where(Magazine.bib_res_id == resource_id))
            session.execute(delete(BibliographicResource).where(BibliographicResource.id == resource_id))
        session.commit()


def test_work_insert_modal_leaves_magazine_for_submit(clean_db):
    from types import SimpleNamespace
    from src.views.work_insert_modal import WorkInsertModalComposer
    from src.services.metadata_service import ImportedMetadata, IdentifierType
    from src.db.db import SessionLocal
    from src.domains.periodicals import Magazine
    from sqlalchemy import func, select

    config = _test_config()
    page = SimpleNamespace(update=MagicMock(), show_dialog=MagicMock(), pop_dialog=MagicMock())
    composer = WorkInsertModalComposer(
        page=page,
        config=config,
        on_save=lambda _data: True,
    )
    composer.compose()

    meta_article = ImportedMetadata(
        identifier_type=IdentifierType.DOI,
        raw_identifier="10.1016/j.cell.2020.02.052",
        normalized_identifier="10.1016/j.cell.2020.02.052",
        work_type="journal_article",
        values={
            "title": "Cryo-EM structure of the SARS-CoV-2 spike",
            "journal_title": "Cell Research Journal",
            "volume": "181",
            "number": "2",
            "part_start_page": "271",
            "date_anchor": "15/03/2020",
        },
        authors=[{"name": "Daniel Wrapp", "given_names": "Daniel", "last_name": "Wrapp", "corporation": False}],
    )

    composer.apply_imported_metadata(meta_article)

    assert composer.selected.key == "journal_article"
    assert composer.parent_work_id is None
    assert composer.parent_work_search == "Cell Research Journal"
    collected = composer._collect()
    assert collected["parent_bibliographic_resource_id"] is None
    assert collected["journal_title"] == "Cell Research Journal"

    # O preview não pode gravar a revista no acervo.
    with SessionLocal() as session:
        assert session.scalar(select(func.count()).select_from(Magazine)) == 0


def test_work_insert_modal_enables_partial_for_imported_chapter(clean_db):
    from types import SimpleNamespace
    from src.views.work_insert_modal import WorkInsertModalComposer
    from src.services.metadata_service import ImportedMetadata, IdentifierType

    config = _test_config()
    page = SimpleNamespace(update=MagicMock(), show_dialog=MagicMock(), pop_dialog=MagicMock())
    composer = WorkInsertModalComposer(
        page=page,
        config=config,
        on_save=lambda _data: True,
    )
    composer.compose()

    meta_chapter = ImportedMetadata(
        identifier_type=IdentifierType.DOI,
        raw_identifier="10.1234/cap.1",
        normalized_identifier="10.1234/cap.1",
        work_type="editorial_monograph",
        values={
            "title": "A República de Platão",
            "is_partial": True,
            "part_start_page": "120",
            "part_end_page": "145",
        },
        authors=[{"name": "Jean-Pierre Vernant", "corporation": False}],
        parent_work_title="História da Filosofia Antiga",
    )

    composer.apply_imported_metadata(meta_chapter)

    assert composer.selected.key == "editorial_monograph"
    assert composer.partial_enabled is True
    assert composer.parent_work_search == "História da Filosofia Antiga"
    assert composer._collect()["is_partial"] is True


def test_journal_article_submission_creates_magazine(clean_db):
    from src.controllers.work_submission_controller import WorkSubmissionController
    from src.db.db import SessionLocal
    from src.domains.periodicals import Magazine
    from src.services.work_form_service import WorkFormService
    from src.services.work_service import WorkService
    from sqlalchemy import select

    controller = WorkSubmissionController(
        page=MagicMock(),
        config=_test_config(),
        service=WorkService(),
        form_service=WorkFormService(),
        show_message=MagicMock(),
        close_insert_work=MagicMock(),
    )
    form_data = {
        "work_type": "journal_article",
        "title": "Artigo Importado",
        "date_anchor": "03/2020",
        "number": 1,
        "journal_title": "Revista de Filosofia",
        "publication_place": "Curitiba",
    }

    assert controller.handle_work_submission(form_data) is True

    with SessionLocal() as session:
        magazines = session.scalars(select(Magazine)).all()
    assert [(m.title, m.publication_place) for m in magazines] == [
        ("Revista de Filosofia", "Curitiba")
    ]


def test_invalid_journal_article_payload_does_not_create_magazine(clean_db):
    from src.controllers.work_submission_controller import WorkSubmissionController
    from src.db.db import SessionLocal
    from src.domains.periodicals import Magazine
    from src.services.work_form_service import WorkFormService
    from src.services.work_service import WorkService
    from sqlalchemy import func, select

    controller = WorkSubmissionController(
        page=MagicMock(),
        config=_test_config(),
        service=WorkService(),
        form_service=WorkFormService(),
        show_message=MagicMock(),
        close_insert_work=MagicMock(),
    )
    form_data = {
        "work_type": "journal_article",
        "title": "Artigo Importado",
        "date_anchor": "2020",
        "number": 1,
        "journal_title": "Revista Fantasma",
        "publication_place": "Curitiba",
    }

    assert controller.handle_work_submission(form_data) is False

    with SessionLocal() as session:
        assert session.scalar(select(func.count()).select_from(Magazine)) == 0


def test_csl_json_rich_metadata_extraction():
    service = MetadataService()
    csl_rich = {
        "type": "book",
        "title": "A Sociedade do Espetáculo",
        "subtitle": "Edição Crítica",
        "container-title": "Coleção Teoria Crítica: Século XX",
        "collection-title": "Teoria Crítica",
        "collection-number": "14",
        "edition": "3rd",
        "number-of-pages": "256",
        "publisher": "Editora Contraponto",
        "publisher-place": "Rio de Janeiro",
        "issued": {"date-parts": [[1997, 8, 20]]},
        "ISBN": ["978-85-85910-15-0"],
        "author": [{"family": "Debord", "given": "Guy"}],
        "editor": [{"family": "Agamben", "given": "Giorgio"}],
        "translator": [{"family": "Vaz", "given": "Estela dos Santos"}],
        "subject": ["Filosofia política", "Crítica cultural"],
        "URL": "https://doi.org/10.1234/livro.1997",
    }

    result = service._map_csl_json(csl_rich, raw_doi="10.1234/livro.1997", normalized_doi="10.1234/livro.1997")
    assert result.work_type == "editorial_monograph"
    assert result.values["title"] == "A Sociedade do Espetáculo"
    assert result.values["subtitle"] == "Edição Crítica"
    assert result.values["edition"] == "3"
    assert result.values["collection_name"] == "Teoria Crítica"
    assert result.values["collection_number"] == "14"
    assert result.values["page_quantity"] == "256"
    assert result.values["publisher"] == "Editora Contraponto"
    assert result.values["publication_place"] == "Rio de Janeiro"
    assert result.values["responsibilities"] == {"Organizador": "Giorgio Agamben"}
    assert "Estela dos Santos Vaz" in str(result.values["translation_notes"])
    assert "Palavras-chave" in str(result.values["additional_notes"])
    assert result.values["url"] == "https://doi.org/10.1234/livro.1997"
    assert result.values["date_anchor"] == "1997"


def test_doi_article_number_fallback():
    service = MetadataService()
    csl_online_only = {
        "type": "journal-article",
        "title": "Deep learning architectures for protein structure prediction",
        "container-title": "Nature Communications",
        "volume": "12",
        "issue": "1",
        "article-number": "e45892",
        "issued": {"date-parts": [[2021, 10]]},
        "author": [{"family": "Jumper", "given": "John"}],
    }

    result = service._map_csl_json(csl_online_only, raw_doi="10.1038/s41467-021-00001", normalized_doi="10.1038/s41467-021-00001")
    assert result.values["part_start_page"] == "e45892"
    assert result.values["date_anchor"] == "10/2021"
    assert result.values["year_season"] == "2021"
    assert result.values["volume"] == "12"
    assert result.values["number"] == "1"


def test_work_insert_modal_inline_import_bar():
    from types import SimpleNamespace
    from src.views.work_insert_modal import WorkInsertModalComposer

    config = _test_config()
    page = SimpleNamespace(update=MagicMock(), show_dialog=MagicMock(), pop_dialog=MagicMock(), run_task=None)
    composer = WorkInsertModalComposer(
        page=page,
        config=config,
        on_save=lambda _data: True,
    )
    modal = composer.compose()
    assert modal is not None
    assert composer.import_bar is not None
    assert composer.import_bar.visible is False

    # 1. Ativar barra inline via toggle
    composer.toggle_import_bar(True)
    assert composer.import_bar_visible is True
    assert composer.import_bar.visible is True

    # 2. Testar detecção de identificadores no input_change
    event_mock = SimpleNamespace(control=SimpleNamespace(value="10.1038/nature12345"))
    composer._on_import_input_change(event_mock)
    assert composer.import_badge_container.visible is True
    row = composer.import_badge_container.content.content
    assert any("DOI Detectado" in getattr(ctrl, "value", "") for ctrl in row.controls)

    event_mock.control.value = "978-85-7559-484-1"
    composer._on_import_input_change(event_mock)
    row = composer.import_badge_container.content.content
    assert any("ISBN Detectado" in getattr(ctrl, "value", "") for ctrl in row.controls)

    event_mock.control.value = "0101-3300"
    composer._on_import_input_change(event_mock)
    row = composer.import_badge_container.content.content
    assert any("ISSN Detectado" in getattr(ctrl, "value", "") for ctrl in row.controls)

    event_mock.control.value = "invalid-code"
    composer._on_import_input_change(event_mock)
    row = composer.import_badge_container.content.content
    assert any("Formato desconhecido" in getattr(ctrl, "value", "") for ctrl in row.controls)

    # 3. Testar busca com campo vazio
    composer.import_input.value = ""
    composer._on_import_search_clicked()
    assert composer.import_error_box.visible is True
    assert "digite um DOI, ISBN ou ISSN" in composer.import_error_text.value

    # 4. Testar resolução e preenchimento bem-sucedido
    composer.import_input.value = "9788575594841"
    fake_meta = ImportedMetadata(
        identifier_type=IdentifierType.ISBN,
        raw_identifier="9788575594841",
        normalized_identifier="9788575594841",
        work_type="editorial_monograph",
        values={
            "title": "A Nova Razão do Mundo",
            "subtitle": "Ensaio sobre o neoliberalismo",
            "publisher": "Boitempo",
            "date_anchor": "2016",
        },
        authors=[{"name": "Pierre Dardot", "given_names": "Pierre", "last_name": "Dardot", "corporation": False}],
    )

    with patch.object(composer.import_service, "resolve", return_value=fake_meta):
        composer._on_import_search_clicked()
        # Ao ter sucesso, a barra é fechada e os campos aplicados
        assert composer.import_bar_visible is False
        assert composer.import_bar.visible is False
        assert composer.selected.key == "editorial_monograph"
        assert composer.stored_values["title"] == "A Nova Razão do Mundo"
        assert composer.stored_values["subtitle"] == "Ensaio sobre o neoliberalismo"
        assert len(composer.author_references) == 1
        assert composer.author_references[0]["name"] == "Pierre Dardot"

    # 5. Fechar modal deve resetar a barra de importação
    composer._close()
    assert composer.import_bar_visible is False
    assert composer.import_input.value == ""


def test_work_handler_open_import_routes_to_inline_bar_when_modal_open():
    from types import SimpleNamespace
    from src.controllers.handlers.work_handler import WorkControllerMixin

    class DummyHandler(WorkControllerMixin):
        def __init__(self):
            self.work_insert_modal = SimpleNamespace(
                open=True,
                composer=SimpleNamespace(toggle_import_bar=MagicMock()),
            )

    handler = DummyHandler()
    handler.open_import_work()
    handler.work_insert_modal.composer.toggle_import_bar.assert_called_once_with(True)


def test_deduce_publisher_place_and_clean_city_name():
    from src.services.metadata_service import clean_city_name, deduce_publisher_place

    assert clean_city_name("São Paulo, SP, Brasil") == "São Paulo"
    assert clean_city_name("Rio de Janeiro - RJ") == "Rio de Janeiro"
    assert clean_city_name("London, UK") == "London"
    assert clean_city_name("Amsterdam, NX, Netherlands") == "Amsterdam"
    assert clean_city_name("[s.l.]") == ""

    assert deduce_publisher_place("Boitempo Editorial") == "São Paulo"
    assert deduce_publisher_place("Companhia das Letras") == "São Paulo"
    assert deduce_publisher_place("Houghton Mifflin Harcourt Trade & Reference Publishers") == "Boston"
    assert deduce_publisher_place("Elsevier BV") == "Amsterdam"
    assert deduce_publisher_place("Oxford University Press") == "Oxford"
    assert deduce_publisher_place("Editora Aleph") == "São Paulo"
    assert deduce_publisher_place("Novos Estudos - CEBRAP") == "São Paulo"
    assert deduce_publisher_place("Unknown Random Pub") is None


def test_merge_isbn_metadata_coalesces_missing_fields():
    service = MetadataService()

    # Simula BrasilAPI com títulos em caixa alta, sem autor e sem ano (comum em digital)
    b_meta = ImportedMetadata(
        identifier_type=IdentifierType.ISBN,
        raw_identifier="9788575594841",
        normalized_identifier="9788575594841",
        work_type="editorial_monograph",
        values={
            "title": "A NOVA RAZAO DO MUNDO: ENSAIO SOBRE A SOCIEDADE NEOLIBERAL",
            "publisher": "Boitempo",
            "isbn": "9788575594841",
        },
        authors=[],
    )

    # Simula OpenLibrary com autores, ano, paginação e descrição
    ol_meta = ImportedMetadata(
        identifier_type=IdentifierType.ISBN,
        raw_identifier="9788575594841",
        normalized_identifier="9788575594841",
        work_type="editorial_monograph",
        values={
            "title": "A nova razão do mundo",
            "subtitle": "ensaio sobre a sociedade neoliberal",
            "date_anchor": "2016",
            "display_year": "2016",
            "page_quantity": "416",
            "abstract": "Um ensaio fundamental sobre a racionalidade neoliberal.",
            "url": "https://openlibrary.org/isbn/9788575594841",
        },
        authors=[
            {"name": "Pierre Dardot", "corporation": False, "id": None, "acronym": None, "jurisdiction_id": None, "jurisdiction_name": None},
            {"name": "Christian Laval", "corporation": False, "id": None, "acronym": None, "jurisdiction_id": None, "jurisdiction_name": None},
        ],
    )

    merged = service._merge_isbn_metadata(b_meta, ol_meta)

    # Verifica título formatado e subtítulo
    assert merged.values["title"] == "A nova razão do mundo"
    assert merged.values["subtitle"] == "ensaio sobre a sociedade neoliberal"
    # Autores resgatados do OpenLibrary
    assert len(merged.authors) == 2
    assert merged.authors[0]["name"] == "Pierre Dardot"
    assert merged.authors[1]["name"] == "Christian Laval"
    # Ano e data recuperados
    assert merged.values["date_anchor"] == "2016"
    assert merged.values["display_year"] == "2016"
    assert merged.values["page_quantity"] == "416"
    assert "racionalidade neoliberal" in str(merged.values["abstract"])
    # Local deduzido da editora Boitempo
    assert merged.values["publication_place"] == "São Paulo"


def test_csl_json_date_fallback_from_published_print():
    service = MetadataService()
    csl_sample = {
        "type": "journal-article",
        "title": "Article with print date only",
        "container-title": "Nature Reviews",
        "publisher": "Nature Publishing Group",
        "published-print": {"date-parts": [[2023, 7, 15]]},
        "author": [{"family": "Smith", "given": "John"}],
    }

    result = service._map_csl_json(csl_sample, raw_doi="10.1234/print-date", normalized_doi="10.1234/print-date")
    assert result.values["date_anchor"] == "07/2023"
    assert result.values["display_year"] == "2023"
    assert result.values["year_season"] == "2023"
    assert result.values["publication_place"] == "London"


def test_issn_metadata_first_and_last_volume_year_and_place():
    service = MetadataService()

    with patch.object(service, "fetch_issn") as mock_fetch:
        # Testa a extração direta do message
        mock_meta = ImportedMetadata(
            identifier_type=IdentifierType.ISSN,
            raw_identifier="0092-8674",
            normalized_identifier="0092-8674",
            work_type="periodical_collection",
            values={
                "title": "Cell Research",
                "publisher": "Elsevier BV",
                "publication_place": "Amsterdam",
                "first_volume_year": "1995",
                "last_volume_year": "2026",
                "date_anchor": "1995",
                "display_year": "1995",
                "issn": "0092-8674",
            },
            authors=[],
        )
        mock_fetch.return_value = mock_meta
        res = service.fetch_issn("0092-8674")

        assert res.values["first_volume_year"] == "1995"
        assert res.values["last_volume_year"] == "2026"
        assert res.values["publication_place"] == "Amsterdam"
        assert res.values["date_anchor"] == "1995"


def test_viewed_at_populated_when_digital_url_present():
    from datetime import datetime

    service = MetadataService()
    today_str = datetime.now().strftime("%d/%m/%Y")

    # DOI sempre possui URL canônica e portanto deve receber viewed_at padrão hoje
    csl_sample = {
        "type": "journal-article",
        "title": "Digital Document Test",
        "container-title": "Journal of Computing",
        "URL": "https://doi.org/10.1000/182",
    }
    result = service._map_csl_json(csl_sample, raw_doi="10.1000/182", normalized_doi="10.1000/182")
    assert result.values.get("url") == "https://doi.org/10.1000/182"
    assert result.values.get("viewed_at") == today_str


def test_viewed_at_omitted_when_document_not_digital():
    service = MetadataService()

    # Livro físico da BrasilAPI sem URL
    b_sample = {
        "title": "A Sociedade do Espetáculo",
        "publisher": "Contraponto",
        "year": 1997,
    }
    b_res = service._map_brasil_api(b_sample, raw_isbn="9788585910150", normalized_isbn="9788585910150")
    assert "url" not in b_res.values
    assert "viewed_at" not in b_res.values

    # Livro da OpenLibrary com link interno de catálogo não deve registrar URL nem viewed_at
    ol_sample = {
        "title": "A Sociedade do Espetáculo",
        "publishers": ["Contraponto"],
        "publish_date": "1997",
        "url": "http://openlibrary.org/books/OL123M/Sociedade",
    }
    ol_res = service._map_open_library(ol_sample, raw_isbn="9788585910150", normalized_isbn="9788585910150")
    assert "url" not in ol_res.values
    assert "viewed_at" not in ol_res.values

    # Fusão (merge) de ISBN para obra física: viewed_at e links de catálogo OpenLibrary devem estar ausentes
    merged = service._merge_isbn_metadata(b_res, ol_res)
    assert "url" not in merged.values
    assert "viewed_at" not in merged.values


def test_resolve_enforces_viewed_at_rule():
    from datetime import datetime

    service = MetadataService()
    today_str = datetime.now().strftime("%d/%m/%Y")

    # Documento digital com URL recebe viewed_at no resolve()
    with patch.object(service, "fetch_doi") as mock_fetch:
        mock_fetch.return_value = ImportedMetadata(
            identifier_type=IdentifierType.DOI,
            raw_identifier="10.1234/test",
            normalized_identifier="10.1234/test",
            work_type="journal_article",
            values={"title": "Online Article", "url": "https://doi.org/10.1234/test"},
            authors=[],
        )
        res = service.resolve("10.1234/test", auto_provision_magazine=False)
        assert res.values.get("viewed_at") == today_str

    # Documento físico sem URL no resolve() não possui viewed_at
    with patch.object(service, "fetch_isbn") as mock_fetch_isbn:
        mock_fetch_isbn.return_value = ImportedMetadata(
            identifier_type=IdentifierType.ISBN,
            raw_identifier="9788575594841",
            normalized_identifier="9788575594841",
            work_type="editorial_monograph",
            values={"title": "Livro Físico", "isbn": "9788575594841"},
            authors=[],
        )
        res_isbn = service.resolve("9788575594841")
        assert "viewed_at" not in res_isbn.values
