"""Guarda contra o CI apontar para um arquivo de requirements ausente no commit."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / '.github' / 'workflows' / 'ci.yml'


def test_ci_referenced_requirements_exist():
    referenced = set(re.findall(r'requirements[\w.-]*\.txt', CI.read_text(encoding='utf-8')))
    assert referenced, 'CI não referencia nenhum requirements*.txt'
    assert sorted(name for name in referenced if not (ROOT / name).is_file()) == []
