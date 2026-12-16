"""Archived scope closed. Any future live adapter requires separate authorization."""

from .contracts import Error


def authorized(scope, question, runtime):
    raise Error("LIVE_DISABLED")
