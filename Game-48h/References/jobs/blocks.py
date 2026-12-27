"""Common prompt blocks for every Astra request, so that the whole set keeps one style."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

SCENE = (
    "A single wide edge-to-edge 16:9 horizontal image, 2048 x 1152, for visual development of an original, exceptionally "
    "photorealistic first-person dinosaur hunting simulation. Use the realism of a wildlife documentary and the clarity of a "
    "high-end real-time game capture. Natural photographic exposure, fine material response, rich but restrained local color, "
    "deep soft shadows with detail, atmospheric depth, crisp legible silhouettes. Avoid overprocessing, painterly marks, fantasy, "
    "movie-poster staging, fake bloom, teal-orange grading or stylized concept art. No lettering, numbers, watermark, UI, logos, "
    "borders or collage. "
)
WORLD = (
    "One fictional temperate mountain reserve. A glacial lake beneath a distinctive split crown of two jagged grey mountains with "
    "pale snow streaks, the left peak slightly higher, distant densely forested ridges, tall Douglas firs, cedars, small groups of "
    "white-barked aspen, silvery fallen snags, glacial boulders, lush sword ferns, moss, willow and varied wild grasses. No "
    "buildings or man-made landmarks. "
)
NOLIFE = "No people, no hands, no weapon, no dinosaurs or other animals. "

SHEET = (
    "A neutral reference photograph for a 3D modeller, 16:9 horizontal, 2048 x 1152. One isolated subject on a plain seamless "
    "mid-grey background (about 50 percent grey), perfectly even soft shadowless light like a large overcast sky dome, very long "
    "telephoto lens so that perspective is negligible and the view feels orthographic, the whole subject inside the frame with a "
    "5 percent margin, true-to-life natural colors, razor sharp from the nearest to the farthest part, high surface detail. "
    "Documentary realism, not an illustration, not a render look. No text, numbers, labels, arrows, scale bars, watermark, "
    "borders, collage or multiple views. "
)
TEX = (
    "A square 1:1 photogrammetry-style surface scan for a realistic game material. The camera looks exactly perpendicular at a flat "
    "surface that fills the whole frame edge to edge, uniform scale everywhere, seamless tileable composition without any unique "
    "large landmark, perfectly flat even diffuse light with no directional shadows, no highlights, no vignette, no perspective, "
    "razor sharp to every corner, true-to-life natural albedo colors. No text, borders, objects that do not belong to the surface, "
    "watermark or collage. "
)


def job(out, prompt, refs=(), after=None):
    refs = list(refs)
    deps = [r for r in refs if not r.startswith("Style/") and not r.startswith("References/src/")] if after is None else after
    return {"out": out, "refs": refs, "prompt": prompt, "after": deps}


def save(name, jobs):
    p = HERE / f"{name}.json"
    p.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(p.name, len(jobs))
