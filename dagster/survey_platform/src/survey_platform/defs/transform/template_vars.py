import dagster as dg

from survey_platform.schedules import SURVEY_PLATFORM_DAILY_CRON


@dg.template_var
def daily_cron() -> str:
    return SURVEY_PLATFORM_DAILY_CRON
