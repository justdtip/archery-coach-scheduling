"""Notification helper module.

This defines a thin abstraction around outbound notifications so we can
plug in a real email provider later. For now it just logs the messages
to stdout, but it exposes an interface that the rest of the application
can depend on.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence
import logging
import os

import boto3
from botocore.exceptions import BotoCoreError, ClientError


logger = logging.getLogger(__name__)


@dataclass
class NotificationMessage:
    """Structured notification payload."""

    recipient: str
    subject: str
    body_text: str
    body_html: Optional[str] = None
    cc: Optional[Sequence[str]] = None
    bcc: Optional[Sequence[str]] = None


class NotificationService:
    """Notification service with pluggable providers."""

    def __init__(self) -> None:
        self.provider = (os.getenv('EMAIL_PROVIDER') or 'log').lower()
        self.region = os.getenv('SES_REGION') or 'ap-southeast-2'
        self.from_address = os.getenv('SES_FROM_EMAIL')

        if self.provider == 'ses':
            if not self.from_address:
                logger.warning('SES_FROM_EMAIL not set; falling back to logging notifications.')
                self.provider = 'log'
                self._ses_client = None
            else:
                self._ses_client = boto3.client('sesv2', region_name=self.region)
        else:
            self._ses_client = None

    def send(self, messages: Sequence[NotificationMessage]) -> None:
        if not messages:
            return

        if self.provider == 'ses' and self._ses_client:
            for msg in messages:
                try:
                    destination = {'ToAddresses': [msg.recipient]}
                    if msg.cc:
                        destination['CcAddresses'] = list(msg.cc)
                    if msg.bcc:
                        destination['BccAddresses'] = list(msg.bcc)

                    body = {
                        'Body': {
                            'Text': {
                                'Data': msg.body_text,
                                'Charset': 'UTF-8'
                            }
                        },
                        'Subject': {
                            'Data': msg.subject,
                            'Charset': 'UTF-8'
                        }
                    }

                    if msg.body_html:
                        body['Body']['Html'] = {
                            'Data': msg.body_html,
                            'Charset': 'UTF-8'
                        }

                    self._ses_client.send_email(
                        FromEmailAddress=self.from_address,
                        Destination=destination,
                        Content={'Simple': body}
                    )
                except (BotoCoreError, ClientError) as exc:
                    logger.exception("Failed to send notification via SES: %s", exc)
        else:
            for msg in messages:
                logger.info(
                    "[Notification] To: %s | Subject: %s | Body: %s",
                    msg.recipient,
                    msg.subject,
                    msg.body_text,
                )


# Singleton-style helper so the rest of the app can import `notification_service`.
notification_service = NotificationService()
