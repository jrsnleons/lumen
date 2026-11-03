import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import defaults  # noqa: E402
from engine import Engine  # noqa: E402

STROBE_PROGRAM_GROUPED = (6, 7, 21, 22, 38, 39)


def make(mode="grouped", transition=0.0):
    show = defaults.default_show()
    show["rig"]["mode"] = mode
    show["settings"]["transition"] = transition
    return Engine(show)


class Clock:
    """Steps an engine forward in small increments, as the output thread would."""

    def __init__(self, e, t=1000.0):
        self.e, self.t = e, t
        e.render(t)

    def run(self, secs, step=0.05):
        frames = []
        n = int(round(secs / step))
        for _ in range(n):
            self.t += step
            frames.append(self.e.render(self.t))
        return frames


def ch(frame, n):
    return frame[n]
