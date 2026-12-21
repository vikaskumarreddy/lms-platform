import logging
import sys

from rq import Worker

from app.core.logging import configure_logging
from app.core.redis_client import get_redis

logger = logging.getLogger(__name__)


def main() -> None:
    configure_logging()
    queues = sys.argv[1:] or ["default"]
    logger.info("Starting Axisora RQ worker on queues: %s", queues)
    conn = get_redis()
    worker = Worker(queues, connection=conn)
    worker.work(with_scheduler=False)


if __name__ == "__main__":
    main()
