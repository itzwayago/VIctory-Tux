"""Original vector artwork and icon paths for the Tux launcher."""
import random

ICONS = {
    "play": "M6 4 L20 12 6 20 Z",
    "home": "M3 11 12 3 21 11 V20 H15 V14 H9 V20 H3 Z",
    "tune": "M3 6H8 M12 6H21 M3 12H14 M18 12H21 M3 18H6 M10 18H21 M8 4H12V8H8Z M14 10H18V14H14Z M6 16H10V20H6Z",
    "display": "M4 4H20Q22 4 22 6V15Q22 17 20 17H4Q2 17 2 15V6Q2 4 4 4Z M8 21H16 M12 17V21",
    "controls": "M8 6H16Q20 5 21 10L22 16Q22 21 18 18L15 15H9L6 18Q2 21 2 16L3 10Q4 5 8 6Z M6 10.5H10 M8 8.5V12.5 M15 11.5h.3 M18 9.5h.3",
    "stats": "M3 3V20H22 M7 15V11 M12 15V5 M17 15V8",
    "cpu": "M6 5H18Q19 5 19 6V18Q19 19 18 19H6Q5 19 5 18V6Q5 5 6 5Z M9 9H15V15H9Z M9 2V5 M15 2V5 M9 19V22 M15 19V22 M2 9H5 M2 15H5 M19 9H22 M19 15H22",
    "terminal": "M4 5L11 12 4 19 M12 19H21",
    "folder": "M2 7V5Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18Z M2 10H22",
    "external": "M13 4H20V11 M20 4L10 14 M10 5H5Q4 5 4 6V19Q4 20 5 20H18Q19 20 19 19V14",
    "right": "M9 5L16 12 9 19",
    "down": "M5 9L12 16 19 9",
    "check": "M4 12L9 17 20 6",
    "speed": "M3 18A10 10 0 1 1 21 18H3 M12 14L18 8 M11 14a1 1 0 1 0 2 0a1 1 0 1 0 -2 0",
    "fast": "M3 13L13 2 12 10 21 10 10 22 12 13Z",
    "layers": "M2 7 12 2 22 7 12 12Z M2 12 12 17 22 12 M2 17 12 22 22 17",
    "focus": "M3 9V4H8 M16 4H21V9 M3 15V20H8 M16 20H21V15 M8 8H16V16H8Z",
    "shield": "M12 2L21 6V11Q21 18 12 22Q3 18 3 11V6Z M8 12L11 15 16 9",
    "wave": "M2 12H6L9 5 14 19 17 12H22",
    "box": "M3 7L12 2 21 7 21 17 12 22 3 17Z M3 7L12 12 21 7 M12 12V22",
    "clock": "M21 12A9 9 0 1 1 3 12A9 9 0 1 1 21 12 M12 7V12L16 14",
    "spark": "M10 3Q10 11 2 12Q10 13 10 21Q11 13 18 12Q11 11 10 3Z M19 3V8 M16.5 5.5H21.5",
    "refresh": "M20 5V11H14 M20 11A8 8 0 1 0 19 16",
    "download": "M12 3V15 M7 10L12 15 17 10 M4 16V20H20V16",
    "warn": "M12 3L22 20H2Z M12 9V13 M12 16V16.2",
    "code": "M7 6L1 12 7 18 M17 6L23 12 17 18 M14 3L10 21",
    "file": "M5 3H14L19 8V21H5Z M14 3V8H19 M9 12H15 M9 16H15",
    "keyboard": "M2 5H22V19H2Z M6 9h.1 M10 9h.1 M14 9h.1 M18 9h.1 M6 12h.1 M10 12h.1 M14 12h.1 M18 12h.1 M8 15H16",
    "stop": "M5 5H19V19H5Z",
    "copy": "M8 8H20V21H8Z M15 5V3H4V16H5",
    "close": "M5 5L19 19 M19 5L5 19",
    "save": "M3 4H17L21 8V21H3Z M7 4V10H16V4 M7 21V15H17V21",
    "github": "M8 21V18Q4 19 3 16 M16 21V17Q16 15 15 15Q21 14 21 9Q21 7 19 5L19 2L15 4Q12 3 9 4L5 2L5 5Q3 7 3 9Q3 14 9 15Q8 16 8 18",
}




INK, CREAM, SUN, CORAL, SEA = "#0a0d12", "#fff1d6", "#ffc21a", "#ff6247", "#0f4650"


