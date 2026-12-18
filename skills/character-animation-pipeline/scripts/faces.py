"""Draw 2D expression textures (1000x1000 PNG) that are projected onto the front of the head.

u = left to right as the viewer sees it, v = up. Pixel mode drops fine detail and thickens strokes,
because anything thinner than one output pixel flickers or disappears after downsampling.
"""
import argparse
from pathlib import Path

from svgpng import svg2png


EXPRESSIONS = ("idle", "blink", "happy", "surprised", "angry", "oof", "curious", "skeptical", "wink", "pout", "laugh", "sad")


def draw(expression, skin="#f6cfae", blush="#ee9a78", ink="#2a2030", mouth="#8c3a36", pixel=False, eye_gap=165, extra=""):
    left, right = 500 - eye_gap, 500 + eye_gap
    w = 34 if pixel else 15
    line = f'stroke="{ink}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" fill="none"'
    lips = f'stroke="{mouth}" stroke-width="{32 if pixel else 13}" stroke-linecap="round" fill="none"'
    out = [f'<rect width="1000" height="1000" fill="{skin}"/>']
    for x in (left - 85, right + 85):
        out.append(f'<ellipse cx="{x}" cy="735" rx="62" ry="34" fill="{blush}" opacity="{1 if pixel else .55}"/>')
    for x, s in ((left, -1), (right, 1)):
        if expression in ("idle", "angry", "pout"):
            out.append(f'<ellipse cx="{x}" cy="620" rx="46" ry="72" fill="{ink}"/>'
                       f'<circle cx="{x + 14}" cy="590" r="{20 if pixel else 15}" fill="#fff"/>')
        if expression == "idle":
            out.append(f'<path d="M{x - 34} 500Q{x} 482 {x + 34} 500" {line}/>')
        elif expression == "angry":
            out.append(f'<path d="M{x - s * 95} 500H{x + s * 95}V530L{x - s * 95} 600Z" fill="{skin}"/>'
                       f'<path d="M{x - s * 70} 585L{x + s * 75} 515" {line.replace(str(w), str(w + 10), 1)}/>')
        elif expression == "pout":                            # lids a little low, brows drawn together, lips pushed up
            out.append(f'<path d="M{x - 70} 530H{x + 70}V570H{x - 70}Z" fill="{skin}"/><path d="M{x - 58} 572Q{x} 558 {x + 58} 572" {line}/>'
                       f'<path d="M{x - s * 42} 512L{x + s * 42} 482" {line}/>')
        elif expression == "curious":                         # both eyes up and to one side, far brow raised
            out.append(f'<ellipse cx="{x}" cy="612" rx="76" ry="84" fill="#fff" stroke="{ink}" stroke-width="{0 if pixel else 9}"/>'
                       f'<ellipse cx="{x + 26}" cy="588" rx="36" ry="44" fill="{ink}"/>'
                       f'<path d="M{x - 40} {492 - s * 26}Q{x} {462 - s * 26} {x + 40} {492 - s * 26}" {line}/>')
        elif expression == "skeptical":                       # heavy lids, side-eye, one brow up and one down
            out.append(f'<ellipse cx="{x}" cy="625" rx="74" ry="62" fill="#fff"/><ellipse cx="{x + 28}" cy="630" rx="32" ry="42" fill="{ink}"/>'
                       f'<rect x="{x - 95}" y="540" width="190" height="72" fill="{skin}"/><path d="M{x - 78} 612H{x + 78}" {line}/>'
                       f'<path d="M{x - 45} {545 if s < 0 else 478}L{x + 45} {562 if s < 0 else 470}" {line}/>')
        elif expression == "wink" and s > 0:
            out.append(f'<ellipse cx="{x}" cy="615" rx="50" ry="76" fill="{ink}"/><circle cx="{x + 15}" cy="584" r="{20 if pixel else 16}" fill="#fff"/>'
                       f'<path d="M{x - 38} 478Q{x} 450 {x + 38} 478" {line}/>')
        elif expression == "wink":
            out.append(f'<path d="M{x - 58} 640Q{x} 575 {x + 58} 640M{x - 34} 515Q{x} 497 {x + 34} 515" {line}/>')
        elif expression == "blink":
            out.append(f'<path d="M{x - 55} 625Q{x} 665 {x + 55} 625M{x - 34} 505Q{x} 487 {x + 34} 505" {line}/>')
        elif expression == "happy":
            out.append(f'<path d="M{x - 55} 645Q{x} 570 {x + 55} 645M{x - 34} 490Q{x} 468 {x + 34} 490" {line}/>')
        elif expression == "surprised":
            out.append(f'<circle cx="{x}" cy="615" r="84" fill="#fff" stroke="{ink}" stroke-width="{0 if pixel else 10}"/>'
                       f'<circle cx="{x}" cy="615" r="30" fill="{ink}"/><path d="M{x - 38} 462Q{x} 436 {x + 38} 462" {line}/>')
        elif expression == "laugh":                           # eyes squeezed shut and pushed up by the cheeks, brows high
            out.append(f'<path d="M{x - 62} 655Q{x} 555 {x + 62} 655" {line.replace(str(w), str(w + 5), 1)}/>'
                       f'<path d="M{x - 36} 468Q{x} 442 {x + 36} 468" {line}/>')
        elif expression == "sad":                             # eyes looking down, inner ends of the brows lifted
            out.append(f'<ellipse cx="{x}" cy="632" rx="44" ry="64" fill="{ink}"/><circle cx="{x + 13}" cy="606" r="{19 if pixel else 14}" fill="#fff"/>'
                       f'<path d="M{x - 80} 548L{x + 80} 548L{x + 80} {592 if s > 0 else 572}L{x - 80} {572 if s > 0 else 592}Z" fill="{skin}"/>'
                       f'<path d="M{x - 52} {574 if s > 0 else 590}Q{x} 570 {x + 52} {590 if s > 0 else 574}" {line}/>'
                       f'<path d="M{x + s * 48} 505L{x - s * 46} 468" {line}/>')
            if s > 0 and not pixel:
                out.append(f'<path d="M{x + 40} 690Q{x + 58} 724 {x + 46} 742Q{x + 30} 752 {x + 26} 734Q{x + 26} 716 {x + 40} 690Z" fill="#9fd3ef" stroke="#4f8fb8" stroke-width="5"/>')
        elif expression == "oof":
            out.append(f'<path d="M{x + s * 55} 565L{x - s * 48} 618L{x + s * 55} 671" {line}/>')
    out.append({
        "idle": f'<path d="M462 770Q500 792 538 770" {lips}/>',
        "blink": f'<path d="M462 770Q500 792 538 770" {lips}/>',
        "happy": f'<path d="M435 752H565Q555 835 500 835Q445 835 435 752Z" fill="{mouth}"/>',
        "surprised": f'<ellipse cx="500" cy="795" rx="34" ry="46" fill="{mouth}"/>',
        "angry": f'<path d="M448 800Q500 750 552 800" {lips}/>',
        "pout": f'<path d="M462 800Q500 752 538 800" {lips}/><path d="M474 826Q500 838 526 826" {lips} opacity="{0 if pixel else .5}"/>',
        "curious": f'<ellipse cx="500" cy="785" rx="20" ry="22" fill="{mouth}"/>',
        "skeptical": f'<path d="M448 792Q505 792 552 762" {lips}/>',
        "wink": f'<path d="M425 748H575Q565 846 500 846Q435 846 425 748Z" fill="{mouth}"/><path d="M425 748H575L570 776H430Z" fill="#fff"/>',
        "oof": f'<path d="M445 785Q472 760 500 785T555 785" {lips}/>',
        "laugh": f'<path d="M410 742H590Q584 880 500 880Q416 880 410 742Z" fill="{mouth}"/><path d="M415 742H585L580 772H420Z" fill="#fff"/>'
                 f'<path d="M448 846Q500 812 552 846Q534 876 500 876Q466 876 448 846Z" fill="#e3786c"/>',
        "sad": f'<path d="M455 808Q500 772 545 808" {lips}/>',
    }[expression])
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">{"".join(out)}{extra}</svg>'


def make_all(folder, pixel=False, **colors):
    """extra: SVG drawn over every expression, such as glasses or freckles; or a function(pixel) that returns it."""
    if callable(colors.get("extra")):
        colors["extra"] = colors["extra"](pixel)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    for e in EXPRESSIONS:
        paths[e] = folder / f"{'px_' if pixel else ''}{e}.png"
        svg2png(bytestring=draw(e, pixel=pixel, **colors).encode(), write_to=str(paths[e]),
                         output_width=1000, output_height=1000)
    return paths


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--pixel", action="store_true")
    ap.add_argument("--skin", default="#f6cfae")
    a = ap.parse_args()
    print(*make_all(a.out, a.pixel, skin=a.skin).values(), sep="\n")
