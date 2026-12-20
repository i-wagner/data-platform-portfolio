from email.message import EmailMessage

import boto3
import dagster as dg


class EmailSenderResource(dg.ConfigurableResource):
    """Sends an email with an optional attachement over AWS SES."""

    region: str
    sender: str
    recipients: str  # comma-separated

    def send(
        self,
        subject: str,
        body: str,
        attachments: dict[str, bytes] | None = None,
    ) -> str:
        """Send an email with an (optional) attachement."""
        recipients = [r.strip() for r in self.recipients.split(",") if r.strip()]

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self.sender
        message["To"] = recipients
        message.set_content(body)
        for filename, content in (attachments or {}).items():
            message.add_attachment(
                content,
                maintype="application",
                subtype="octet-stream",
                filename=filename,
            )

        response = boto3.client("sesv2", region_name=self.region).send_email(
            FromEmailAddress=self.sender,
            Destination={"ToAddresses": recipients},
            Content={"Raw": {"Data": message.as_bytes()}},
        )

        return response["MessageId"]
