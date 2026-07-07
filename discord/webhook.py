"""Discord webhook sender."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from discord_webhook import DiscordWebhook, DiscordEmbed


class DiscordSender:
    """Simple Discord webhook sender."""

    def __init__(self, webhook_url: str) -> None:
        self.webhook_url = webhook_url

    def send_image(self, keyword: str, computer: str, image_path: str) -> bool:
        """Send an image file with embed data. Returns True on success."""
        try:
            webhook = DiscordWebhook(url=self.webhook_url)
            embed = DiscordEmbed(title="Keyword Found", description=f"Keyword: {keyword}", color=242424)
            embed.add_embed_field(name="Time", value=datetime.now().isoformat(timespec="seconds"))
            embed.add_embed_field(name="Computer", value=computer)
            webhook.add_embed(embed)
            with open(image_path, "rb") as f:
                webhook.add_file(file=f.read(), filename="screenshot.png")
            response = webhook.execute()
            return response.status_code in (200, 204)
        except FileNotFoundError as e:
            import logging
            logging.getLogger(__name__).error("Screenshot file not found: %s", image_path)
            return False
        except Exception as e:
            import logging
            logging.getLogger(__name__).exception("Discord send error: %s", e)
            return False

    def test_webhook(self) -> bool:
        """Send a lightweight test message."""
        try:
            webhook = DiscordWebhook(url=self.webhook_url, content="[Scanner] Test message")
            response = webhook.execute()
            return response.status_code in (200, 204)
        except Exception as e:
            import logging
            logging.getLogger(__name__).exception("Webhook test error: %s", e)
            return False
