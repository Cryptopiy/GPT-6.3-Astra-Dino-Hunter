"""dinokit: implicit sculpture -> mesh -> UV -> projected textures -> rig -> .dmesh for the animals of Dino Hunter. See README.md."""
from . import room  # thread limits before numpy

room.wait(2.5)

def species_name(folder):
    """Match the spelling used by EDinoSpecies and asset paths."""
    return "TRex" if folder.lower() == "trex" else folder.capitalize()

