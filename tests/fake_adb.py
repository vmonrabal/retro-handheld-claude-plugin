"""A console that answers from a table instead of over USB.

It goes through the real Adb class, so quoting, exit codes and stderr behave
as they do with a console.
"""
import subprocess

import support  # noqa: F401
from handheld_lib.adb import Adb

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def failure(stderr="", code=1, stdout=""):
    return subprocess.CompletedProcess([], code, stdout.encode(), stderr.encode())


class FakeAdb(Adb):
    """Replies are matched by the longest key that starts the command.

    A reply is text, bytes, failure(...) or an exception. A list of replies is
    used one at a time; its last item repeats.
    """

    def __init__(self, replies=None):
        super().__init__("adb", run=self._answer)
        self.replies = dict(replies or {})
        self.calls = []

    def _answer(self, command, **_):
        text = command[-1]
        self.calls.append(text)
        keys = [k for k in self.replies if text.startswith(k)]
        reply = self.replies[max(keys, key=len)] if keys else b""
        if isinstance(reply, list):
            reply = reply.pop(0) if len(reply) > 1 else reply[0]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, subprocess.CompletedProcess):
            return reply
        return subprocess.CompletedProcess([], 0, reply.encode() if isinstance(reply, str) else reply, b"")
