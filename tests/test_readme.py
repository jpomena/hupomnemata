"""Impede que o README volte a divergir dos caminhos reais do runtime."""

from pathlib import Path

from src.utils.error_log import LOG_PATH

README = (Path(__file__).resolve().parents[1] / 'README.md').read_text(encoding='utf-8')


def test_readme_documents_real_log_path():
    assert f'logs/{LOG_PATH.name}' in README
    assert 'logs/hupomnemata.txt' not in README


def test_readme_documents_drive_credentials_file():
    assert 'credentials.json' in README
