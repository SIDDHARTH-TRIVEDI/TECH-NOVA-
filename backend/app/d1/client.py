"""Calls to the Cloudflare D1 HTTP API. Nothing here logs or returns the token, the IDs or the values of a statement."""

import logging
import time

import httpx

logger = logging.getLogger(__name__)


class D1Error(Exception):
    """D1 refused the request, so nothing was changed. The message is D1's own, without any values."""


class D1Unavailable(D1Error):
    """D1 could not be reached. `sent` tells whether the request may have been carried out all the same."""

    def __init__(self, message: str, sent: bool = False):
        super().__init__(message)
        self.sent = sent


class D1Misconfigured(D1Error):
    """The token, the account ID or the database ID is wrong."""


Statement = tuple[str, list]


class D1Client:
    def __init__(self, account_id: str, database_id: str, token: str, url: str, timeout: float = 10):
        self._path = f"{url.rstrip('/')}/accounts/{account_id}/d1/database/{database_id}"
        self._http = httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=timeout)

    def close(self) -> None:
        self._http.close()

    def _post(self, path: str, statements: list[Statement], timeout: float | None) -> list[dict]:
        body = {"batch": [{"sql": sql, "params": params} if params else {"sql": sql} for sql, params in statements]}
        try:
            response = self._http.post(self._path + path, json=body, **({"timeout": timeout} if timeout else {}))
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as error:
            raise D1Unavailable(f"Cloudflare D1 cannot be reached ({type(error).__name__})") from None
        except httpx.HTTPError as error:
            raise D1Unavailable(f"The connection to Cloudflare D1 broke off ({type(error).__name__})", sent=True) from None
        status = response.status_code
        try:
            answer = response.json()
            errors = "; ".join(str(e.get("message", ""))[:300] for e in answer.get("errors") or [])
        except (ValueError, AttributeError):
            answer, errors = {}, ""
        if status == 429:
            raise D1Unavailable("Cloudflare D1 is receiving too many requests")
        if status in (401, 403, 404):
            raise D1Misconfigured(
                f"Cloudflare refused access to the D1 database (HTTP {status}). Check CLOUDFLARE_API_TOKEN (permission D1 > Edit), "
                "CLOUDFLARE_ACCOUNT_ID and D1_DATABASE_ID"
            )
        if status >= 500 or not answer:
            raise D1Unavailable(f"Cloudflare D1 answered with HTTP {status}", sent=True)
        if not answer.get("success"):
            raise D1Error(errors or f"HTTP {status}")
        return answer["result"]

    def write(self, statements: list[Statement], timeout: float | None = None) -> list[int]:
        """One attempt, all or nothing. Returns how many rows each statement changed."""
        return [result["meta"].get("changes", 0) for result in self._post("/query", statements, timeout)]

    def read(self, statements: list[Statement], attempts: int = 3) -> list[list[list]]:
        """The rows of each statement. Reading again does no harm, so a failed attempt is repeated."""
        for attempt in range(1, attempts + 1):
            try:
                # /query returns objects, in which columns with the same name disappear. /raw returns lists.
                return [result["results"]["rows"] for result in self._post("/raw", statements, 30)]
            except D1Unavailable:
                if attempt == attempts:
                    raise
                time.sleep(attempt)
        raise AssertionError

    def rows(self, sql: str, *params, attempts: int = 3) -> list[list]:
        return self.read([(sql, list(params))], attempts)[0]
