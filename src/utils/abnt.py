from datetime import date, datetime
from typing import Iterable, TYPE_CHECKING, List, Tuple
from .types import TextStyle

if TYPE_CHECKING:

    from src.domains import Author, BibliographicResource


class ABNTUtils:
    TITLE_PARTICLES = {
        'a', 'as', 'da', 'das', 'de', 'do', 'dos',
        'o', 'os', 'um', 'uma', 'umas', 'uns',
    }

    @staticmethod
    def fmt_authors(authors: Iterable['Author']) -> str:
        '''
        Padroniza a lista de autores para qualquer referência ABNT.
        Ex: SILVA, J.; SANTOS, M.
        Ex: BRASIL. Ministério da Saúde.
        '''
        authors_strs = []
        if not authors:
            return ''

        for a in authors:
            if not a.corporation:
                # 1. Sem espaço no começo (o join já cuida da separação)
                if a.given_names_initials:
                    authors_strs.append(
                        f'{a.last_name.upper()}, {a.given_names_initials}'
                    )
                else:
                    authors_strs.append(a.last_name.upper())
            else:
                full_name = f'{a.given_names}'.strip()

                if a.jurisdiction:
                    authors_strs.append(
                        f'{a.jurisdiction.given_names.upper()}. {full_name}.'
                    )
                else:
                    authors_strs.append(full_name.upper())

        return '; '.join(authors_strs)

    @staticmethod
    def citation_name(value: str | None) -> str:
        '''Normaliza um nome para citação: "SILVA" -> "Silva".'''
        value = (value or '').strip()
        if not value:
            return ''
        return value[0].upper() + value[1:].lower()

    @staticmethod
    def citation_author(
        authors: Iterable['Author'],
        work: 'BibliographicResource | None' = None,
    ) -> str:
        '''Autoria abreviada para citações: Silva; IBGE; Brasil. Ministério.

        Sem autoria, recorre ao título da obra (formato ABNT de entrada).
        '''
        names: list[str] = []
        for author in authors or []:
            if not author.corporation:
                names.append(ABNTUtils.citation_name(author.last_name))
                continue
            if (author.acronym or '').strip():
                names.append(author.acronym.strip())
                continue
            legal = ABNTUtils.citation_name(author.given_names)
            if author.jurisdiction is not None:
                place = ABNTUtils.citation_name(
                    author.jurisdiction.given_names
                )
                legal = f'{place}. {legal}' if legal else place
            names.append(legal)

        citation = '; '.join(name for name in names if name)
        if citation or work is None:
            return citation

        title = ABNTUtils.format_title_without_author(
            work.title,
            preserve_title_spelling=work.preserve_title_spelling,
        )
        return (
            title if work.preserve_title_spelling
            else ABNTUtils.citation_name(title)
        )

    @staticmethod
    def author_names(authors: Iterable['Author']) -> str:
        '''Autoria por extenso para exibição em tabelas e listas.'''
        names: list[str] = []
        for author in authors or []:
            if author.corporation:
                legal = (
                    author.acronym
                    or author.given_names
                    or author.last_name
                    or ''
                ).strip()
                if author.jurisdiction is not None and not author.acronym:
                    place = (
                        author.jurisdiction.given_names
                        or author.jurisdiction.last_name
                        or ''
                    ).strip()
                    if place and place != legal:
                        legal = f'{place}. {legal}' if legal else place
                if legal:
                    names.append(legal)
                continue
            full = f'{author.given_names or ""} {author.last_name or ""}'.strip()
            if full:
                names.append(full)
        return ', '.join(names)

    @staticmethod
    def format_title_without_author(
        title: str,
        preserve_title_spelling: bool = False,
    ) -> str:
        words = title.strip().split()
        for index, word in enumerate(words):
            words[index] = word.upper()
            if word.casefold() not in ABNTUtils.TITLE_PARTICLES:
                break
        return ' '.join(words)

    @staticmethod
    def format_part_header(
        partial_bibliographic_resource: BibliographicResource
    ) -> List[Tuple[str, TextStyle]]:
        '''Monta a string inicial de autoria e título da parte (capítulo, etc).
        '''
        work = partial_bibliographic_resource.specific_work
        if work is None:
            raise ValueError(
                f'O recurso bibliográfico ID '
                f'{partial_bibliographic_resource.id} '
                'não possui nenhuma obra específica associada.'
            )

        parts = []
        author_text = ABNTUtils.fmt_authors(
            partial_bibliographic_resource.authors
        )
        parts.append((author_text, TextStyle.NORMAL))
        title = (
            work.title
            if author_text
            else ABNTUtils.format_title_without_author(
                work.title,
                preserve_title_spelling=work.preserve_title_spelling,
            )
        )
        parts.append((
            f'{" " if author_text else ""}{title}',
            TextStyle.NORMAL
        ))
        if work.subtitle:
            parts.append((
                f': {work.subtitle}',
                TextStyle.NORMAL
            ))
        return parts

    @staticmethod
    def format_title_and_subtitle(
        title: str,
        subtitle: str | None = None,
        title_style: TextStyle = TextStyle.NORMAL,
        without_author: bool = False,
        preserve_title_spelling: bool = False,
    ) -> List[Tuple[str, TextStyle]]:
        '''
        Formata título e subtítulo. O estilo do título pode variar
        (negrito na obra principal, normal na parte).
        O subtítulo, segundo a ABNT, nunca recebe destaque (sempre normal).
        '''
        title_text = (
            title.strip()
            if preserve_title_spelling
            else title.strip().lower()
        )
        if without_author and title_text:
            title_text = ABNTUtils.format_title_without_author(
                title_text,
                preserve_title_spelling=preserve_title_spelling,
            )
        elif title_text and not preserve_title_spelling:
            title_text = title_text.lower().capitalize()
        subtitle_text = subtitle.strip() if subtitle else ''

        parts = []
        parts.append((
            f'{" " if not without_author else ""}{title_text}',
            title_style,
        ))

        if subtitle_text:
            parts.append((f': {subtitle_text}', TextStyle.NORMAL))
        parts.append(('.', TextStyle.NORMAL))

        return parts

    @staticmethod
    def format_abbrev_date(
        date: date | datetime | None
    ) -> str:
        if date is None:
            return '[s.d.]'

        MESES_ABREV = {
            1: 'jan.', 2: 'fev.', 3: 'mar.', 4: 'abr.',
            5: 'maio', 6: 'jun.', 7: 'jul.', 8: 'ago.',
            9: 'set.', 10: 'out.', 11: 'nov.', 12: 'dez.'
        }
        day = date.day
        month_raw = date.month
        month = MESES_ABREV[month_raw]
        year = date.strftime('%Y')

        return f'{day} {month} {year}'

    @staticmethod
    def format_abbrev_month_year(
        date: date | datetime | None
    ) -> str:
        if date is None:
            return '[s.d.]'

        months = {
            1: 'jan.', 2: 'fev.', 3: 'mar.', 4: 'abr.',
            5: 'maio', 6: 'jun.', 7: 'jul.', 8: 'ago.',
            9: 'set.', 10: 'out.', 11: 'nov.', 12: 'dez.',
        }
        return f'{months[date.month]} {date:%Y}'

    @staticmethod
    def fmt_full_date(
            date: date | datetime | None
    ) -> str:
        if date is None:
            return '[s.d.]'

        MESES = {
            1: 'janeiro', 2: 'fevereiro', 3: 'março', 4: 'abril',
            5: 'maio', 6: 'junho', 7: 'julho', 8: 'agosto',
            9: 'setembro', 10: 'outubro', 11: 'novembro', 12: 'dezembro'
        }
        day = date.day
        month_raw = date.month
        month = MESES[month_raw]
        year = date.strftime('%Y')

        return f'{day} de {month} de {year}'
