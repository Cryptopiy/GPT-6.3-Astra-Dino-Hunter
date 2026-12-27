"""Registry: a sound is a function (rng, i) -> array; i is the number of the variant.

spl   level at 1 m in dB SPL (A-like, over 0.2 s) of a normal event: the runtime computes the level at the listener from it
group settings group; kind: one | loop | tail (2D stereo, not spatialized)
"""
SOUNDS = {}


def snd(name, n=6, group="Ambience", spl=70.0, kind="one", var=1.5, ref=1.0, verb=1.0, **kw):
    """var: random level in dB at run time; ref: size of the source in metres (no further rise of level inside it); verb: reverberation send."""
    def deco(fn):
        SOUNDS[name] = dict(fn=fn, n=n, group=group, spl=spl, kind=kind, var=var, ref=ref, verb=verb, **kw)
        return fn
    return deco
