"""Notebook integration, imported without requiring a notebook runtime."""

import sys
import threading


def marimo_runtime():
    mo = sys.modules.get("marimo")
    return mo if mo is not None and mo.running_in_notebook() else None


def thread_factory():
    mo = marimo_runtime()
    return mo.Thread if mo is not None else threading.Thread


def exiting():
    return getattr(threading.current_thread(), "should_exit", False)


def display_view(figure):
    mo = marimo_runtime()
    return mo.ui.anywidget(figure) if mo is not None else figure


def show(plot):
    """Append to the calling cell without replacing its existing outputs."""
    mo = marimo_runtime()
    if mo is not None:
        mo.output.append(plot._display_())
    else:
        from IPython.display import display

        display(plot)
