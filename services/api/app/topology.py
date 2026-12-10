"""One-shot broker initialization. No worker, report producer or analytics logic."""
import asyncio
from .config import ConfigurationError, load_settings
from .messaging import declare_topology

async def main():
    settings = load_settings()
    if settings.rabbitmq_url is None:
        raise ConfigurationError("Invalid application configuration: rabbitmq_url")
    await declare_topology(settings.rabbitmq_url.get_secret_value(), timeout=10)

if __name__ == "__main__":
    import json, logging.config
    from pathlib import Path
    logging.config.dictConfig(json.loads((Path(__file__).resolve().parents[1]/"logging.json").read_text()))
    try:
        asyncio.run(main())
    except Exception:
        raise SystemExit("Broker topology initialization failed; check dependency availability.") from None
