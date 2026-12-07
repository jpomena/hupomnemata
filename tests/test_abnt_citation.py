from types import SimpleNamespace

from src.utils.abnt import ABNTUtils


def _author(**values):
    return SimpleNamespace(
        **{
            "corporation": False,
            "acronym": None,
            "last_name": "",
            "given_names": "",
            "jurisdiction": None,
            **values,
        }
    )


def test_citation_author_handles_person_corporation_and_acronym():
    person = _author(given_names="Maria", last_name="SILVA")
    corporation = _author(
        given_names="Instituto Brasileiro de Geografia",
        corporation=True,
    )
    acronym = _author(
        given_names="Instituto Brasileiro de Geografia",
        corporation=True,
        acronym="IBGE",
    )
    jurisdiction = _author(
        given_names="Ministério da Saúde",
        corporation=True,
        jurisdiction=_author(given_names="Brasil"),
    )

    assert ABNTUtils.citation_author(
        [person, corporation, acronym, jurisdiction]
    ) == (
        "Silva; Instituto brasileiro de geografia; IBGE; "
        "Brasil. Ministério da saúde"
    )


def test_author_names_prefers_acronym_for_corporations():
    person = _author(given_names="Maria", last_name="Silva")
    acronym = _author(
        given_names="Instituto Brasileiro de Geografia",
        corporation=True,
        acronym="IBGE",
    )
    jurisdiction = _author(
        given_names="Ministério da Saúde",
        corporation=True,
        jurisdiction=_author(given_names="Brasil"),
    )

    assert ABNTUtils.author_names([person, acronym, jurisdiction]) == (
        "Maria Silva, IBGE, Brasil. Ministério da Saúde"
    )


def test_citation_author_falls_back_to_title_without_author():
    work = SimpleNamespace(
        title="Bíblia King James",
        preserve_title_spelling=True,
    )

    assert ABNTUtils.citation_author([], work) == "BÍBLIA King James"
