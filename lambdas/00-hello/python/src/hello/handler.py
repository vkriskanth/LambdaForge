"""Step 0: hello function. The contract is in lambdas/00-hello/README.md."""

import logging
from typing import Any

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def handler(event: dict[str, Any], context: Any) -> dict[str, str]:
    raise NotImplementedError("Step 0: write this handler")
