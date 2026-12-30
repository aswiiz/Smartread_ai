"""Thread-safe delivery of events from worker threads to WebSockets (single process)."""
import threading

_subs = {}  # user_id -> {(loop, queue)}
_lock = threading.Lock()


def subscribe(user_id, loop, queue):
    with _lock:
        _subs.setdefault(user_id, set()).add((loop, queue))


def unsubscribe(user_id, loop, queue):
    with _lock:
        _subs.get(user_id, set()).discard((loop, queue))


def publish(user_id, event, session_id, data):
    message = {"event": event, "session_id": session_id, "data": data}
    with _lock:
        targets = list(_subs.get(user_id, ()))
    for loop, queue in targets:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, message)
        except RuntimeError:  # loop already closed
            unsubscribe(user_id, loop, queue)
