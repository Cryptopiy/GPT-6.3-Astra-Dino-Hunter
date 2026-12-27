"""Rebake just the head atlas at full size (stage `bakehead`), for example after a new close-up of the face."""
from . import bake


def run(j):
    bake.run(j, only=(0,))
