import dagster as dg
import requests

CLIENT_TAG = "client"


class AlertRoutingError(Exception):
    """No Slack channel could be resolved for an alert."""


class SlackAlertResource(dg.ConfigurableResource):
    """Posts alerts to a client's dedicated Slack channel via an incoming webhook."""

    webhooks: dict[str, str]
    ui_base_url: str = ""

    def post(self, text: str, client: str | None) -> None:
        """Post to a client's Slack channel."""
        url = self.webhooks.get(client) if client else None
        if not url:
            raise AlertRoutingError(
                f"No Slack webhook configured for client {client!r}"
            )

        requests.post(url, json={"text": text}, timeout=10).raise_for_status()

    def run_link(self, run_id: str) -> str:
        """Fetches link to the failed run."""
        if not self.ui_base_url:
            return f"`{run_id}`"

        return f"<{self.ui_base_url.rstrip('/')}/runs/{run_id}|{run_id[:8]}>"


def _step_error(event: dg.DagsterEvent) -> str:
    """Human-readable cause of a step failure."""
    data = event.step_failure_data
    if data is None:
        return event.message or "(no message)"

    if data.user_failure_data and data.user_failure_data.description:
        return data.user_failure_data.description

    error = data.error
    if error is None:
        return event.message or "(no message)"

    while error.cause is not None:
        error = error.cause

    return error.message.strip()


def _client_from_asset(context, asset_key: dg.AssetKey) -> str | None:
    """Fetch which client owns an asset from the asset's definitions tags."""
    repo = context.repository_def
    if repo is None or not repo.asset_graph.has(asset_key):
        return None

    return repo.asset_graph.get(asset_key).tags.get(CLIENT_TAG)


@dg.run_failure_sensor(
    monitor_all_code_locations=True,
    default_status=dg.DefaultSensorStatus.RUNNING,
    description="Posts a Slack alert whenever any run in this deployment fails.",
)
def alert_on_run_failure(
    context: dg.RunFailureSensorContext,
    slack_alert: SlackAlertResource,
) -> None:
    """Post a message to Slack whenever a job run failed for whatever reason."""
    run = context.dagster_run
    client = run.tags.get(CLIENT_TAG)
    if not client:
        context.log.info("Run %s has no client tag; no Slack destination.", run.run_id)
        return

    failures = [
        f"* `{event.step_key}`*\n```{_step_error(event)}```"
        for event in context.get_step_failure_events()
    ]

    slack_alert.post(
        "\n".join(
            [
                ":rotating_light: *Dagster run failed*",
                f"Job: `{run.job_name}` · Run: {slack_alert.run_link(run.run_id)}",
                "",
                *(failures or [f"```{(context.failure_event.message or '')}```"]),
            ]
        ),
        client=client,
    )


@dg.sensor(
    minimum_interval_seconds=60,
    default_status=dg.DefaultSensorStatus.RUNNING,
    description="Posts a Slack alert whenever any asset check fails.",
)
def alert_on_check_failure(
    context: dg.SensorEvaluationContext, slack_alert: SlackAlertResource
) -> dg.SkipReason:
    """Post a message to Slack whenever an asset check failed."""
    if context.cursor is None:
        latest = context.instance.get_event_records(
            dg.EventRecordsFilter(dg.DagsterEventType.ASSET_CHECK_EVALUATION),
            limit=1,
        )
        context.update_cursor(str(latest[0].storage_id) if latest else "0")
        return dg.SkipReason("Cursor initialised; ignoring pre-existing evaluations.")

    records = context.instance.get_event_records(
        dg.EventRecordsFilter(
            event_type=dg.DagsterEventType.ASSET_CHECK_EVALUATION,
            after_cursor=int(context.cursor),
        ),
        limit=200,
        ascending=True,
    )
    if not records:
        return dg.SkipReason("No new asset check evaluations.")

    posted = 0
    for record in records:
        entry = record.event_log_entry
        if not entry.is_dagster_event:
            continue

        evaluation = entry.get_dagster_event().asset_check_evaluation_data
        if evaluation.passed or evaluation.blocking:
            continue  # Failures are handled by the `alert_on_run_failure` sensor

        run = context.instance.get_run_by_id(record.run_id)
        client = run.tags.get(CLIENT_TAG) if run else None
        if not client:
            client = _client_from_asset(context, evaluation.asset_key)

        slack_alert.post(
            "\n".join(
                [
                    f"{':rotating_light:' if evaluation.severity == dg.AssetCheckSeverity.ERROR else ':warning:'}"
                    f" *Asset check failed* ({evaluation.severity.value})",
                    f"Check: `{evaluation.check_name}` on `{evaluation.asset_key.to_user_string()}`",
                    f"Run: {slack_alert.run_link(record.run_id)}",
                    "",
                    f"```{evaluation.description or '(no description)'}```",
                ]
            ),
            client=client,
        )
        posted += 1

    context.update_cursor(str(records[-1].storage_id))

    return dg.SkipReason(f"Posted {posted} alert(s) from {len(records)} evaluation(s).")
