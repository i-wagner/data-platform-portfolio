from unittest.mock import Mock, patch

import dagster as dg
import pytest

from survey_platform.defs.resources.s3_export_resource import S3ExportResource


class TestS3Resource:
    def test_put_csv_uploads_and_returns_url(self):
        s3 = S3ExportResource(bucket="b", prefix="exports/slug", region="eu-west-2")

        s3_mock = Mock()
        s3_mock.generate_presigned_url.return_value = "https://example.test/signed"
        with patch("boto3.client", return_value=s3_mock) as mk:
            url = s3.put_csv("exports/slug/x.csv", [["a", "b"], ["1", "2"]])

        mk.assert_called_once_with("s3", region_name="eu-west-2")
        kw = s3_mock.put_object.call_args.kwargs

        assert kw["Bucket"] == "b"
        assert kw["Key"] == "exports/slug/x.csv"
        assert kw["Body"] == b"a,b\n1,2\n"
        assert kw["ContentType"] == "text/csv"
        assert kw["CacheControl"] == "no-cache"
        assert url == "https://example.test/signed"
        s3_mock.generate_presigned_url.assert_called_once_with(
            "get_object",
            Params={"Bucket": "b", "Key": "exports/slug/x.csv"},
            ExpiresIn=3600,
        )

    def test_put_csv_rejects_bad_prefix(self):
        s3 = S3ExportResource(bucket="b", prefix="null", region="eu-west-2")
        with pytest.raises(dg.Failure):
            s3.put_csv("null/digital-skills/latest.csv", [["a"], ["1"]])
