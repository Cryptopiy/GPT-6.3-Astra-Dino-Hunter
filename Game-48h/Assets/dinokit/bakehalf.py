"""Quick bake at half size (stage `bakehalf`)."""
from . import bake


def run(j):
    bake.run(j, half=True)
