import csv
import io

import dagster as dg
import requests
from bs4 import BeautifulSoup


class SurveyPlatformResource(dg.ConfigurableResource):
    """Authenticated client for a survey application. Uses cookie-session login.

    Cookie-replay auth: no machine-to-machine token exists on the app, hence we
    need to rely on cookie-session login, using browser credentials (email +
    password). Does NOT work when 2FA is enabled on the account that is used for
    login.
    """

    base_url: str
    email: str
    password: str

    def _get_csrf_token(self, html: str) -> str:
        """Extract CSRF token from page HTML.

        Args:
          html: Raw HTML of the page response

        Returns:
          The CSRF token string
        """
        soup = BeautifulSoup(html, "html.parser")

        tag = soup.find("meta", {"name": "csrf-token"})
        if tag is None:
            raise RuntimeError(
                f"No csrf-token meta tag found in html. Response starts with: {html[:300]!r}"
            )

        content = tag.get("content")
        if not isinstance(content, str):
            raise RuntimeError("csrf-token meta tag has no string content attribute")

        return content

    def _login(self) -> requests.Session:
        """Log into the survey application using email + password authentication.

        Returns:
          Active session
        """
        login_url = f"{self.base_url}/auth"

        session = requests.Session()
        page = session.get(login_url, timeout=30)
        page.raise_for_status()

        csrf_token = self._get_csrf_token(page.text)
        response = session.post(
            login_url,
            data={
                "authenticity_token": csrf_token,
                "user[email]": self.email,
                "user[password]": self.password,
            },
            headers={"X-CSRF-Token": csrf_token, "Referer": login_url},
            timeout=30,
        )
        response.raise_for_status()

        if "/auth" in response.url:
            raise dg.Failure(
                f"Login did not reach the dashboard (landed on {response.url}). "
                "Is 2FA enabled on the service user?"
            )

        return session

    def fetch_survey_csv(self, survey_id: str) -> tuple[list[str], list[dict]]:
        """Fetch CSV with survey responses from the survey application.

        Args:
          survey_id: ID of survey for which to fetch results

        Returns:
          A tuple of (column names, rows), where each row is a dict mapping column
          name to value.
        """
        session = self._login()
        response = session.get(
            f"{self.base_url}/surveys/{survey_id}.csv",
            params={"include_test": "false", "include_incomplete": "false"},
            timeout=(10, 600),
        )
        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "")
        if "text/csv" not in content_type:
            raise dg.Failure(
                f"Expected text/csv, but got {content_type!r} - session not authenticated?"
            )
        reader = csv.DictReader(io.StringIO(response.text))

        return reader.fieldnames or [], list(reader)
