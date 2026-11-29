import secrets

from procrastinate import BaseRetryStrategy, RetryDecision
from procrastinate.contrib.django import app


class DeliveryRetry(BaseRetryStrategy):
    def get_retry_decision(self, *, exception, job):
        if job.attempts >= 3:
            return None
        delay = (60, 300, 900)[job.attempts] + secrets.randbelow(21)
        return RetryDecision(retry_in={"seconds": delay})


@app.task(retry=DeliveryRetry())
def deliver(delivery_id):
    from .services import deliver_intent

    deliver_intent(delivery_id)
