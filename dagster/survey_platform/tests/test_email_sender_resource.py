from email import message_from_bytes, policy
from unittest.mock import Mock, patch

from survey_platform.defs.resources.email_sender_resource import EmailSenderResource


class TestEmailSenderResource:
    def test_sends_raw_content_with_attachement(self):
        client = Mock()
        client.send_email.return_value = {"MessageId": "abc"}

        with patch("boto3.client", return_value=client):
            EmailSenderResource(
                region="eu-west-2", sender="a@b.c", recipients="d@e.f"
            ).send(
                subject="S",
                body="B",
                attachments={"rows.csv": b"teacher_id\nT1\n"},
            )

        kwargs = client.send_email.call_args.kwargs
        message = message_from_bytes(
            kwargs["Content"]["Raw"]["Data"], policy=policy.default
        )
        attachments = list(message.iter_attachments())
        body = message.get_body(preferencelist=("plain",))

        assert kwargs["FromEmailAddress"] == "a@b.c"
        assert kwargs["Destination"] == {"ToAddresses": ["d@e.f"]}
        assert "Raw" in kwargs["Content"]
        assert [a.get_filename() for a in attachments] == ["rows.csv"]
        assert attachments[0].get_payload(decode=True) == b"teacher_id\nT1\n"
        assert body is not None
        assert body.get_content() == "B\n"

    def test_multiple_attachements_all_present(self):
        client = Mock()
        client.send_email.return_value = {"MessageId": "abc"}

        with patch("boto3.client", return_value=client):
            EmailSenderResource(
                region="eu-west-2", sender="a@b.c", recipients="d@e.f"
            ).send(
                subject="S",
                body="B",
                attachments={"one.csv": b"1", "two.csv": b"2"},
            )

        raw = client.send_email.call_args.kwargs["Content"]["Raw"]["Data"]
        assert b"one.csv" in raw and b"two.csv" in raw