def icon_svg(name, color):
    if name == "tux":
        shapes = f"""<path fill="{SUN}" d="M12 .8A11.2 11.2 0 1 0 12 23.2A11.2 11.2 0 1 0 12 .8Z"/>
        <path fill="{INK}" d="M12 3C7.6 3 6 6.500 6 10.500C6 14 5.200 16 4 19.800A11.200 11.200 0 0 0 20 19.800C18.800 16 18 14 18 10.500C18 6.500 16.400 3 12 3Z"/>
        <path fill="{CREAM}" d="M12 9C11 6.500 7.400 7 7.400 11C7.400 14 9.500 15.600 12 15.600C14.500 15.600 16.600 14 16.600 11C16.600 7 13 6.500 12 9Z"/>
        <path fill="{INK}" d="M6.500 9H11.500V9.600H12.500V9H17.500C17.500 11.600 16.600 12.800 15 12.800C13.500 12.800 12.700 11.800 12.500 10.500H11.500C11.300 11.800 10.500 12.800 9 12.800C7.400 12.800 6.500 11.600 6.500 9Z"/>
        <path fill="{CORAL}" d="M12 11.800C13.500 12 15 13 15.300 13.700C14 14.500 13 14.700 12 14.700C11 14.700 10 14.500 8.700 13.700C9 13 10.500 12 12 11.800Z"/>"""
    else:
        fill = color if name in ("play", "stop") else "none"
        shapes = f'<path d="{ICONS[name]}" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="{fill}"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">{shapes}</svg>'.encode()


# Block capitals with cut corners, 100 units high: advance width and outline.
LETTERS = {
    "V": (72, "M0 0H25L37 62 49 0H74L52 100H22Z"),
    "I": (30, "M2 0H27V100H2Z"),
    "C": (66, "M14 0H50L63 13V36H39V22H26V78H39V63H63V87L50 100H14L1 87V13Z"),
    "T": (62, "M0 0H61V23H43V100H18V23H0Z"),
    "O": (67, "M14 0H51L64 13V87L51 100H14L1 87V13Z M26 22V78H39V22Z"),
    "R": (67, "M2 0H51L64 13V47L54 56 66 100H41L32 60H27V100H2Z M27 21V41H39V21Z"),
    "Y": (68, "M0 0H25L35 35 45 0H70L47 61V100H22V61Z"),
    "U": (67, "M1 0H26V78H39V0H64V87L51 100H14L1 87Z"),
    "X": (71, "M1 0H27L36 29 45 0H71L50 49 72 100H46L36 69 26 100H0L22 49Z"),
}


def lettering(lines):
    """Slanted wordmark; lines of (text, colour). Returns the SVG and its aspect ratio."""
    out, width = [], 0
    for row, (text, color) in enumerate(lines):
        x = 0
        for ch in text:
            advance, d = LETTERS[ch]
            out.append(f'<path transform="translate({x} {row * 112})" d="{d}" fill="{color}" fill-rule="evenodd"/>')
            x += advance + 4
        width = max(width, x)
    height = 112 * len(lines) - 12
    lean = height * .14
    total = width + lean
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total:.1f} {height}">'
           f'<g transform="matrix(1 0 -.14 1 {lean:.1f} 0)">{"".join(out)}</g></svg>')
    return svg.encode(), total / height


