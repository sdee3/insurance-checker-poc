"""Local shim for the deployed agent handler in service/agent.py."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from service import agent as _impl  # noqa: E402
from service.agent import *  # noqa: E402,F401,F403


def handler(event, context):
    return _impl.handler(event, context)
