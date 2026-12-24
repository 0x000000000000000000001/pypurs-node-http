# pypurs: raw
import asyncio
import sys


class _StdoutStream:
    def emit(self, *_args):
        return False

    def write(self, data, _enc=None, cb=None):
        if isinstance(data, str):
            sys.stdout.write(data)
        else:
            sys.stdout.buffer.write(bytes(data))
        sys.stdout.flush()
        if cb is not None:
            cb(None)
        return True

    def end(self, cb=None):
        if cb is not None:
            cb(None)
        return self


stdout = _StdoutStream()


def setTimeoutImpl(ms, cb):
    loop = asyncio.get_running_loop()
    pending = sys.modules.setdefault("_pypurs_pending_tasks", set())

    async def _run():
        await asyncio.sleep(max(0, ms) / 1000.0)
        cb()

    t = loop.create_task(_run())
    pending.add(t)
    t.add_done_callback(pending.discard)
