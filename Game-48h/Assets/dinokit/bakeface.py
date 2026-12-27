"""Rebake just the head atlas at the normal half resolution."""
from . import bake


def run(j):
    bake.run(j, half=True, only=(0,))
