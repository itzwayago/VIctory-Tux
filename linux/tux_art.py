"""Original vector artwork and icon paths for the Tux launcher."""
import math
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


def icon_svg(name, color):
    if name == "tux":
        shapes = """<path fill="#79efd1" d="M12 1C6 1 4 6 4 11L1 19L6 18L7 22H17L18 18L23 19L20 11C20 6 18 1 12 1Z"/>
        <path fill="#0c161b" d="M6 12C5 5 10 4 12 8C14 4 19 5 18 12L16 17L12 20L8 17Z"/>
        <circle cx="9" cy="10" r="1.2" fill="#eafff8"/><circle cx="15" cy="10" r="1.2" fill="#eafff8"/>
        <path d="M8 13L12 11.5L16 13L12 16Z" fill="#ffb57d"/>"""
    else:
        fill = color if name in ("play", "stop") else "none"
        shapes = f'<path d="{ICONS[name]}" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="{fill}"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">{shapes}</svg>'.encode()


def coastline():
    """A fixed sunset composition. All coordinates live in a 1040 by 300 view."""
    rnd = random.Random(305)
    out = ['''<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="300" viewBox="0 0 1040 300">
    <defs>
    <linearGradient id="sky" x2="0" y2="1">
      <stop stop-color="#4f4089"/><stop offset=".23" stop-color="#a463a7"/>
      <stop offset=".47" stop-color="#f38891"/><stop offset=".7" stop-color="#ffbf89"/><stop offset="1" stop-color="#f86792"/>
    </linearGradient>
    <radialGradient id="halo"><stop stop-color="#ffd882" stop-opacity=".85"/><stop offset="1" stop-color="#ff976b" stop-opacity="0"/></radialGradient>
    <linearGradient id="sea" x2="0" y2="1">
      <stop stop-color="#ea7791"/><stop offset=".38" stop-color="#9b609c"/><stop offset="1" stop-color="#2a345d"/>
    </linearGradient>
    <linearGradient id="veil"><stop stop-color="#121527" stop-opacity=".95"/><stop offset=".30" stop-color="#211b3c" stop-opacity=".77"/><stop offset=".55" stop-color="#382044" stop-opacity=".06"/><stop offset="1" stop-color="#2b1d44" stop-opacity=".03"/></linearGradient>
    <linearGradient id="sun" x2="0" y2="1"><stop stop-color="#fff3ba"/><stop offset="1" stop-color="#ffb063"/></linearGradient>
    </defs><rect width="1040" height="300" fill="url(#sky)"/>
    <ellipse cx="695" cy="156" rx="286" ry="226" fill="url(#halo)"/>
    <circle cx="695" cy="146" r="88" fill="url(#sun)"/>''']
    def path(d, color, opacity=1):
        out.append(f'<path d="{d}" fill="{color}" opacity="{opacity}"/>')

    def box(x, y, w, h, color, opacity=1):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}" opacity="{opacity}"/>')

    for y in range(110, 189, 10):
        half = math.sqrt(88**2 - (y-146)**2)
        box(695-half, y, 2*half, (y-89)/21, "#ff9d79", .8)
    for _ in range(30):
        x, y = rnd.randrange(360, 1050), rnd.randrange(18, 152)
        w = rnd.randint(28, 186)
        h = rnd.choice([1, 2, 4, 6])
        path(f"M{x} {y} l{w} -2 -{w//3} -1 -{w//6} -{h}Z", "#ffd2ae", .32)
    for x, y in ((574, 58), (605, 48), (596, 68), (794, 95)):
        path(f"M{x-9} {y-2}q7 -1 9 3q4 -6 11 -5q-7 1 -11 8q-4 -5 -9 -6", "#42254d")
    # Two depth planes, a varied roofline and reflected west-facing glass.
    for depth, color in enumerate(("#a75680", "#55396e")):
        x = 170
        while x < 1050:
            w = rnd.randint(8, 24) if not depth else rnd.randint(13, 30)
            h = rnd.randint(10, 52)
            if 592 < x < 770:
                h = rnd.randint(5, 20)
            elif 422 < x < 567 or 808 < x < 940:
                h += rnd.randint(14, 70)
            y = 201-h
            box(x, y, w, h, color)
            box(x+w-4, y, 4, h, "#eb848b", .55)
            if rnd.random() < .53:
                box(x+3, y-5, w-7, 6, color)
                box(x+4, y-rnd.randrange(7, 23), 1, 23, color)
            if depth:
                for wy in range(y+5, 195, 6):
                    for wx in range(x+2, x+w-5, 5):
                        if rnd.random() < .45:
                            box(wx, wy, 2.8, 1.4, rnd.choice(("#ffa990", "#b487ac", "#ef928c")), .74)
            x += w+1
    for x, y, w in [(398, 102, 29), (464, 61, 33), (514, 98, 21), (544, 126, 28), (834, 64, 28), (875, 101, 34)]:
        path(f"M{x} 201V{y+8}l{w-9} -8h9V201Z", "#35294f")
        box(x+w-6, y, 6, 201-y, "#754275")
        for j in range(y+12, 193, 5):
            box(x+3, j, w-12, 1.3, "#e78989" if rnd.random() < .36 else "#735179")
        box(x+w-2, y-12, 1, 17, "#332647")
        box(x+w-2, y-13, 1.6, 2, "#fff6b8")
    box(0, 199, 1040, 101, "url(#sea)")
    for _ in range(420):
        x, y = rnd.uniform(240, 1040), rnd.uniform(200, 300)
        warm = abs(x-695) < rnd.randint(14, 87)
        box(x, y, rnd.uniform(1, 32), rnd.uniform(.45, 1.8),
            rnd.choice(("#ffd99c", "#ffae85")) if warm else rnd.choice(("#544782", "#ef92a0", "#4d4977")), rnd.uniform(.26, .92))
    # A low causeway with an offset cable-stayed span.
    path("M180 199Q366 197 505 185T791 189L1040 196V204L780 195Q652 181 500 191T180 205Z", "#2c274c")
    for x in range(330, 960, 33):
        y = 190+int(abs(x-622)*.036)
        box(x, y-3, 5, max(3, 208-y), "#32284e")
        box(x-3, y+1, 11, 3, "#32284e")
    for x in (560, 622):
        path(f"M{x-3} 203L{x-1} 142H{x+1}L{x+4} 203Z", "#372747")
        for offset in range(9, 52, 9):
            for sign in (-1, 1):
                out.append(f'<path d="M{x} {142+(52-offset)*.56}L{x+offset*sign} {187 if x==560 else 185}" stroke="#413052" stroke-width=".92"/>')
    for x in range(370, 950, 17):
        y = 185+int(abs(x-622)*.036)
        box(x, y-5, .9, 7, "#392c50")
        box(x, y-6, 2, 1.4, "#ffe09b")
    path("M706 243L873 241L746 246L833 248L722 247Z", "#ffe4c1", .68)
    path("M664 236L722 238L713 244H677Z M682 236L696 229H707L713 238Z", "#282444")
    path("M687 235L697 230H704L708 236Z", "#ffa996")
    # Wind-bent palms. Each leaf has a curved spine and split leaflets.
    def palm(x, y, h, lean, color, size=1):
        out.append(f'<g transform="translate({x} {y}) scale({size})">')
        path(f"M-10 0 Q{lean*.18} {-h*.58} {lean-3} {-h}L{lean+4} {-h}Q{lean*.2+12} {-h*.58} 10 0Z", color)
        for i, angle in enumerate([-3.52,-3.18,-2.8,-2.42,-1.96,-1.47,-.98,-.55,-.24,.15,.65]):
            length=rnd.uniform(59,128)
            if i in (0,10): length*=.68
            bend = rnd.uniform(32,76)
            def point(t):
                return (lean+length*math.cos(angle)*t, -h+length*math.sin(angle)*t+bend*t*t)
            out.append(f'<path d="M{lean} {-h}q{math.cos(angle)*length*.5} {math.sin(angle)*length*.5} {math.cos(angle)*length} {math.sin(angle)*length+bend}" stroke="{color}" stroke-width="2.4" fill="none"/>')
            for n in range(22):
                t=n/23
                a,b=point(t)
                c,d=point(min(t+.105,1))
                ln=(1-t*.87)*rnd.uniform(12,30)
                for side in (-1,1):
                    dx=math.cos(angle)*ln*.63-side*math.sin(angle)*ln*.52
                    dy=ln*.74+side*math.cos(angle)*ln*.44
                    path(f"M{a:.1f} {b:.1f}q{dx*.74:.1f} {dy*.23:.1f} {dx:.1f} {dy:.1f}L{c:.1f} {d:.1f}Z",color)
        out.append('</g>')
    palm(1060, 282, 225, -65, "#272043", .73)
    palm(853, 277, 239, -54, "#1c1c37", .59)
    path("M0 254Q120 222 353 269Q380 275 395 278L389 281L425 283L408 287L466 296L503 300H0Z M699 300Q801 270 868 260Q953 241 1040 246V300Z", "#16172d")
    palm(949, 302, 241, -76, "#13152c", 1.02)
    palm(1048, 305, 242, -57, "#14162f", .90)
    for _ in range(90):
        x = rnd.randrange(794,1066)
        y = 290-(x-794)*.21
        path(f"M{x} {y+8}l{rnd.randrange(-25,20)} -{rnd.randrange(10,34)} 18 34Z", "#16172d")
    box(0,0,1040,300,"url(#veil)")
    out.append("</svg>")
    return "".join(out).encode()
