from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from src.utils.abnt import ABNTUtils
from src.contracts import FragmentPayload, FragmentRecord
from src.domains import (
    BibliographicResource,
    CompilationFragment,
    Fragment,
)
from src.repositories.eager_loading import related_resource_options


class FragmentRepository:
    """Persists fragments and resolves their associated work titles."""

    def __init__(self, session: Session):
        self.session = session

    def count_fragments(self) -> int:
        return self.session.scalar(
            select(func.count()).select_from(Fragment)
        ) or 0

    def fragment_counts_by_work(self) -> dict[int, int]:
        rows = self.session.execute(
            select(Fragment.bib_res_id, func.count(Fragment.id))
            .group_by(Fragment.bib_res_id)
        )
        return {
            bib_res_id: count
            for bib_res_id, count in rows
        }

    def _fragments_statement(self):
        return select(Fragment).options(
            *related_resource_options(
                selectinload(Fragment.bibliographic_resource)
            )
        )

    def list_fragments(self) -> list[FragmentRecord]:
        fragments = self.session.scalars(
            self._fragments_statement().order_by(
                Fragment.created_at.desc(),
                Fragment.id.desc(),
            )
        ).all()
        return self._records(fragments)

    def list_fragments_for_resource(
        self,
        bib_res_id: int,
    ) -> list[FragmentRecord]:
        fragments = self.session.scalars(
            self._fragments_statement()
            .where(Fragment.bib_res_id == bib_res_id)
            .order_by(Fragment.created_at.desc(), Fragment.id.desc())
        ).all()
        return self._records(fragments)

    def search_fragments(
        self,
        query: str,
        limit: int = 4,
    ) -> list[FragmentRecord]:
        term = query.strip().casefold()
        if not term:
            return []
        fragments = self.session.scalars(
            self._fragments_statement()
            .where(
                func.casefold(Fragment.excerpt).contains(
                    term, autoescape=True
                )
            )
            .order_by(Fragment.created_at.desc(), Fragment.id.desc())
            .limit(limit)
        ).all()
        return self._records(fragments)

    def _records(
        self,
        fragments: list[Fragment],
    ) -> list[FragmentRecord]:
        records: list[FragmentRecord] = []
        for fragment in fragments:
            resource = fragment.bibliographic_resource
            work = resource.specific_work
            records.append({
                'id': fragment.id,
                'fragment_type': fragment.fragment_type,
                'excerpt': fragment.excerpt,
                'bib_res_id': fragment.bib_res_id,
                'work_title': (
                    work.title if work is not None else 'Obra sem detalhes'
                ),
                'citation_author': ABNTUtils.citation_author(
                    resource.authors,
                    work,
                ),
                'display_year': work.display_year if work is not None else '',
                'location_type': fragment.location_type,
                'location_value': fragment.location_value,
                'created_at': fragment.created_at,
            })
        return records

    def create(self, payload: FragmentPayload) -> int:
        resource = self.session.get(
            BibliographicResource, payload['bib_res_id']
        )
        if resource is None:
            raise ValueError('A obra selecionada não está mais disponível.')

        fragment = Fragment(
            fragment_type=payload['fragment_type'],
            excerpt=payload['excerpt'],
            bib_res_id=payload['bib_res_id'],
            location_type=payload['location_type'],
            location_value=payload['location_value'],
        )
        self.session.add(fragment)
        self.session.commit()
        return fragment.id

    def update(self, fragment_id: int, payload: FragmentPayload) -> None:
        fragment = self.session.get(Fragment, fragment_id)
        if fragment is None:
            raise ValueError('O fragmento selecionado não está disponível.')
        if self.session.get(
            BibliographicResource,
            payload['bib_res_id'],
        ) is None:
            raise ValueError('A obra selecionada não está mais disponível.')

        fragment.fragment_type = payload['fragment_type']
        fragment.excerpt = payload['excerpt']
        fragment.bib_res_id = payload['bib_res_id']
        fragment.location_type = payload['location_type']
        fragment.location_value = payload['location_value']
        self.session.commit()

    def delete(self, fragment_id: int) -> None:
        fragment = self.session.get(Fragment, fragment_id)
        if fragment is None:
            raise ValueError('O fragmento selecionado não está disponível.')
        self.session.execute(
            delete(CompilationFragment).where(
                CompilationFragment.fragment_id == fragment_id
            )
        )
        self.session.delete(fragment)
        self.session.commit()
