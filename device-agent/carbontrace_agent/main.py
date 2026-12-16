"""Agent entry point for enrollment and telemetry reporting."""

import logging
import sys
import time

from dotenv import load_dotenv

from .api_client import AgentApiClient
from .collector import TelemetryCollectionError, TelemetryCollector
from .config import AgentConfig
from .identity import new_device_id, registration_payload
from .logging_config import configure_logging
from .queue import TelemetryQueue
from .retry import with_retries


def run(config: AgentConfig) -> int:
    logger = logging.getLogger("carbontrace_agent")
    client = AgentApiClient(config.api_base_url, config.request_timeout_seconds)

    if config.enrollment_jwt:
        device_id = config.device_id or new_device_id()
        result = with_retries(
            lambda: client.register(
                registration_payload(device_id, config.agent_version),
                config.enrollment_jwt or "",
            ),
            config.max_retries,
            config.retry_base_seconds,
            config.retry_max_seconds,
        )
        print("Enrollment complete. Configure these values securely:")
        print(f"DEVICE_ID={result['device_id']}")
        print(f"AGENT_TOKEN={result['agent_token']}")
        return 0

    if not config.device_id or not config.agent_token:
        logger.error("Set DEVICE_ID and AGENT_TOKEN, or provide ENROLLMENT_JWT to enroll.")
        return 2

    collector = TelemetryCollector(max_processes=config.max_processes)
    queue = TelemetryQueue(config.queue_path, config.queue_max_records)
    logger.info("Telemetry agent started; interval=%s seconds", config.interval_seconds)
    try:
        while True:
            try:
                payload = collector.collect(config.device_id)
            except TelemetryCollectionError as error:
                logger.warning(
                    "Telemetry collection failed (%s)",
                    type(error).__name__,
                )
            else:
                queue.enqueue(payload)

            for queued in queue.pending(limit=100):
                try:
                    with_retries(
                        lambda payload=queued["payload"]: client.send_telemetry(
                            payload, config.agent_token or ""
                        ),
                        config.max_retries,
                        config.retry_base_seconds,
                        config.retry_max_seconds,
                    )
                    queue.acknowledge(queued["record_id"])
                    logger.info("Telemetry submitted and acknowledged")
                except Exception as error:
                    queue.mark_attempt(queued["record_id"])
                    logger.warning("Telemetry submission failed after retries (%s)", type(error).__name__)
            time.sleep(config.interval_seconds)
    except KeyboardInterrupt:
        logger.info("Telemetry agent stopped")
        return 0


def main() -> int:
    configure_logging()
    load_dotenv()
    try:
        config = AgentConfig.from_env()
    except (ValueError, OSError) as error:
        logging.getLogger("carbontrace_agent").error("%s", error)
        return 2
    return run(config)


if __name__ == "__main__":
    sys.exit(main())
