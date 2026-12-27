"""References of the understory: flat scans of leaves (sources of geometry and colour) and whole plants (targets)."""
from blocks import *

L = "References/plants/under/scan_"
U = "References/plants/under/"
FLAT = (
    "A flat botanical scan for a 3D artist, 16:9 horizontal, 2048 x 1152, as if the pieces were laid on a glass flatbed scanner and photographed "
    "exactly perpendicular: a plain seamless uniform mid-grey background (50 percent grey), perfectly even shadowless light, no cast shadows, no "
    "gloss, true natural colors, razor sharp veins and edges. The pieces lie completely flat, do not touch or overlap each other, have wide empty gaps "
    "between them, are fully visible with their whole outline and are as large as the frame allows. No text, numbers, labels, watermark, paper, "
    "tape, insects, borders. "
)
UP = "Every piece is exactly vertical with its base or stalk at the bottom and its tip at the top. "

jobs = [
    job(L + "sword_pinnae.png", FLAT + UP + "Nine separate single leaflets (pinnae) of a western sword fern (Polystichum munitum) side by side in one row, "
        "each filling almost the full height of the frame: long narrow lance shape, slightly sickle-curved, finely serrated edges with tiny forward-pointing "
        "teeth, one small triangular lobe (auricle) at the base on one side only, a thin pale midrib, forked side veins, glossy deep green, one or two a little "
        "lighter fresh green.", ["References/plants/sword_fern_frond.png"]),
    job(L + "lady_pinnae.png", FLAT + UP + "Seven separate single pinnae of a lady fern (Athyrium filix-femina) side by side in one row, each filling almost the full "
        "height of the frame: each pinna is a narrow long triangle-shaped feather, made of about 18 pairs of small oblong deeply toothed pinnules on a thin pale "
        "green axis, pinnules become smaller to the pointed tip, fresh light yellow-green, thin translucent tissue, clearly visible gaps between the pinnules."),
    job(L + "bracken_rust.png", FLAT + UP + "Seven separate single pinnae of a dead autumn bracken fern side by side in one row, each filling almost the full height of "
        "the frame: each pinna is a long narrow triangular feather with about 16 pairs of oblong lobed pinnules on a thin brown axis, dry, slightly curled, rich rust-red, "
        "cinnamon and copper-brown with some darker brown spots and a few ochre parts.", ["Style/03.png"]),
    job(L + "shrub_leaves.png", FLAT + UP + "Ten separate single leaves in two rows of five. Upper row: five leaves of red huckleberry and similar understory shrubs, "
        "plain oval with a short pointed tip and short stalk, smooth edge, pale midrib and soft side veins, thin bright fresh green. Lower row: five leaves of vine maple "
        "(Acer circinatum), round palmate with seven to nine pointed toothed lobes, bright yellow-green, with slender stalk.", ["Style/02.png"]),
    job(L + "blue_willow.png", FLAT + UP + "Twelve separate single leaves in two rows of six. Upper row: six leaves of a wild blueberry bush, elliptical with a pointed tip and very finely "
        "toothed edge, medium green with a slight blue tone, clear pale vein net, short stalk. Lower row: six leaves of a mountain willow, long narrow lance shape, about five "
        "times longer than wide, pale midrib, grey-green upper side, one of them turned over to show the silvery pale underside.", ["Style/06.png"]),
    job(L + "sorrel_clover.png", FLAT + "Ten separate complete compound leaves seen exactly from above, spread flat, in two rows of five. Upper row: five leaves of redwood sorrel "
        "(Oxalis oregana), each with exactly three broad heart-shaped leaflets joined at the centre with the notch at the outer edge and a soft fold line through each leaflet, "
        "matte fresh green with a slightly paler centre. Lower row: three leaves of white clover, each with exactly three rounded egg-shaped leaflets with a pale V-shaped band and fine "
        "teeth, and two whorls of bunchberry (Cornus canadensis), each a rosette of six pointed oval leaves with strong curved parallel veins.", ["Style/02.png"]),
    job(L + "flowers.png", FLAT + "Fifteen separate small wild flowers seen exactly from above with fully open petals and without stems, in three rows of five, each as large as possible. Upper row: five "
        "white wood sorrel flowers with five rounded petals with fine pink-violet veins and a yellow centre. Middle row: three white bunchberry flowers with four broad pointed white bracts "
        "and a tiny green-dark centre cluster, and two white and yellow small daisies. Lower row: five glossy bright yellow buttercup flowers with five rounded petals and "
        "a golden centre of stamens."),
    job(L + "herb_leaves.png", FLAT + "Ten separate leaves in two rows. Upper row, four pieces: two palmate leaves of a broadleaf lupine seen exactly from above, each with eight narrow lance-shaped "
        "leaflets radiating like a star from one centre; and two feathery finely divided leaves of yarrow, long and narrow like a soft green feather, vertical. Lower row, six pieces, "
        "vertical with the stalk at the bottom: two ribwort plantain leaves with long parallel veins, two toothed three-part wild strawberry leaves, two rounded toothed violet leaves."),
    job(L + "lupine_yarrow.png", FLAT + "Flower parts in even light. Left third: one complete upright flower spike of a purple-blue lupine with dense whorls of pea flowers, blue-violet with "
        "white-pink spots, darker unopened buds at the top, vertical, seen exactly from the side, almost full frame height. Middle third: eight single lupine pea flowers cut off and laid "
        "flat in two columns, side view, violet-blue. Right third: two flat-topped white yarrow flower heads made of many tiny five-petal florets seen exactly from above, one above the other.",
        ["Style/06.png"]),
    job(L + "fallen_leaves.png", FLAT + UP + "Fifteen separate fallen autumn leaves in three rows of five. Upper row: five quaking aspen leaves, nearly round with a small point, finely toothed edge and a "
        "long flat stalk, pure golden yellow with small brown specks. Middle row: five quaking aspen leaves, amber, orange-brown and brown with dark blotches and slightly nibbled edges. "
        "Lower row: two dry brown vine maple leaves, two dark brown decayed oval leaves, one red-orange huckleberry leaf.", ["Style/03.png"]),
    job(L + "grass_blades.png", FLAT + UP + "Twelve separate single blades of wild grass and sedge side by side in one row, straight, each filling the full height of the frame: from "
        "very narrow (fescue) to broad (reed leaf), long parallel veins, a central fold line, slowly narrowing to a fine pointed tip, different natural greens from blue-green to yellow-green, two of "
        "them with dry straw-colored tips."),
    job(L + "grass_dry.png", FLAT + UP + "Twelve separate pieces side by side in one row, straight, each filling the full height of the frame. Eight dry dead blades of wild grass and "
        "reed, straw-gold, pale beige and brown with fine parallel fibres and darker spots, from very narrow to broad. Then four golden feathery seed heads (panicles) of tall "
        "meadow reed grass on thin stalks, made of hundreds of tiny pale golden spikelets with fine awns.", ["Style/03.png"]),
    job(L + "moss_sprigs.png", FLAT + UP + "Twelve separate single shoots of forest feather moss (Hylocomium, Rhytidiadelphus, Kindbergia) side by side in two rows of six, each a tiny fern-like "
        "or bottle-brush shoot densely covered with minute pointed leaves, vivid yellow-green at the tip and darker olive to brown at the base, as a macro photograph.", ["Style/02.png"]),
    job(L + "litter.png", FLAT + "Forest floor litter pieces. Left third: two closed brown Douglas fir cones with three-pointed bracts between the scales, vertical, side view, one above the other. "
        "Middle third: six thin dead conifer twigs of different length, some forked, grey-brown bark with lichen, vertical side by side. Right third: twenty single fallen fir "
        "needles, red-brown, orange-brown and dark brown, scattered without touching each other.", ["Style/02.png"]),
    # Whole plants
    job(U + "lady_fern.png", SHEET + "One complete lady fern plant (Athyrium filix-femina) about 80 cm tall in early summer: a loose shuttlecock of about ten "
        "arching light green fronds, each frond a long pointed oval, twice divided and lacy, thin pale green stalks from one crown at the ground, seen strictly from the side.", ["Style/01.png"]),
    job(U + "bracken_autumn.png", SHEET + "One bracken fern plant in October, about 60 cm tall, dead but still upright: three to five stiff brown stalks with "
        "triangular twice divided fronds, rust-red, copper and cinnamon-brown, slightly curled dry tips, whole plant from the side, exactly the kind of rusty ferns "
        "in the foreground of the attached picture.", ["Style/03.png"]),
    job(U + "fern_winter.png", SHEET + "One dead collapsed sword fern in early winter, about 35 cm high and 110 cm wide: brown and cinnamon dry fronds arching over and lying on the "
        "ground, curled leaflets, a thin layer of fresh snow on the upper sides of the fronds, whole plant from the side, exactly like the brown ferns of the attached picture.", ["Style/04.png"]),
    job(U + "willow.png", SHEET + "One dense mountain willow bush, 2.2 m high and 2.5 m wide, growing on a river bank, many thin ascending stems from the ground, narrow grey-green to "
        "yellow-green leaves, irregular rounded crown with gaps, whole bush from the side in late summer.", ["Style/03.png"]),
    job(U + "blueberry.png", SHEET + "One wild blueberry bush about 60 cm high and 70 cm wide, thin branching greenish-brown stems, dense small elliptical fresh green leaves, small clusters of "
        "ripe blue berries with a pale waxy bloom and a few pink unripe ones, whole plant from the side.", ["Style/06.png"]),
    job(U + "sorrel_patch.png", SHEET + "One dense patch of wood sorrel (Oxalis) about 45 cm wide and 12 cm high: many three-part leaves with heart-shaped leaflets on thin stalks at different "
        "heights, six tiny white five-petal flowers above the leaves, seen from the side and from 35 degrees above.", ["Style/02.png"]),
    job(U + "lupine.png", SHEET + "One wild lupine plant about 75 cm high with four upright purple-blue flower spikes, palmate star-like leaves on long stalks, whole plant from the side."),
    job(U + "yarrow.png", SHEET + "One wild white yarrow plant about 55 cm high, four thin upright stems with flat-topped white flower heads, feathery finely divided leaves along the "
        "stems and a rosette at the base, whole plant from the side.", ["Style/06.png"]),
    job(U + "reeds.png", SHEET + "Three clumps of lake reeds and sedges next to each other with clear gaps, side view, each about 110 cm high, the same species in three seasons: left fresh green "
        "in early summer, middle golden and half dry in autumn, right pale straw, broken and bent in winter with a little snow.", ["Style/01.png", "Style/04.png"]),
    job(U + "meadow_grass.png", SHEET + "One loose clump of tall mountain meadow grass in September, 100 cm high: thin arching blades green at the base and golden at the tips, about fifteen thin "
        "stems with drooping feathery golden seed heads all leaning gently to the right, whole clump from the side.", ["Style/03.png"]),
    job(U + "small_herbs.png", SHEET + "Five small meadow plants next to each other with clear gaps, seen from the side: a yellow buttercup 30 cm high with several flowers, white clover 15 cm high "
        "with round flower heads, a small white daisy, ribwort plantain with brown flower heads, a wild strawberry plant with small red berries."),
    job(U + "shrub_winter.png", SHEET + "Two bare leafless understory shrubs in early winter next to each other with a clear gap: left a thin huckleberry or vine maple 1.5 m high with fine "
        "reddish brown branching twigs and small buds, right a dense bare willow bush 2 m high with many thin upright stems, a little snow on the twigs, whole plants from the side.", ["Style/04.png"]),
    job(U + "crozier.png", SHEET + "A group of four young curled fern croziers (fiddleheads), 8 to 25 cm high, thick pale green stalks, brown at the base, covered with fine translucent hairs and brown "
        "scales, tightly rolled spirals with folded tiny leaflets, side view close-up.", ["Style/02.png"]),
]
save("understory", jobs)