def poster():
    """Tux on the seafront, drawn in a 1200 by 640 view. The left half stays dark for text."""
    rnd = random.Random(41)
    out = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 640"><defs>
    <linearGradient id="sky" x2="0" y2="1"><stop stop-color="#0a2630"/><stop offset=".55" stop-color="#17616a"/><stop offset="1" stop-color="#ff8a5c"/></linearGradient>
    <linearGradient id="sea" x2="0" y2="1"><stop stop-color="#1b6a70"/><stop offset="1" stop-color="#08222b"/></linearGradient>
    <linearGradient id="lens" x2="0" y2="1"><stop stop-color="#0b2a34"/><stop offset=".42" stop-color="#1c7079"/><stop offset=".66" stop-color="{CORAL}"/><stop offset="1" stop-color="{SUN}"/></linearGradient>
    <linearGradient id="rim" x2="1" y2="0"><stop stop-color="{SUN}"/><stop offset=".1" stop-color="{CORAL}" stop-opacity=".55"/><stop offset=".2" stop-color="{INK}" stop-opacity="0"/></linearGradient>
    <linearGradient id="dark"><stop stop-color="{INK}" stop-opacity=".94"/><stop offset=".34" stop-color="{INK}" stop-opacity=".66"/><stop offset=".6" stop-color="{INK}" stop-opacity="0"/></linearGradient>
    <linearGradient id="floor" x2="0" y2="1"><stop offset=".55" stop-color="{INK}" stop-opacity="0"/><stop offset="1" stop-color="{INK}" stop-opacity=".9"/></linearGradient>
    </defs><rect width="1200" height="640" fill="url(#sky)"/>''']

    def path(d, color, extra=""):
        out.append(f'<path d="{d}" fill="{color}" {extra}/>')

    def box(x, y, w, h, color, opacity=1):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}" opacity="{opacity}"/>')

    for r, color in ((300, "#d9705a"), (252, "#ff7d55"), (204, "#ff9e4d"), (156, SUN)):
        out.append(f'<circle cx="870" cy="262" r="{r}" fill="{color}"/>')
    # A row of seafront hotels: stepped roofs, fins and lit window bands.
    x = 250
    while x < 1200:
        w, h = rnd.randint(46, 92), rnd.randint(46, 150)
        y = 430 - h
        box(x, y, w, h, SEA)
        box(x + 8, y - 9, w - 16, 9, SEA)
        box(x + w // 2 - 5, y - 28, 10, 28, "#ff7d55" if rnd.random() < .5 else SEA)
        for wy in range(y + 12, 420, 13):
            if rnd.random() < .78:
                cut = rnd.randint(0, 2) * 10
                box(x + 8, wy, w - 16 - cut, 4, "#ffd98a", round(rnd.uniform(.35, .95), 2))
        x += w + rnd.choice((0, 0, 5, 16))
    box(0, 430, 1200, 210, "url(#sea)")
    for _ in range(120):
        y = rnd.uniform(436, 636)
        near = rnd.random() < .6
        w = rnd.uniform(16, 90) * (y - 380) / 150
        mid = 870 + rnd.gauss(0, 120) if near else rnd.uniform(200, 1200)
        box(round(mid - w / 2), round(y), round(w), round(1 + (y - 430) / 60, 1), "#ffb45a" if near else "#3f9a9b", round(rnd.uniform(.25, .8), 2))
    # Tux.
    body = ("M870 62C752 62 700 156 700 262C700 330 712 384 684 428C628 470 588 552 572 640H1168C1152 552 1112 470 1056 428"
            "C1028 384 1040 330 1040 262C1040 156 988 62 870 62Z")
    path(body, INK)
    path(body, "url(#rim)")
    path("M870 206C848 146 738 152 734 262C731 346 790 398 870 404C950 398 1009 346 1006 262C1002 152 892 146 870 206Z", CREAM)
    path("M752 430Q870 500 988 430L1020 640H720Z", CREAM)
    # The holiday shirt, open at the front.
    left = "M690 424C630 470 588 552 572 640H826C800 560 770 490 748 424Z"
    half = [f'<path d="{left}" fill="{CORAL}"/>']
    for px, py, turn, size in ((664, 532, -24, .95), (716, 480, 35, .8), (742, 582, 10, 1), (632, 612, 40, .9), (690, 640, -50, .9), (800, 636, 40, .7)):
        half.append(f'<g transform="translate({px} {py}) rotate({turn}) scale({size})">')
        for angle in (-64, -32, 0, 32, 64):
            half.append(f'<path transform="rotate({angle})" d="M0 4C-9 -14 -8 -34 0 -50C8 -34 9 -14 0 4Z" fill="{CREAM if size > .85 else SUN}"/>')
        half.append("</g>")
    half.append('<path d="M700 408L752 420L782 520L728 498L712 526L668 446Z" fill="#d8432f"/>')
    out.extend(half)
    out.append('<g transform="matrix(-1 0 0 1 1740 0)">' + "".join(half) + "</g>")
    # Beak, then the aviators with the seafront in them.
    path("M806 344C834 392 906 392 934 344Z", "#d9791a")
    path("M870 280C908 284 950 318 958 340C926 356 898 362 870 363C842 362 814 356 782 340C790 318 832 284 870 280Z", SUN)
    path("M870 280C884 282 898 288 910 296C892 300 848 300 830 296C842 288 856 282 870 280Z", "#ffe08a")
    lens = "M734 224H848C858 224 862 232 860 246C854 300 828 326 794 324C754 321 730 280 728 240C728 229 730 224 734 224Z"
    glass = [f'<path d="{lens}" fill="url(#lens)"/>',
             f'<path d="M720 286V270H744V256H756V270H770V262H790V250H796V262H812V274H834V264H848V286H870V292H720Z" fill="{INK}" opacity=".85"/>',
             '<path d="M762 230H790L766 304Q752 292 744 274Z M800 230H809L784 315L776 311Z" fill="#fff" opacity=".2"/>',
             f'<path d="{lens}" fill="none" stroke="{INK}" stroke-width="9"/><path d="{lens}" fill="none" stroke="#ffd76b" stroke-width="3.5"/>',
             '<path d="M730 232L702 222" stroke="#ffd76b" stroke-width="5"/>']
    out.extend(glass)
    out.append('<g transform="matrix(-1 0 0 1 1740 0)">' + "".join(glass) + "</g>")
    out.append('<path d="M852 226H888M858 244Q870 238 882 244" stroke="#ffd76b" stroke-width="5" fill="none"/>')
    box(0, 0, 1200, 640, "url(#dark)")
    box(0, 0, 1200, 640, "url(#floor)")
    out.append("</svg>")
    return "".join(out).encode()
