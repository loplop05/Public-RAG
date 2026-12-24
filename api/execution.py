"""Bounded operation slots retain ownership after a response deadline expires."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from threading import BoundedSemaphore
from contextvars import copy_context
from api.errors import APIError


class Operations:
    def __init__(self, concurrency, timeout):
        self.executor = ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="rag-operation")
        self.slots, self.timeout = BoundedSemaphore(concurrency), timeout

    def run(self, function, *args, **kwargs):
        if not self.slots.acquire(blocking=False):
            raise APIError(503, "capacity_exceeded", "Service is busy; retry a safe operation later")
        try:
            context = copy_context()
            future = self.executor.submit(context.run, function, *args, **kwargs)
        except BaseException:
            self.slots.release()
            raise
        future.add_done_callback(lambda _: self.slots.release())
        try:
            return future.result(timeout=self.timeout)
        except FutureTimeout:
            # Do not free the slot or close resources while work is still running.
            raise APIError(504, "request_timeout", "Operation exceeded its response deadline") from None

    def close(self):
        self.executor.shutdown(wait=True)
