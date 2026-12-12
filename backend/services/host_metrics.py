import logging
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic, time

import psutil

from backend.core.responses import ok
from backend.core.security import role


_lock = Lock()
_previous = None
_history = deque(maxlen=61)
_logger = logging.getLogger(__name__)


def _system_network():
    interfaces = psutil.net_io_counters(pernic=True, nowrap=False)
    if not interfaces:
        return None
    loopback = {"127.0.0.1", "::1"}
    addresses = psutil.net_if_addrs()
    counters = [value for name, value in interfaces.items()
                if name != "lo" and not any(address.address in loopback for address in addresses.get(name, ()))]
    return sum(value.bytes_recv for value in counters), sum(value.bytes_sent for value in counters)


def _read_counters():
    ticks = psutil.cpu_times()._asdict()
    total = sum(value for name, value in ticks.items() if name not in {"guest", "guest_nice"})
    idle = ticks.get("idle", 0) + ticks.get("iowait", 0)
    disk = psutil.disk_io_counters(nowrap=False)
    return total, idle, (disk.read_bytes, disk.write_bytes) if disk else None, _system_network()


def _rates(current, previous, elapsed):
    if current is None or previous is None:
        return None, None
    return tuple(round((value - old) / elapsed) if value >= old else None for value, old in zip(current, previous))


def _sample():
    global _previous
    with _lock:
        now = monotonic()
        total, idle, disk, network = _read_counters()
        cpu = read = write = received = sent = None
        if _previous and now - _previous[0] <= 3:
            then, last_total, last_idle, last_disk, last_network = _previous
            ticks = total - last_total
            if ticks > 0 and 0 <= idle - last_idle <= ticks:
                cpu = round(100 * (1 - (idle - last_idle) / ticks), 1)
            read, write = _rates(disk, last_disk, now - then)
            received, sent = _rates(network, last_network, now - then)
        memory = psutil.virtual_memory()
        space = psutil.disk_usage(Path.cwd().anchor)
        _history.append((now, {"sampled_at": int(time() * 1000), "cpu_percent": cpu,
                               "memory_percent": memory.percent, "disk_percent": space.percent,
                               "disk_read_bps": read, "disk_write_bps": write,
                               "network_receive_bps": received, "network_send_bps": sent}))
        _previous = now, total, idle, disk, network


def _collect(stop):
    while not stop.is_set():
        deadline = monotonic() + 1
        try:
            _sample()
        except Exception:
            _logger.exception("Host metrics sampling failed")
        stop.wait(max(0, deadline - monotonic()))


@asynccontextmanager
async def lifespan(app):
    stop = Event()
    thread = Thread(target=_collect, args=(stop,), name="host-metrics", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=1)


def host_metrics(user):
    role(user, "admin")
    with _lock:
        now = monotonic()
        samples = [sample for taken_at, sample in _history if now - taken_at <= 60]
        stale = not _history or now - _history[-1][0] > 3
    return ok({**(samples[-1] if samples else {}), "samples": samples, "stale": stale})
