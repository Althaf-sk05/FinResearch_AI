"""Typed HTTP client connecting the Streamlit presentation layer to FastAPI."""

from __future__ import annotations

import os
from typing import Any

import httpx


class APIError(Exception):
    """Clean user-facing API error extracted from FastAPI JSON responses."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class FinResearchAPIClient:
    """Synchronous HTTP client for all FinResearch AI backend endpoints."""

    def __init__(self, base_url: str | None = None, timeout: float = 120.0) -> None:
        env_url = os.getenv("API_BASE_URL", "http://127.0.0.1:8000/api/v1")
        configured_url = (base_url or env_url).strip().rstrip("/")
        # Accept either the backend origin or a complete /api/v1 URL in deployment secrets.
        self.base_url = (
            configured_url
            if configured_url.endswith("/api/v1")
            else f"{configured_url}/api/v1"
        )
        self.timeout = timeout

    def _request(
        self,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        clean_params = {k: v for k, v in (params or {}).items() if v is not None}
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.request(
                    method=method,
                    url=url,
                    json=json,
                    params=clean_params,
                    files=files,
                    data=data,
                )
        except httpx.ConnectError as exc:
            raise APIError(
                f"Cannot reach FastAPI backend at {self.base_url}. "
                "Start the backend server before using the dashboard.",
                status_code=503,
            ) from exc
        except httpx.TimeoutException as exc:
            raise APIError(
                "The backend request timed out. Local LLM or embedding tasks may still be processing.",
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            raise APIError(
                f"Network error communicating with backend: {exc}", status_code=502
            ) from exc

        if response.status_code == 204:
            return None

        if response.status_code >= 400:
            detail = f"Request failed with status {response.status_code}."
            try:
                body = response.json()
                if isinstance(body, dict) and "detail" in body:
                    detail = str(body["detail"])
            except Exception:
                pass
            raise APIError(detail, status_code=response.status_code)

        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            return response.json()
        return response.content

    # --- Health, Dashboard & Settings ---
    def get_health(self) -> dict[str, Any]:
        return self._request("GET", "/health")

    def get_providers_status(self) -> dict[str, Any]:
        return self._request("GET", "/providers/status")

    def get_dashboard_summary(self) -> dict[str, Any]:
        return self._request("GET", "/dashboard/summary")

    def get_settings(self) -> dict[str, Any]:
        return self._request("GET", "/settings")

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", "/settings", json=payload)

    # --- Documents ---
    def list_documents(self) -> list[dict[str, Any]]:
        return self._request("GET", "/documents")

    def upload_document(
        self,
        filename: str,
        file_bytes: bytes,
        content_type: str,
        company_name: str | None = None,
        reporting_year: int | None = None,
    ) -> dict[str, Any]:
        form_data: dict[str, Any] = {}
        if company_name and company_name.strip():
            form_data["company_name"] = company_name.strip()
        if reporting_year:
            form_data["reporting_year"] = str(reporting_year)
        return self._request(
            "POST",
            "/documents/upload",
            files={"file": (filename, file_bytes, content_type)},
            data=form_data,
        )

    def get_document_detail(self, document_id: int) -> dict[str, Any]:
        return self._request("GET", f"/documents/{document_id}")

    def summarize_document(self, document_id: int, provider: str | None = None) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/documents/{document_id}/summarize",
            params={"provider": provider} if provider else None,
        )

    def search_documents(
        self, query: str, top_k: int = 5, document_ids: list[int] | None = None
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/documents/search",
            json={"query": query, "top_k": top_k, "document_ids": document_ids},
        )

    def delete_document(self, document_id: int) -> None:
        self._request("DELETE", f"/documents/{document_id}")

    # --- Financials & Comparison ---
    def list_companies(self) -> list[dict[str, Any]]:
        return self._request("GET", "/financials/companies")

    def extract_financial_candidates(self, document_id: int) -> dict[str, Any]:
        return self._request("GET", f"/financials/extract-from-document/{document_id}")

    def analyze_financials(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/financials/analyze", json=payload)

    def get_company_financials(
        self, company_id: int, period_label: str | None = None
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/financials/companies/{company_id}",
            params={"period_label": period_label} if period_label else None,
        )

    def compare_companies(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/comparisons", json=payload)

    # --- Research Chat ---
    def list_sessions(self) -> list[dict[str, Any]]:
        return self._request("GET", "/chat/sessions")

    def create_session(self, title: str, company_id: int | None = None) -> dict[str, Any]:
        return self._request(
            "POST", "/chat/sessions", json={"title": title, "company_id": company_id}
        )

    def get_session(self, session_id: int) -> dict[str, Any]:
        return self._request("GET", f"/chat/sessions/{session_id}")

    def delete_session(self, session_id: int) -> None:
        self._request("DELETE", f"/chat/sessions/{session_id}")

    def ask_question(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/chat/ask", json=payload)

    # --- News & Risk ---
    def fetch_news(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        return self._request("POST", "/news/fetch", json=payload)

    def list_news(
        self,
        query: str | None = None,
        company_id: int | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, Any]]:
        return self._request(
            "GET",
            "/news",
            params={
                "query": query or None,
                "company_id": company_id,
                "date_from": date_from,
                "date_to": date_to,
            },
        )

    def summarize_news(self, article_id: int, provider: str | None = None) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/news/{article_id}/summarize",
            json={"provider": provider} if provider else {},
        )

    def analyze_risks(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        return self._request("POST", "/risks/analyze", json=payload)

    def list_risks(self, company_id: int | None = None) -> list[dict[str, Any]]:
        return self._request(
            "GET",
            "/risks",
            params={"company_id": company_id} if company_id is not None else None,
        )

    # --- Research Reports ---
    def generate_report(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/reports/generate", json=payload)

    def list_reports(self) -> list[dict[str, Any]]:
        return self._request("GET", "/reports")

    def get_report(self, report_id: int) -> dict[str, Any]:
        return self._request("GET", f"/reports/{report_id}")

    def download_report_bytes(self, report_id: int, export_format: str) -> bytes:
        return self._request("GET", f"/reports/{report_id}/export/{export_format}")
