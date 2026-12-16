"""A console that answers from a table instead of over USB."""
import shlex

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


class FakeAdb:
    """Replies are matched by the longest key that starts the command.

    A list of replies is used one at a time; its last item repeats.
    """

    def __init__(self, replies=None):
        self.replies = dict(replies or {})
        self.calls = []

    def _answer(self, args, default):
        command = shlex.join(args)
        self.calls.append(command)
        keys = [k for k in self.replies if command.startswith(k)]
        if not keys:
            return default
        reply = self.replies[max(keys, key=len)]
        if isinstance(reply, list):
            reply = reply.pop(0) if len(reply) > 1 else reply[0]
        if isinstance(reply, Exception):
            raise reply
        return reply

    def shell(self, *args, timeout=30):
        return self._answer(args, "")

    def exec_out(self, *args, timeout=30):
        return self._answer(args, b"")
