from pathlib import Path

import dagster as dg

import survey_platform
from survey_platform.defs.resources.alerts import CLIENT_TAG


class TestAlertRouting:
    def test_every_client_tag_has_a_webhook(self):
        defs = dg.load_from_defs_folder(
            path_within_project=Path(survey_platform.__file__).parent
        )
        graph = defs.resolve_asset_graph()
        configured = set(defs.resources["slack_alert"].webhooks)

        tagged = {
            tag
            for key in graph.get_all_asset_keys()
            if (tag := graph.get(key).tags.get(CLIENT_TAG))
        }

        assert tagged <= configured, (
            f"No Slack webhook for: {sorted(tagged - configured)}"
        )
