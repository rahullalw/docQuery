from app.core.config import get_settings
from app.providers.console import ConsoleWhatsAppProvider
from app.providers.twilio import TwilioWhatsAppProvider
from app.providers.whatsapp_base import WhatsAppProvider


def get_whatsapp_provider() -> WhatsAppProvider:
    name = get_settings().whatsapp_provider.lower()
    if name == "twilio":
        return TwilioWhatsAppProvider()
    if name == "console":
        return ConsoleWhatsAppProvider()
    # Future: elif name == "meta": return MetaCloudWhatsAppProvider()
    raise ValueError(f"Unsupported WHATSAPP_PROVIDER: {name}")

