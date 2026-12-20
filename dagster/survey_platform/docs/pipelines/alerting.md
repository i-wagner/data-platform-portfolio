# Alerting

Every pipeline in this deployment gets failure alerting automatically. Alerts are
routed to a per-client Slack channel; there is no catch-all channel.

## How it works

Two sensors in `src/survey_platform/defs/resources/alerts.py` watch the whole deployment,
both `DefaultSensorStatus.RUNNING`:

| Sensor | Fires on |
|---|---|
| `alert_on_run_failure` | Any run that fails, in any code location (`monitor_all_code_locations=True`) |
| `alert_on_check_failure` | Any **non-blocking** asset check that fails (polls every 60s) |

`alert_on_run_failure` unwinds each step failure to its root cause
(`_step_error` walks `error.cause` to the bottom) and posts one code block per
failed step, falling back to the raw failure event message when there are no step
failures. `alert_on_check_failure` posts the check name, asset key, severity and
the check's `description`, with 🚨 for `ERROR` and ⚠️ for `WARN`.

Because both sensors are global, **a new pipeline needs no alerting code**. It
only needs to declare which client it belongs to.

## Routing

Alerts route on the `client` tag (`CLIENT_TAG` in `alerts.py`). The tag value must
match a key in `SlackAlertResource.webhooks` in `defs/resources/resources.py`:

```python
"slack_alert": SlackAlertResource(
    webhooks={
        "organization_a": dg.EnvVar("ALERT_SLACK_WEBHOOK_ORG_A"),
        "organization_b": dg.EnvVar("ALERT_SLACK_WEBHOOK_ORG_B"),
    },
    ui_base_url=dg.EnvVar("DAGSTER_UI_BASE_URL"),
),
```

The client is resolved in two steps:

1. **The run's tags.** Job tags land on every run the job launches. Dagster merges
them as `{**job.run_tags, **schedule_tags}`, so a job tag survives alongside
anything the schedule adds (both schedules here add only a `date` tag).
2. **The asset's definition tags**, as a fallback, when the run carries no tag.
Asset tags never reach the run, so the check sensor looks them up through
`context.repository_def.asset_graph` (`_client_from_asset`).

This is why the client is declared in several places: on the job, on the assets,
*and* on the freshness sensor. They are read by different code paths and none can
substitute for the others.

### When routing fails

`SlackAlertResource.post` raises `AlertRoutingError` when the client is `None` or
has no `webhooks` entry. Nothing catches it, so the **sensor tick fails** and the
error surfaces in the tick log.

## Adding a client

1. Create the Slack channel and an incoming webhook for it.
2. Add `ALERT_SLACK_WEBHOOK_<CLIENT>` to `.env`, `.env.template`, and the AWS
secret named by `APP_SECRET_NAME`. `entrypoint.sh` exports every key in that secret.
3. Add the `"<client>": dg.EnvVar("ALERT_SLACK_WEBHOOK_<CLIENT>")` entry to `webhooks`.
4. Tag the client's job, assets, and freshness sensor with `{CLIENT_TAG: "<client>"}`.
5. **Deploy**.

## Known gaps

- **UI "Materialize" on an asset** runs under `__ASSET_JOB`, which has no tags.
Covered by the asset-tag fallback, but only for check failures. If such a run
fails outright, `alert_on_run_failure` has nothing to route on and logs at info
level instead of posting. Re-run the **job** rather than the asset to avoid this.
- **The alerting path itself is unwatched.** If a sensor errors, the daemon stops,
or Slack is down, nothing tells you. Closing that needs a heartbeat outside
Dagster, since anything inside shares the failure mode.
