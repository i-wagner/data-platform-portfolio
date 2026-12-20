import dagster as dg
from dagster_dbt import DbtCliResource

from .alerts import SlackAlertResource
from .dbt_resource import DBT_PROJECT
from .email_sender_resource import EmailSenderResource
from .postgres_resource import PostgresResource
from .survey_platform_resource import SurveyPlatformResource
from .s3_export_resource import S3ExportResource


@dg.definitions
def survey_platform_resources() -> dg.Definitions:
    return dg.Definitions(
        resources={
            "survey_platform_app": SurveyPlatformResource(
                base_url=dg.EnvVar("SURVEY_PLATFORM_BASE_URL"),
                email=dg.EnvVar("SURVEY_PLATFORM_EMAIL"),
                password=dg.EnvVar("SURVEY_PLATFORM_PASSWORD"),
            ),
            "s3_export": S3ExportResource(
                bucket=dg.EnvVar("DATA_EXPORT_BUCKET"),
                prefix=dg.EnvVar("DATA_EXPORT_PREFIX"),
                region=dg.EnvVar("AWS_REGION"),
            ),
            "slack_alert": SlackAlertResource(
                webhooks={
                    "organization_a": dg.EnvVar("ALERT_SLACK_WEBHOOK_ORG_A"),
                    "organization_b": dg.EnvVar("ALERT_SLACK_WEBHOOK_ORG_B"),
                },
                ui_base_url=dg.EnvVar("DAGSTER_UI_BASE_URL"),
            ),
            "survey_platform_postgres": PostgresResource(
                host=dg.EnvVar("SOURCES__LOADS__CREDENTIALS__HOST"),
                port=dg.EnvVar.int("SOURCES__LOADS__CREDENTIALS__PORT"),
                user=dg.EnvVar("SOURCES__LOADS__CREDENTIALS__USERNAME"),
                password=dg.EnvVar("SOURCES__LOADS__CREDENTIALS__PASSWORD"),
                database=dg.EnvVar("SOURCES__LOADS__CREDENTIALS__DATABASE"),
            ),
            "email_sender": EmailSenderResource(
                region=dg.EnvVar("AWS_REGION"),
                sender=dg.EnvVar("ORG_A_REPORT_EMAIL_SENDER"),
                recipients=dg.EnvVar("ORG_B_EMAIL_RECIPIENTS"),
            ),
            "dbt": DbtCliResource(project_dir=DBT_PROJECT),
        },
    )
