"""Jobs for Astra: photo of the glove painted over my clay guide (pixel aligned), then normal and height maps of that photo."""
import json, sys
V = "Work/hands/views/"; R = "References/hands/model_"
WHERE = {"back": "the BACK of a right hand (little finger at the bottom, thumb at the top)", "palm": "the PALM of a right hand (little finger at the top, thumb at the bottom)",
         "thumb": "the THUMB SIDE of a right hand, fingers pointing left", "pinky": "the LITTLE FINGER SIDE of a right hand, fingers pointing right",
         "fingers": "a sheet of ten separate glove fingers in side view, cut off at their roots"}
MAT = ("worn tobacco-brown glove leather of a hunter, exactly the leather, colour and wear of the glove in the second picture: thin supple goatskin, fine natural pebble grain with tiny irregular pores, warm dark brown, "
       "lighter rubbed amber-brown patches on the knuckles, finger tips and along the edges of the seams, darker oily areas in the hollows")


def photo(v, extra):
    return (f"Precise retexturing task. The FIRST attached picture is a grey clay 3D render of a snug leather glove, showing {WHERE[v]}, on a plain grey background. Turn this exact render into a photograph of a real glove made of {MAT}. "
            "ABSOLUTELY KEEP THE GEOMETRY: same crop, same size, same outline of every finger to the pixel, same position of all seams, same background. Do not move, rotate, bend, lengthen or thicken anything. "
            "The welted seams with their row of small stitches drawn in the clay render become real raised leather seams with small tan-brown waxed thread stitches at exactly those lines. "
            f"Add the natural relief of a glove that has been worn for years: {extra} The creases are real folds in the leather, irregular, following the anatomy, of different length and depth, never a regular pattern. "
            "LIGHT: completely flat, even, shadowless studio light from all sides like a cross-polarised texture scan: no highlights, no gloss, no directional shadow, only gentle darkening inside the creases. "
            "The leather surface is clean natural grain: NO fibres, NO hairs, NO worm-like scribbles, no painted strokes, no noise. Extremely sharp, macro photograph, everything in focus. Plain mid grey background. No sleeve, no text, no ring, no extra objects.")


EX = {"back": "a cluster of fine transverse wrinkles over each finger joint, soft diagonal tension folds from the thumb root and from the knuckles towards the wrist, stretched smooth leather on the four knuckles, small gathers in front of the rolled hem at the wrist.",
      "palm": "deep transverse creases at every finger joint and at the finger roots, long natural palm creases, compressed wrinkles beside the thumb root seam, polished darker leather on the pads of the fingers and the heel of the hand, small gathers at the wrist.",
      "thumb": "wrinkles at the joints of the thumb and of the index finger, star-like tension folds at the web between the thumb and the index finger, compression folds at the wrist.",
      "pinky": "wrinkles at the joints of the little finger, long soft folds along the outer edge of the hand, compression folds at the wrist.",
      "fingers": "transverse wrinkles at every joint, deeper on the inner side of the finger, finer on the back."}
NORM = ("Convert the attached photograph into its exact tangent/camera space NORMAL MAP, as baked from a high resolution 3D scan of this object. Same crop, same size, pixel-aligned: every contour, crease, seam, stitch and grain stays exactly in place. "
        "Standard OpenGL encoding: red = surface turned to the right, green = surface turned up, blue = surface facing the camera; flat areas facing the camera are RGB(128,128,255). The big round forms of the hand AND all fine creases, seams, stitches and the leather grain are in the normals. "
        "No colour of the leather, no lighting, no shadow. Background flat RGB(128,128,255). Only the normal map.")
HEI = ("Convert the attached photograph into a HEIGHT MAP of its FINE SURFACE RELIEF ONLY, like a displacement map of the leather after the big round shape of the hand has been removed. Same crop, same size, pixel-aligned: every crease, seam, stitch stays exactly in place. "
       "Pure greyscale: undisturbed leather is an even middle grey everywhere, wrinkles and folds are drawn as smooth relief: creases dark (deep), the leather rolls between them light (raised), welted seams light with a dark line in the middle, stitches light, pebble grain very faint. "
       "Colour differences and rubbed patches of the leather must NOT appear. No lighting, no shadows, no outlines. Background the same even middle grey.")
SW = {"sl_back": "from the back of the hand", "sl_palm": "from the palm side", "sl_thumb": "from the thumb side", "sl_pinky": "from the little finger side"}


def sleeve(v):
    return (f"Precise retexturing task. The FIRST attached picture is a grey clay 3D render of the forearm sleeve of a hunting jacket with its cuff, seen {SW[v]}, on a plain grey background. Turn this exact render into a photograph of the real sleeve made of the "
            "olive moss-green waxed cotton of the jacket in the second picture: heavy tightly woven canvas soaked with wax, matt, with cloudy darker waxed areas, pale yellowish-grey rubbed fold ridges and scuffed edges, small sharp crinkle lines that a waxed jacket gets after years of wear. "
            "ABSOLUTELY KEEP THE GEOMETRY: same crop, same size, same outline to the pixel, same big folds, same position of the cuff, strap, seams, snap and background. Do not move, bend or resize anything. "
            "The rows of stitches drawn in the clay render become real orange-brown thread topstitching with slight puckering at exactly these lines; the flat seam band stays a felled seam; the grey disc is a domed aged steel snap button with fine scratches and a thin rim. "
            "Add secondary natural relief: small creases branching from the big folds, crinkles in the hollows, slightly frayed lighter edges of the cuff and strap. Irregular, natural, never a repeating pattern. "
            "LIGHT: completely flat, even, shadowless studio light from all sides like a cross-polarised texture scan: no highlights, no directional shadow, only gentle darkening inside the folds. "
            "Clean woven cloth: NO fibres lying on it, NO hairs, NO worm-like scribbles, no painted strokes. Extremely sharp, everything in focus. Plain mid grey background. No hand, no glove, no text, no extra objects.")


NORM_S = NORM.replace("The big round forms of the hand AND all fine creases, seams, stitches and the leather grain are in the normals. ", "The big folds AND all small creases, seams, stitches, the snap and the faint weave are in the normals. ").replace("No colour of the leather", "No colour of the cloth")
if __name__ == "__main__":
    vs = sys.argv[2].split(","); J = []
    for v in vs:
        if v in SW:
            J.append({"out": R + v + ".png", "refs": [V + v + "_clay.png", "Style/09.png"], "prompt": sleeve(v)}); J.append({"out": R + v + "_N.png", "refs": [R + v + ".png"], "prompt": NORM_S}); continue
        J.append({"out": R + v + ".png", "refs": [V + v + "_clay.png", "Style/09.png"], "prompt": photo(v, EX[v])})
        J.append({"out": R + v + "_N.png", "refs": [R + v + ".png"], "prompt": NORM})
        J.append({"out": R + v + "_H.png", "refs": [R + v + ".png"], "prompt": HEI})
    json.dump(J, open(sys.argv[1], "w"), indent=1)
