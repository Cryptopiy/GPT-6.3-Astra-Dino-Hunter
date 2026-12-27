from blocks import *
MOON = ("A square telescope photograph of the full moon, the disc exactly centred and filling 96 percent of the frame, perfectly round, pure black background, "
 "natural neutral grey colour with the true pattern of dark maria, bright highlands, Tycho rays and small craters as seen from the northern hemisphere, "
 "sharp to the limb, moderate contrast, no glow, no stars, no clouds, no text, no border.")
STARS = SCENE + WORLD + NOLIFE + ("Clear moonless-looking summer night at the shore of the glacial lake, eye height 1.65 m, wide 24 mm view toward the twin peaks. "
 "About half of the frame is sky: thousands of fine sharp stars of very different brightness, a faint restrained natural Milky Way band rising diagonally behind the peaks, not oversaturated, "
 "deep blue-grey night sky that is slightly lighter at the horizon, thin silver mist lies on the lake, silhouettes of firs, a soft low moonlight from the left on the snow of the peaks. "
 "Long exposure realism but restrained, no light pollution, no aurora, no meteor.")
save("sky", [job("References/sky/moon.png", MOON), job("References/sky/night_stars.png", STARS, ["Style/01.png"])])
