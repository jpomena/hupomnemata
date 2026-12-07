"""Serviço de Inteligência Artificial e Cognição do Hupomnemata (Menu Nous).
Integração com Google Gemini (BYOK), descoberta dinâmica de modelos, síntese epistemológica e gestão de metadados.
"""

from collections.abc import Callable
import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx

from src.db.db import SessionLocal
from src.domains import BibliographicResource
from src.services.settings_service import SettingsService
from src.services.knowledge_service import KnowledgeService
from src.utils.error_log import log_exception

MAGAZINE_SYNTHESIS_REFUSAL = (
    "Revistas são contêineres estruturais do acervo (guarda-chuva de artigos "
    "e coleções periódicas) e não recebem síntese epistemológica. "
    "Gere a síntese para os artigos vinculados a ela."
)

# Modelos conhecidos em ordem de preferência analítica. A lista é apenas um
# desempate local: a disponibilidade real é sempre confirmada via API.
KNOWN_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
    "gemini-1.5-flash-latest",
    "gemini-1.5-pro",
    "gemini-1.5-pro-latest",
    "gemini-pro",
]


class NousAIService:
    """Orquestra operações de inteligência artificial, BYOK e enriquecimento de obras."""

    def __init__(
        self,
        settings_service: Optional[SettingsService] = None,
        knowledge_service: Optional[KnowledgeService] = None,
    ) -> None:
        self.settings_service = settings_service or SettingsService()
        self.knowledge_service = knowledge_service or KnowledgeService()
        self.preferred_model: str = "gemini-1.5-flash"
        self._models_cache: Dict[str, List[str]] = {}
        self._clients: Dict[Tuple[str, float], httpx.Client] = {}

    def get_api_key(self) -> str:
        """Recupera a chave de API do Gemini persistida nas configurações."""
        settings = self.settings_service.load_settings()
        return getattr(settings, "gemini_api_key", "") or ""

    def has_api_key(self) -> bool:
        """Verifica se há chave de API do Gemini cadastrada nas configurações."""
        return bool(self.get_api_key().strip())

    def save_api_key(self, api_key: str) -> bool:
        """Salva a chave de API do Gemini no arquivo de preferências do usuário."""
        settings = self.settings_service.load_settings()
        settings.gemini_api_key = api_key.strip()
        return self.settings_service.save_settings(settings)

    def _client_for(self, key: str, timeout: float) -> httpx.Client:
        """Reaproveita o cliente autenticado por chave e timeout (sem chave em URL)."""
        client_key = (hashlib.sha256(key.encode("utf-8")).hexdigest(), timeout)
        client = self._clients.get(client_key)
        if client is None:
            client = httpx.Client(
                timeout=timeout,
                headers={'x-goog-api-key': key},
            )
            self._clients[client_key] = client
        return client

    def discover_available_models(self, key: str) -> List[str]:
        """Consulta na API do Google quais modelos exatos estão ativos e provisionados para esta chave."""
        url = "https://generativelanguage.googleapis.com/v1beta/models"
        try:
            client = self._client_for(key, 12.0)
            if not hasattr(client, "get"):
                return []
            res = client.get(url)
            if res.status_code == 200:
                data = res.json()
                models = data.get("models", [])
                active_models = []
                for m in models:
                    name = m.get("name", "")
                    methods = m.get("supportedGenerationMethods", [])
                    if "generateContent" in methods:
                        clean_name = name.removeprefix("models/")
                        active_models.append(clean_name)
                return active_models
        except Exception as exc:
            log_exception("NousAIService.discover_available_models", exc)
        return []

    def get_candidate_models(self, key: str) -> List[str]:
        """Retorna a lista priorizada de modelos disponíveis para a chave informada."""
        # Cacheia também o fallback: rede ruim não pode rediscover a cada obra do lote.
        cache_key = hashlib.sha256(key.encode("utf-8")).hexdigest()
        cached = self._models_cache.get(cache_key)
        if cached is not None:
            return list(cached)

        discovered = self.discover_available_models(key)
        candidates: List[str] = []

        if discovered:
            # Ordena os modelos descobertos pela nossa ordem de preferência
            for pref in KNOWN_MODELS:
                for d in discovered:
                    if (pref == d or pref in d) and d not in candidates:
                        candidates.append(d)
            # Adiciona quaisquer outros modelos suportados retornados pelo Google
            for d in discovered:
                if d not in candidates:
                    candidates.append(d)

        # Se a descoberta remota falhar, usa lista padrão resiliente
        if not candidates:
            candidates = [
                "gemini-1.5-flash",
                "gemini-2.0-flash",
                "gemini-1.5-pro",
                "gemini-pro",
            ]

        self._models_cache[cache_key] = candidates
        return list(candidates)

    def test_connection(self, api_key: Optional[str] = None) -> Tuple[bool, str]:
        """Testa se a chave de API fornecida consegue autenticar e responder no Gemini."""
        key = (api_key if api_key is not None else self.get_api_key()).strip()
        if not key:
            return False, "Nenhuma chave de API foi fornecida."

        candidates = self.get_candidate_models(key)

        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": "Responda apenas a palavra: OK"}
                    ]
                }
            ],
            "generationConfig": {
                "maxOutputTokens": 10,
                "temperature": 0.1,
            },
        }

        last_error = ""
        for model in candidates:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                response = self._client_for(key, 15.0).post(url, json=payload)
                if response.status_code == 200:
                    self.preferred_model = model
                    return True, f"Conexão com Google Gemini ({model}) estabelecida com sucesso!"
                elif response.status_code == 404:
                    last_error = f"Modelo {model} retornou 404."
                    continue
                elif response.status_code in {400, 401, 403}:
                    try:
                        err_data = response.json()
                        msg = err_data.get("error", {}).get("message", "Chave de API inválida.")
                    except Exception as exc:
                        log_exception(
                            "NousAIService.test_connection: erro HTTP não-JSON",
                            exc,
                        )
                        msg = f"Erro de autenticação HTTP {response.status_code}"

                    # Se for explicitamente chave inválida, encerra imediatamente
                    if "key not valid" in msg.lower() or "api_key_invalid" in msg.lower():
                        return False, f"Chave de API inválida: {msg}"

                    # Se for modelo não suportado nesta região ou cota, tenta o próximo modelo
                    last_error = f"Modelo {model}: {msg}"
                    continue
                else:
                    last_error = f"Serviço retornou status HTTP {response.status_code}."
            except httpx.ConnectTimeout:
                return False, "Tempo de conexão esgotado ao contatar os servidores do Google."
            except httpx.RequestError as exc:
                return False, f"Erro de rede ao conectar: {exc}"
            except Exception as exc:
                log_exception("NousAIService.test_connection", exc)
                return False, f"Erro inesperado: {exc}"

        return False, last_error or "Nenhum modelo Gemini suportado respondeu com sucesso."

    def generate_work_description(self, work_id: int) -> Tuple[bool, str]:
        """Gera síntese conceitual e epistemológica de uma obra através da IA do Gemini."""
        key = self.get_api_key()
        if not key:
            return False, "Configure sua chave de API no Menu Nous (BYOK) antes de gerar."

        with SessionLocal() as session:
            resource = session.get(BibliographicResource, work_id)
            if not resource:
                return False, f"Obra #{work_id} não encontrada no acervo."

            # Revistas são contêineres guarda-chuva: não são obras substantivas
            # em nenhuma outra camada do aplicativo e, portanto, não recebem
            # síntese epistemológica (nem entram na malha de conhecimento).
            if resource.is_magazine:
                return False, MAGAZINE_SYNTHESIS_REFUSAL

            sw = resource.specific_work
            title = getattr(sw, "title", "Obra sem título") if sw else "Obra sem título"
            subtitle = getattr(sw, "subtitle", "") if sw else ""
            year = getattr(sw, "display_year", "") if sw else ""
            abstract = getattr(sw, "abstract", "") if sw else ""
            work_type = sw.__class__.__name__ if sw else "Recurso Bibliográfico"

            author_names = []
            if hasattr(resource, "authors"):
                for a in resource.authors:
                    parts = [p for p in [getattr(a, "given_names", ""), getattr(a, "last_name", "")] if p]
                    if parts:
                        author_names.append(" ".join(parts))
            authors_str = ", ".join(author_names) if author_names else "Autoria não informada"

            prompt = (
                "Você é um indexador acadêmico e bibliográfico de alta precisão semântica.\n"
                "Produza uma síntese analítica e conceitualmente densa (de 1 a 2 parágrafos "
                "em português do Brasil), otimizada para recuperação de informação e clusterização "
                "temática, para a seguinte obra:\n"
                f"- Título: {title}\n"
                f"- Subtítulo: {subtitle or 'Nenhum'}\n"
                f"- Autoria: {authors_str}\n"
                f"- Tipo de Obra: {work_type}\n"
                f"- Ano de Publicação: {year or 's.d.'}\n"
                f"- Resumo/Anotações existentes: {abstract or 'Nenhum'}\n\n"
                "Diretrizes de elaboração:\n"
                "1. Respeite a natureza da obra (teórica, empírica, dogmática, histórica ou técnica), "
                "sem forçar jargão filosófico ou epistemológico onde não couber.\n"
                "2. Explicite o objeto central de estudo, o recorte temático, os conceitos-chave, "
                "a abordagem metodológica e o domínio disciplinar.\n"
                "3. Mencione tradições teóricas ou outros autores apenas se fizerem parte direta "
                "do escopo da obra ou das anotações fornecidas, evitando associações especulativas.\n"
                "4. Caso não haja resumo disponível e a obra não seja amplamente conhecida, "
                "restrinja-se a desdobrar com precisão semântica os termos do título e subtítulo, "
                "sem inventar teses ou conclusões.\n"
                "5. Escreva em prosa direta e substantiva, com alta densidade de termos técnicos da área, "
                "sem introduções genéricas ('Esta obra aborda...'), adjetivação vazia ou bullet points.\n"
            )

            payload = {
                "contents": [
                    {
                        "parts": [
                            {"text": prompt}
                        ]
                    }
                ],
                "generationConfig": {
                    "temperature": 0.4,
                    "maxOutputTokens": 600,
                },
            }

            candidates = self.get_candidate_models(key)
            if self.preferred_model in candidates:
                models_to_try = [self.preferred_model] + [m for m in candidates if m != self.preferred_model]
            else:
                models_to_try = candidates

            generated_text = ""
            success = False
            last_err = ""

            for model in models_to_try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                try:
                    response = self._client_for(key, 30.0).post(url, json=payload)
                    if response.status_code == 200:
                        data = response.json()
                        candidates_data = data.get("candidates", [])
                        if not candidates_data:
                            continue
                        parts = candidates_data[0].get("content", {}).get("parts", [])
                        if not parts or "text" not in parts[0]:
                            continue
                        generated_text = parts[0]["text"].strip()
                        self.preferred_model = model
                        resource.llm_description = generated_text
                        session.commit()
                        success = True
                        break
                    elif response.status_code == 404:
                        last_err = f"Modelo {model} retornou 404."
                        continue
                    else:
                        try:
                            msg = response.json().get("error", {}).get("message", response.text)
                        except Exception as exc:
                            log_exception(
                                "NousAIService.generate_work_description: erro HTTP não-JSON",
                                exc,
                            )
                            msg = response.text
                        return False, f"Erro da API Gemini (HTTP {response.status_code}): {msg}"
                except Exception as exc:
                    log_exception("NousAIService.generate_work_description", exc)
                    return False, f"Falha na comunicação: {exc}"

            if not success:
                return False, last_err or "Não foi possível obter resposta dos modelos Gemini."

        # Re-vetoriza a obra na malha de saberes
        try:
            self.knowledge_service.revectorize_work(work_id)
        except Exception as k_err:
            log_exception("NousAIService.revectorize_work", k_err)

        return True, generated_text

    def override_work_description(self, work_id: int, custom_text: Optional[str]) -> bool:
        """Permite ao usuário definir ou remover sua própria descrição personalizada da obra."""
        with SessionLocal() as session:
            resource = session.get(BibliographicResource, work_id)
            if not resource:
                return False
            resource.custom_description = custom_text.strip() if custom_text and custom_text.strip() else None
            session.commit()

        # Re-vetoriza para atualizar embeddings com a síntese preferida pelo usuário
        try:
            self.knowledge_service.revectorize_work(work_id)
        except Exception as k_err:
            log_exception("Falha ao re-vetorizar obra após síntese", k_err)

        return True

    def list_works_ai_status(self) -> List[Dict[str, Any]]:
        """Retorna todas as obras com seu status de síntese e metadados."""
        with SessionLocal() as session:
            resources = list(session.query(BibliographicResource).all())
            items = []
            for res in resources:
                # Revistas (Magazine) atuam como guarda-chuva de artigos e
                # coleções periódicas: não são contabilizadas como obras no
                # Acervo nem na malha, logo também não recebem síntese do Nous.
                if res.is_magazine:
                    continue
                sw = res.specific_work
                title = getattr(sw, "title", f"Obra #{res.id}") if sw else f"Obra #{res.id}"
                year = getattr(sw, "display_year", "") if sw else ""

                author_names = []
                if hasattr(res, "authors"):
                    for a in res.authors:
                        parts = [p for p in [getattr(a, "given_names", ""), getattr(a, "last_name", "")] if p]
                        if parts:
                            author_names.append(" ".join(parts))
                authors_str = ", ".join(author_names) if author_names else "Sem autoria informada"

                has_custom = bool(res.custom_description and res.custom_description.strip())
                has_llm = bool(res.llm_description and res.llm_description.strip())

                if has_custom:
                    status_label = "Personalizada"
                    status_color = "#5A6B7C"
                elif has_llm:
                    status_label = "Síntese IA"
                    status_color = "#896200"
                else:
                    status_label = "Pendente"
                    status_color = "#86868f"

                effective = res.effective_description
                snippet = (effective[:120] + "...") if len(effective) > 120 else effective

                items.append({
                    "id": res.id,
                    "title": title,
                    "authors": authors_str,
                    "year": year,
                    "has_custom": has_custom,
                    "has_llm": has_llm,
                    "status_label": status_label,
                    "status_color": status_color,
                    "llm_description": res.llm_description or "",
                    "custom_description": res.custom_description or "",
                    "effective_description": effective,
                    "snippet": snippet,
                })
            return items

    def generate_batch_pending(
        self,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
        on_work_completed: Optional[Callable[[int, bool, str], None]] = None,
    ) -> Dict[str, Any]:
        """Gera sínteses por IA em lote para todas as obras pendentes do acervo."""
        works = self.list_works_ai_status()
        pending = [w for w in works if not w["has_llm"] and not w["has_custom"]]
        total = len(pending)

        success = 0
        failed = 0
        errors = []

        for idx, item in enumerate(pending, 1):
            w_id = item["id"]
            w_title = item["title"]
            if on_progress:
                on_progress(idx, total, w_title)

            ok, msg = self.generate_work_description(w_id)
            if ok:
                success += 1
            else:
                failed += 1
                errors.append(f"{w_title}: {msg}")

            if on_work_completed:
                on_work_completed(w_id, ok, msg)

        return {
            "total": total,
            "success": success,
            "failed": failed,
            "errors": errors,
        }

    def extract_reference_metadata(
        self,
        raw_text: str,
        target_work_type: Optional[str] = None,
    ) -> Tuple[bool, Dict[str, Any], str]:
        """Extrai metadados estruturados de uma referência bibliográfica via IA do Nous (Gemini).

        Requer chave de API ativa. Caso ausente, recusa a operação e solicita a chave.
        """
        key = self.get_api_key().strip()
        if not key:
            return (
                False,
                {},
                "Nenhuma chave de API do Nous (Google Gemini) configurada. "
                "Cadastre sua chave no Menu Nous (BYOK) para utilizar a importação reversa.",
            )

        clean_ref = raw_text.strip()
        if not clean_ref:
            return False, {}, "Texto da referência está vazio."

        work_type = target_work_type or "editorial_monograph"

        prompt = (
            "Você é o mecanismo cognitivo NOUS do software bibliográfico Hupomnemata.\n"
            "Analise a referência bibliográfica abaixo e extraia seus componentes em formato JSON estrito.\n\n"
            f"Tipo de obra alvo pré-selecionado: {work_type}\n"
            f"Referência bibliográfica:\n\"\"\"{clean_ref}\"\"\"\n\n"
            "Regras e esquema JSON esperado:\n"
            "Retorne EXCLUSIVAMENTE um objeto JSON válido (sem cercadura de markdown ```json, sem introdução).\n\n"
            "{\n"
            '  "suggested_work_type": "Classificação cognitiva precisa da obra. Opções permitidas:\n'
            '    - \'editorial_monograph\': livro integral, monografia comercial ou capítulo de livro coletivo (\'In:\')\n'
            '    - \'journal_article\': artigo publicado em revista científica/periódico acadêmico\n'
            '    - \'academic_monograph\': tese de doutorado, dissertação de mestrado ou TCC\n'
            '    - \'monographic_proceedings\': trabalho publicado em anais de evento/congresso\n'
            '    - \'newspaper_article\': artigo ou notícia em jornal diário ou periódico de notícias\n'
            '    - \'statute\': legislação, constituição, lei, decreto, portaria ou resolução governamental\n'
            '    - \'caselaw\': jurisprudência, acórdão, sentença, decisão monocrática ou súmula de tribunal\n'
            '    - \'miscellaneous_digital_document\': documento web, post de blog ou página online",\n'
            '  "title": "Título principal da obra (sem subtítulo, obrigatório)",\n'
            '  "subtitle": "Subtítulo da obra após dois-pontos ou travessão (se houver, senão null)",\n'
            '  "authors": [{"name": "Prenome Sobrenome (ou Sobrenome, Prenomes se ABNT)", "corporation": false}],\n'
            '  "date_anchor": "Ano ou data de publicação (ex: \'2014\' ou \'15/03/2021\'; obrigatório)",\n'
            '  "publisher": "Editora do livro ou instituição publicadora. ATENÇÃO: NUNCA coloque revista científica '
            'aqui! Em periódicos, use \'[s.n.]\'",\n'
            '  "publication_place": "Local/Cidade da publicação (se não houver use \'[s.l.]\')",\n'
            '  "edition": "Número da edição se houver (ex: 2)",\n'
            '  "journal_title": "Nome do periódico/revista científica (CRÍTICO: preencher em journal_article e '
            'newspaper_article; NUNCA em livros)",\n'
            '  "volume": "Volume do periódico ou livro se houver",\n'
            '  "number": "Número do fascículo da revista (padrão 1 se não houver)",\n'
            '  "part_start_page": "Página inicial se houver",\n'
            '  "part_end_page": "Página final se houver",\n'
            '  "doi": "DOI se houver no texto",\n'
            '  "isbn": "ISBN se houver",\n'
            '  "issn": "ISSN se houver",\n'
            '  "url": "URL se houver no texto",\n'
            '  "viewed_at": "Data de acesso em DD/MM/AAAA se houver menção a acesso online",\n'
            '  "court": "Tribunal competente (para caselaw, ex: \'Supremo Tribunal Federal\', \'TJSP\')",\n'
            '  "panel": "Órgão julgador ou turma (para caselaw, ex: \'Segunda Turma\')",\n'
            '  "region": "Região ou tribunal (para caselaw, ex: \'STF\', \'TRF4\')",\n'
            '  "decision_type": "Tipo da decisão judicial (para caselaw, ex: \'Acórdão\', \'Sentença\')",\n'
            '  "decision_date": "Data da decisão em DD/MM/AAAA (para caselaw)",\n'
            '  "case_number": "Número do processo/recurso (para caselaw, ex: \'RE 583.955\')",\n'
            '  "rapporteur": "Relator da decisão (para caselaw, ex: \'Min. Gilmar Mendes\')",\n'
            '  "promulgation_date": "Data de promulgação em DD/MM/AAAA (para statute)",\n'
            '  "publication_media": "Veículo de publicação oficial (para statute e caselaw, ex: \'DOU\', \'DJe\')"\n'
            "}\n\n"
            "Diretrizes de Distinção Rigorosa:\n"
            "- Artigo vs Livro: O artigo de revista tem 'title' (título do artigo) e 'journal_title' (nome da revista)."
            " A editora em 'publisher' deve ser '[s.n.]'. Livros têm editora em 'publisher' e NUNCA 'journal_title'.\n"
            "- Se o 'Tipo de obra alvo pré-selecionado' estiver incorreto em relação à estrutura da referência, "
            "indique a tipologia correta em 'suggested_work_type'.\n"
        )

        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 800,
            },
        }

        candidates = self.get_candidate_models(key)
        if self.preferred_model in candidates:
            models_to_try = [self.preferred_model] + [m for m in candidates if m != self.preferred_model]
        else:
            models_to_try = candidates

        last_err = ""
        for model in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                response = self._client_for(key, 30.0).post(url, json=payload)
                if response.status_code == 200:
                    data = response.json()
                    candidates_data = data.get("candidates", [])
                    if not candidates_data:
                        continue
                    parts = candidates_data[0].get("content", {}).get("parts", [])
                    if not parts or "text" not in parts[0]:
                        continue
                    raw_json_str = parts[0]["text"].strip()
                    # Remove possíveis fences de código ```json ... ```
                    if raw_json_str.startswith("```"):
                        raw_json_str = re.sub(r"^```(?:json)?\s*", "", raw_json_str)
                        raw_json_str = re.sub(r"\s*```$", "", raw_json_str)

                    extracted = json.loads(raw_json_str)
                    if not isinstance(extracted, dict):
                        continue

                    # Validação e normalização de tipo cognitivo sugerido
                    valid_types = {
                        "editorial_monograph",
                        "journal_article",
                        "academic_monograph",
                        "monographic_proceedings",
                        "newspaper_article",
                        "statute",
                        "caselaw",
                        "miscellaneous_digital_document",
                    }
                    suggested = str(extracted.get("suggested_work_type") or "").strip()
                    if suggested in valid_types:
                        extracted["suggested_work_type"] = suggested
                    else:
                        extracted["suggested_work_type"] = work_type

                    extracted["work_type"] = work_type

                    if not extracted.get("title"):
                        extracted["title"] = clean_ref[:60]
                    if not extracted.get("publication_place"):
                        extracted["publication_place"] = "[s.l.]"
                    if not extracted.get("publisher"):
                        extracted["publisher"] = "[s.n.]"
                    if not extracted.get("date_anchor"):
                        year_match = re.search(r"\b(19\d\d|20\d\d)\b", clean_ref)
                        if year_match:
                            extracted["date_anchor"] = year_match.group(1)
                        else:
                            extracted["date_precision"] = "Data desconhecida"

                    # Sanitização preventiva para periódicos
                    if work_type == "journal_article" or extracted.get("suggested_work_type") == "journal_article":
                        j_name = extracted.get("journal_title")
                        pub_name = extracted.get("publisher")
                        # Se o modelo colocou o periódico em publisher e não em journal_title
                        if not j_name and pub_name and pub_name != "[s.n.]":
                            extracted["journal_title"] = pub_name
                            extracted["publisher"] = "[s.n.]"
                        elif j_name and pub_name == j_name:
                            extracted["publisher"] = "[s.n.]"

                        if not extracted.get("number"):
                            extracted["number"] = 1
                        extracted["is_partial"] = True
                        raw_anchor = str(extracted.get("date_anchor") or "").strip()
                        if "/" not in raw_anchor and len(raw_anchor) == 4 and raw_anchor.isdigit():
                            extracted["date_anchor"] = f"01/{raw_anchor}"

                    self.preferred_model = model
                    return True, extracted, "Metadados extraídos com sucesso pelo Nous."
                elif response.status_code == 404:
                    last_err = f"Modelo {model} retornou 404."
                    continue
                else:
                    try:
                        msg = response.json().get("error", {}).get("message", response.text)
                    except Exception as exc:
                        log_exception(
                            "NousAIService.extract_reference_metadata: erro HTTP não-JSON",
                            exc,
                        )
                        msg = response.text
                    return False, {}, f"Erro da API Gemini (HTTP {response.status_code}): {msg}"
            except json.JSONDecodeError as exc:
                log_exception("NousAIService.extract_reference_metadata - JSONDecodeError", exc)
                return False, {}, f"Falha ao interpretar resposta estruturada do Nous: {exc}"
            except Exception as exc:
                log_exception("NousAIService.extract_reference_metadata", exc)
                return False, {}, f"Falha na comunicação com o Nous: {exc}"

        return False, {}, last_err or "Não foi possível obter resposta dos modelos Gemini disponíveis."

    def batch_extract_references(
        self,
        items: List[Tuple[str, str]],
        on_progress: Optional[Callable[[int, int, str], None]] = None,
    ) -> List[Dict[str, Any]]:
        """Processa sequencialmente uma lista de workloads (texto_bruto, tipo_obra) no Nous."""
        total = len(items)
        results = []
        for idx, (raw_text, work_type) in enumerate(items, 1):
            snippet = (raw_text[:40] + "...") if len(raw_text) > 40 else raw_text
            if on_progress:
                on_progress(idx, total, snippet)
            ok, meta, msg = self.extract_reference_metadata(raw_text, work_type)
            results.append({
                "index": idx,
                "raw_text": raw_text,
                "work_type": work_type,
                "success": ok,
                "metadata": meta,
                "error": msg if not ok else None,
            })
        return results
