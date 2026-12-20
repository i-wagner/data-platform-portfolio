import dagster as dg

from survey_platform.schedules import SURVEY_PLATFORM_DAILY_CRON

survey_platform_ingest_job = dg.define_asset_job(
    name="survey_platform_ingest",
    selection=dg.AssetSelection.groups("ingestion"),
)


@dg.schedule(
    target=survey_platform_ingest_job,
    cron_schedule=SURVEY_PLATFORM_DAILY_CRON,
)
def survey_platform_ingest_schedule(
    context: dg.ScheduleEvaluationContext,
) -> dg.RunRequest:
    return dg.RunRequest(
        tags={"date": context.scheduled_execution_time.strftime("%Y-%m-%d")}
    )


@dg.definitions
def transformation_automation() -> dg.Definitions:
    return dg.Definitions(
        jobs=[survey_platform_ingest_job],
        schedules=[survey_platform_ingest_schedule],
        sensors=[
            dg.AutomationConditionSensorDefinition(
                name="transformation_automation_sensor",
                target=dg.AssetSelection.kind("dbt"),
                default_status=dg.DefaultSensorStatus.RUNNING,
            )
        ],
    )
