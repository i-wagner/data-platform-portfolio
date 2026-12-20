from unittest.mock import Mock, patch

import dagster as dg
import pytest

from survey_platform.defs.resources.survey_platform_resource import (
    SurveyPlatformResource,
)


class TestSurveyPlatformResource:
    def test_fetch_survey_csv_parses_rows(self):
        survey_platform = SurveyPlatformResource(
            base_url="https://x", email="a", password="b"
        )

        response = Mock()
        response.headers = {"Content-Type": "text/csv"}
        response.text = "status,persona\ncompleted,A\n"
        response.raise_for_status.return_value = None

        session = Mock()
        session.get.return_value = response

        with patch.object(SurveyPlatformResource, "_login", return_value=session):
            header, rows = survey_platform.fetch_survey_csv("some-id")

        assert header == ["status", "persona"]
        assert rows == [{"status": "completed", "persona": "A"}]

    def test_non_csv_is_rejected(self):
        survey_platform = SurveyPlatformResource(
            base_url="https://x", email="a", password="b"
        )

        response = Mock()
        response.headers = {"Content-Type": "text/html; charset=utf-8"}
        response.raise_for_status.return_value = None

        session = Mock()
        session.get.return_value = response

        with patch.object(SurveyPlatformResource, "_login", return_value=session):
            with pytest.raises(dg.Failure):
                survey_platform.fetch_survey_csv("some-id")

    def test_login_detects_auth_redirect(self):
        survey_platform = SurveyPlatformResource(
            base_url="https://x", email="a", password="b"
        )

        login_page = Mock(text='<meta name="csrf-token" content="tok">')
        login_page.raise_for_status.return_value = None

        post_response = Mock(url="https://x/auth/2fa")
        post_response.raise_for_status.return_value = None

        session = Mock()
        session.get.return_value = login_page
        session.post.return_value = post_response

        with patch("requests.Session", return_value=session):
            with pytest.raises(dg.Failure):
                survey_platform._login()

    def test_missing_csrf_token_raises(self):
        survey_platform = SurveyPlatformResource(
            base_url="https://x", email="a", password="b"
        )

        with pytest.raises(RuntimeError):
            survey_platform._get_csrf_token("<html>no meta tag</html>")

    def test_csrf_token_without_content_attr_raises(self):
        survey_platform = SurveyPlatformResource(
            base_url="https://x", email="a", password="b"
        )

        with pytest.raises(RuntimeError):
            survey_platform._get_csrf_token('<meta name="csrf-token">')
