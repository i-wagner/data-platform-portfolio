import csv
import io

import boto3
import dagster as dg


class S3ExportResource(dg.ConfigurableResource):
    """Upload private exports and return short-lived, presigned download URLs."""

    bucket: str
    prefix: str
    region: str
    presigned_url_expiration_seconds: int = 3600

    def put_csv(self, key: str, table: list[list[str]]) -> str:
        if not key.startswith("exports/") or "null/" in key:
            raise dg.Failure(
                f"Refusing to write outside the exports/ prefix: {key!r}"
            )

        buffer = io.StringIO()
        csv.writer(buffer, lineterminator="\n").writerows(table)
        client = boto3.client("s3", region_name=self.region)
        client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=buffer.getvalue().encode("utf-8"),
            ContentType="text/csv",
            CacheControl="no-cache",
        )
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=self.presigned_url_expiration_seconds,
        )
