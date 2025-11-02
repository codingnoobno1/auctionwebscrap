import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from typing import Iterable, Optional

from config import SMTP

logger = logging.getLogger(__name__)

def send_email_alert(subject: str, body: str, attachments: Optional[Iterable[str]] = None) -> None:
    """
    Sends an email alert using the SMTP settings defined in config.py.

    Args:
        subject: The subject line of the email.
        body: The plain text body of the email.
        attachments: A list of file paths to attach to the email.
    """
    # Check if the password is still a placeholder. If so, log a warning and do not send.
    if not SMTP.get("password") or SMTP["password"] == "YOUR_SMTP_APP_PASSWORD":
        logger.warning("SMTP password is a placeholder. Email notifications are disabled.")
        logger.warning("To enable emails, set the MSTC_SMTP_PASS environment variable or update config.py.")
        # Log the email content for debugging purposes instead of sending
        logger.info("--- Email Alert (Not Sent) ---")
        logger.info("Subject: %s", subject)
        logger.info("Body: %s", body)
        logger.info("Attachments: %s", attachments)
        logger.info("-----------------------------")
        return

    msg = MIMEMultipart()
    msg["From"] = SMTP["from_addr"]
    msg["To"] = ", ".join(SMTP["to_addrs"])
    msg["Subject"] = subject

    msg.attach(MIMEText(body, "plain"))

    if attachments:
        for path in attachments:
            try:
                with open(path, "rb") as attachment:
                    part = MIMEBase("application", "octet-stream")
                    part.set_payload(attachment.read())
                encoders.encode_base64(part)
                part.add_header(
                    "Content-Disposition",
                    f"attachment; filename= {path.split('/')[-1]}",
                )
                msg.attach(part)
            except Exception as e:
                logger.error("Failed to attach file %s: %s", path, e)

    try:
        server_class = smtplib.SMTP_SSL if SMTP.get("use_ssl") else smtplib.SMTP
        with server_class(SMTP["host"], SMTP["port"]) as server:
            if SMTP.get("username") and SMTP.get("password"):
                server.login(SMTP["username"], SMTP["password"])
            server.send_message(msg)
            logger.info("Successfully sent email alert to %s", msg["To"])
    except Exception as e:
        logger.exception("Failed to send email: %s", e)