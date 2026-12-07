"""Impede que o código morto removido na auditoria volte."""

import importlib.util

import pytest

from src.repositories.work_repository import WorkRepository


@pytest.mark.parametrize(
    "module",
    [
        "src.utils.ft_controls",
        "src.utils.ft_icons",
        "src.strategies.normalizers",
    ],
)
def test_modulos_mortos_continuam_removidos(module):
    assert importlib.util.find_spec(module) is None


def test_utils_nao_reexporta_controls_utils():
    import src.utils

    assert not hasattr(src.utils, "ControlsUtils")


def test_repositorio_sem_create_many():
    assert not hasattr(WorkRepository, "create_many")


def test_acervo_context_sem_fallback_de_fragmentos():
    from dataclasses import fields

    from src.views.works_common import AcervoContext

    assert "fragments_by_work" not in {f.name for f in fields(AcervoContext)}
