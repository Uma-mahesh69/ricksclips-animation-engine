# Project-only 3D sets and frame-driven life for the McDonald's Short.
# This file is copied into blender/parts for the Colab render; locked renderer
# files remain untouched.

BASE_ANIMATE_SETS = animate_sets
SET_X = {"diner": 0, "office": 55, "lot": 110, "board": 165}
SETS = {}
SET_LOOK = {}


def _label(parent, body, loc, size, color="#fff4d6", rot=(0, 0, 0)):
    curve = bpy.data.curves.new("sign_text", "FONT")
    curve.body = body
    curve.size = size
    curve.extrude = 0.012
    curve.bevel_depth = 0.003
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    ob = bpy.data.objects.new("sign_text", curve)
    S.collection.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    ob.rotation_euler = rot
    ob.data.materials.append(mat_emit(color, 1.2))
    return ob


def _box(parent, name, size, loc, color, ink=0.01, rot=(0, 0, 0)):
    return obj(
        name,
        g_box(*size),
        mat_toon(color),
        loc,
        rot,
        parent,
        ink=ink,
    )


def _arch(parent, x, y, z, scale=1.0, color="#ffc72c"):
    points = []
    for i in range(25):
        t = i / 24
        points.append(
            (
                x + (t - 0.5) * 1.05 * scale,
                y + math.sin(math.pi * t) * 1.45 * scale,
                z,
            )
        )
    return obj(
        "golden_arch",
        g_tube(points, 0.09 * scale, 10),
        mat_emit(color, 1.6),
        parent=parent,
        ink=0.008,
        smooth=True,
    )


def _register_burger(parent, x, z):
    reg = grp("cash_register", (x, 0, z), parent=parent)
    _box(reg, "register_base", (0.72, 0.42, 0.48), (0, 0.42, 0), "#4b5c65", 0.012)
    _box(reg, "register_screen", (0.46, 0.28, 0.09), (0, 0.83, -0.02), "#202d37", 0.008)
    obj(
        "register_glow",
        g_plane(0.35, 0.18),
        mat_emit("#74d9e8", 1.7),
        (0, 0.84, 0.03),
        parent=reg,
        ink=0,
    )
    return reg


def _burger(parent, x, z, scale=1.0):
    bun = grp("burger", (x, 0, z), parent=parent)
    obj("bottom_bun", g_cyl(0.29 * scale, 0.29 * scale, 0.12 * scale, 20), mat_toon("#d8953c"), (0, 0.11 * scale, 0), parent=bun, ink=0.008)
    obj("patty", g_cyl(0.31 * scale, 0.31 * scale, 0.09 * scale, 20), mat_toon("#583324"), (0, 0.22 * scale, 0), parent=bun, ink=0.007)
    obj("cheese", g_cyl(0.34 * scale, 0.34 * scale, 0.035 * scale, 8), mat_toon("#f4c433"), (0, 0.285 * scale, 0), parent=bun, ink=0.004)
    obj("top_bun", g_sphere(0.32 * scale, 18, 12), mat_toon("#e6a84d"), (0, 0.39 * scale, 0), parent=bun, ink=0.008, smooth=True)
    return bun


def _set_group(name, x, sky, strength, energy, color):
    group = grp("set_" + name, (x, 0, 0))
    SETS[name] = group
    SET_LOOK[name] = (sky, strength, energy, color)
    return group


# The counter, grill, booths and open-front diner keep the characters readable
# while all background elements remain real 3D geometry.
DINER = _set_group("diner", 0, "#f2cdb0", 0.72, 2.1, (1.0, 0.84, 0.68))
room(DINER, 18, 14, 4.4, mat_toon("#f4e8d2"), mat_toon("#c5b39a"))
for ix in range(12):
    for iz in range(9):
        if (ix + iz) % 2 == 0:
            _box(DINER, "checker_tile", (1.45, 0.018, 1.45), (-8.0 + ix * 1.46, 0.018, -6.0 + iz * 1.48), "#e8d9bf", 0)
_box(DINER, "counter", (7.2, 0.18, 1.4), (-2.2, 1.0, -3.1), "#b33931")
_box(DINER, "counter_top", (7.5, 0.12, 1.55), (-2.2, 1.15, -3.1), "#e9c47a")
_box(DINER, "grill", (1.8, 0.22, 1.2), (-4.2, 0.45, -4.7), "#38424a")
_box(DINER, "grill_surface", (1.85, 0.08, 1.22), (-4.2, 0.61, -4.7), "#a5a9a7")
_register_burger(DINER, -0.2, -3.0)
_burger(DINER, -4.0, -4.2, 0.9)
_burger(DINER, -2.6, -4.2, 0.72)
for x in (2.6, 5.4):
    _box(DINER, "booth_seat", (2.2, 0.48, 0.72), (x, 0.62, -1.6), "#b9463d")
    _box(DINER, "booth_back", (2.2, 1.2, 0.24), (x, 1.1, -2.05), "#cf5348")
    _box(DINER, "table_top", (1.9, 0.1, 1.2), (x, 1.02, 0.2), "#e7d2ab")
    for dx in (-0.72, 0.72):
        _box(DINER, "table_leg", (0.08, 0.98, 0.08), (x + dx, 0.5, 0.2), "#4b3b33", 0.004)
for x in (-7.2, -3.2, 0.8, 4.8):
    _box(DINER, "window_frame", (0.12, 2.0, 0.18), (x, 2.3, 5.85), "#d64a3f", 0.008)
    _box(DINER, "window_glass", (2.5, 1.65, 0.06), (x + 1.25, 2.3, 5.86), "#8fc7d9", 0.002)
    _box(DINER, "window_sill", (2.7, 0.12, 0.2), (x + 1.25, 1.28, 5.85), "#f2e8d6", 0.006)
_box(DINER, "menu_board", (7.2, 1.3, 0.15), (-2.3, 3.2, -6.72), "#29303a", 0.014)
_label(DINER, "BURGERS  •  FRIES  •  SHAKES", (-2.3, 3.26, -6.61), 0.42, "#ffe6a3")
_arch(DINER, 6.0, 2.55, -6.55, 0.72)
for x in (-5.8, 0.0, 5.8):
    lamp(DINER, x, 3.85, -0.4, energy=95, col=(1.0, 0.78, 0.48), r=0.65)
DINER_CLOCK = grp("diner_clock", (6.2, 3.45, -6.55), parent=DINER)
obj("clock_face", g_cyl(0.34, 0.34, 0.06, 32), mat_toon("#f4e5c7"), (0, 0, 0), (P2, 0, 0), DINER_CLOCK, ink=0.006)
DINER_HAND = obj("clock_hand_a", g_box(0.035, 0.19, 0.025), mat_toon("#332720"), (0, 0.12, 0.06), parent=DINER_CLOCK, ink=0.002)
obj("clock_hand_b", g_box(0.21, 0.035, 0.025), mat_toon("#332720"), (0.09, 0, 0.06), parent=DINER_CLOCK, ink=0.002)


# A finance office with a map wall, tactile leases, ledgers and a moving
# location marker makes the business-model reveal a physical scene.
OFFICE = _set_group("office", 55, "#d6c6b5", 0.82, 1.8, (1.0, 0.88, 0.75))
room(OFFICE, 16, 13, 4.5, mat_toon("#d7c6a9"), mat_toon("#8f6748"))
desk(OFFICE, -1.2, -0.8, "#7b4e31", w=5.0, d=1.5, h=0.85)
shelf(OFFICE, -5.8, -5.0, rows=4, w=1.7)
shelf(OFFICE, 5.8, -5.0, rows=4, w=1.7)
_box(OFFICE, "map_frame", (8.2, 2.8, 0.16), (0, 2.6, -6.25), "#684c39")
_box(OFFICE, "map", (7.9, 2.5, 0.08), (0, 2.6, -6.13), "#e6d9bb", 0.004)
_label(OFFICE, "SITES  →  LEASES", (0, 3.35, -6.04), 0.36, "#43352e")
for i, x in enumerate((-2.8, -1.7, -0.6, 0.6, 1.8, 2.8)):
    _box(OFFICE, "map_road", (0.13, 0.035, 1.6), (x, 2.45, -6.03), "#bd8f59", 0)
    obj("map_pin", g_sphere(0.13, 12, 8), mat_emit("#ca3d32", 1.4), (x, 2.65 + (i % 2) * 0.38, -5.99), parent=OFFICE, ink=0.004, smooth=True)
PAPER = grp("lease_paper", (-1.2, 0.94, -0.7), parent=OFFICE)
_box(PAPER, "lease_sheet", (1.25, 0.035, 0.88), (0, 0, 0), "#f5eddb", 0.003)
for row in range(4):
    _box(PAPER, "lease_line", (0.78 - row * 0.06, 0.012, 0.025), (0, 0.025, -0.25 + row * 0.13), "#65605a", 0)
_label(PAPER, "LEASE", (0, 0.04, 0.25), 0.18, "#b82f31", rot=(-P2, 0, 0))
LEDGER = grp("ledger", (3.4, 0.1, -1.0), parent=OFFICE)
_box(LEDGER, "ledger_book", (1.1, 0.26, 0.8), (0, 0.55, 0), "#315b4a", 0.012)
_box(LEDGER, "ledger_pages", (1.04, 0.07, 0.73), (0, 0.72, 0), "#ede2ca", 0.004)
_label(LEDGER, "RENT", (0, 0.77, 0), 0.22, "#334337", rot=(-P2, 0, 0))
for x in (-5.5, 5.5):
    lamp(OFFICE, x, 4.0, -1.5, energy=70, col=(1.0, 0.86, 0.67), r=0.7)
OFFICE_CLOCK = grp("office_clock", (6.5, 3.55, -6.45), parent=OFFICE)
obj("office_clock_face", g_cyl(0.38, 0.38, 0.06, 32), mat_toon("#f1e4ce"), (0, 0, 0), (P2, 0, 0), OFFICE_CLOCK, ink=0.006)
OFFICE_HAND = obj("office_clock_hand", g_box(0.035, 0.23, 0.025), mat_toon("#332720"), (0, 0.12, 0.06), parent=OFFICE_CLOCK, ink=0.002)
FAN = grp("office_fan", (4.8, 1.6, -1.2), parent=OFFICE)
obj("fan_hub", g_sphere(0.12, 12, 8), mat_toon("#75818a"), parent=FAN, ink=0.004)
for angle in (0, 2.094, 4.188):
    obj("fan_blade", g_box(0.10, 0.52, 0.035), mat_toon("#72808a"), (0, 0.31, 0), (0, 0, angle), FAN, ink=0.004)


# The empty lot and its survey stakes show that the location is part of the
# business arrangement, not a still-image backdrop.
LOT = _set_group("lot", 110, "#a9c8d7", 0.65, 2.3, (1.0, 0.92, 0.8))
obj("lot_ground", g_plane(26, 24), mat_toon("#c5a77d"), (0, 0, 0), (-P2, 0, 0), LOT, ink=0)
_box(LOT, "road", (26, 0.06, 3.2), (0, 0.04, 8.2), "#545659", 0.004)
_box(LOT, "sidewalk", (26, 0.12, 1.5), (0, 0.06, 6.0), "#d6c7ae", 0.004)
for x in (-9.0, -6.0, -3.0, 0.0, 3.0, 6.0, 9.0):
    _box(LOT, "lot_boundary", (0.12, 0.8, 0.12), (x, 0.4, 0.2), "#e8ddc8", 0.006)
obj("survey_line", g_tube([(-9, 0.7, 0.2), (0, 0.7, 0.2), (9, 0.7, 0.2)], 0.025, 6), mat_toon("#c53b34"), parent=LOT, ink=0.002)
SITE_SIGN = grp("site_sign", (0, 0, -4.4), parent=LOT)
_box(SITE_SIGN, "site_sign_board", (2.2, 2.5, 0.18), (0, 2.7, 0), "#f0e2c4")
_label(SITE_SIGN, "CORNER", (0, 3.0, 0.13), 0.34, "#43342a")
_label(SITE_SIGN, "LEASED", (0, 2.48, 0.13), 0.27, "#b92e32")
for x in (-1.5, 1.5):
    _box(SITE_SIGN, "sign_post", (0.13, 1.6, 0.14), (x, 0.8, 0), "#68452e", 0.006)
LEASE_INVOICE = grp("lease_invoice", (0, 0.18, -3.4), parent=LOT)
_box(LEASE_INVOICE, "invoice_paper", (0.88, 0.035, 0.62), (0, 0, 0), "#f8f0df", 0.003)
_label(LEASE_INVOICE, "RENT", (0, 0.025, 0), 0.19, "#b82f31", rot=(-P2, 0, 0))
MENU_SIGN = grp("menu_sign", (2.8, 0, -3.3), parent=LOT)
_box(MENU_SIGN, "menu_card", (1.3, 0.08, 0.9), (0, 1.0, 0), "#f3e7d0", 0.006)
_label(MENU_SIGN, "MENU", (0, 1.05, 0.06), 0.24, "#ad302e", rot=(-P2, 0, 0))
_arch(LOT, 7.0, 2.6, -2.8, 1.35)
_box(LOT, "arch_plinth", (3.1, 0.4, 0.55), (7.0, 0.2, -2.8), "#bd3033")
for x in (-10.0, 10.0):
    _box(LOT, "lamp_post", (0.1, 3.5, 0.1), (x, 1.75, 4.2), "#444249", 0.006)
    obj("lot_lamp", g_sphere(0.18, 12, 8), mat_emit("#fff0bd", 1.5), (x, 3.55, 4.2), parent=LOT, ink=0, smooth=True)
for x in (-7.5, 7.5):
    _box(LOT, "distant_building", (3.2, 4.5, 2.2), (x, 2.25, -8.0), "#8996a0", 0.012)
    for row in range(3):
        for col in range(2):
            _box(LOT, "distant_window", (0.62, 0.56, 0.04), (x - 0.75 + col * 1.5, 1.1 + row * 1.0, -6.85), "#f2cc71", 0.002)
LOT_CAR = grp("lot_delivery_cart", (-9.0, 0.0, 3.5), parent=LOT)
_box(LOT_CAR, "cart_body", (1.4, 0.55, 0.7), (0, 0.6, 0), "#d8a444", 0.01)
_box(LOT_CAR, "cart_roof", (1.1, 0.1, 0.7), (0, 1.15, 0), "#f2eadc", 0.006)
for x in (-0.45, 0.45):
    obj("cart_wheel", g_torus(0.17, 0.055, 20, 6), mat_toon("#292528"), (x, 0.2, 0.38), (P2, 0, 0), LOT_CAR, ink=0.003, smooth=True)
FLAG = grp("lot_flag", (-4.2, 0.0, 0.4), parent=LOT)
obj("flag_pole", g_cyl(0.025, 0.035, 2.8, 8), mat_toon("#8c6846"), (0, 1.4, 0), parent=FLAG, ink=0.003)
obj("flag_cloth", g_box(0.85, 0.44, 0.055), mat_toon("#c8493c"), (0.43, 2.35, 0), parent=FLAG, ink=0.006)


# A custom, generic property board (not branded Monopoly assets) carries the
# voiceover's comparison with a physical 3D miniature, not a flat graphic.
BOARD = _set_group("board", 165, "#c8d0d5", 0.72, 1.7, (1.0, 0.9, 0.82))
obj("board_base", g_box(14, 0.45, 12), mat_toon("#43554b"), (0, 0.22, 0), parent=BOARD, ink=0.018)
_box(BOARD, "board_center", (7.0, 0.08, 5.5), (0, 0.49, 0), "#e5d7b7", 0.006)
for ix in range(5):
    for iz in range(4):
        color = ("#e5bd70", "#b8c5a3", "#d8a09a", "#9eb9c4")[(ix + iz) % 4]
        _box(BOARD, "property_tile", (1.15, 0.09, 1.05), (-2.8 + ix * 1.4, 0.58, -1.65 + iz * 1.1), color, 0.004)
        if (ix + iz) % 3 == 0:
            _box(BOARD, "mini_hotel", (0.42, 0.62, 0.42), (-2.8 + ix * 1.4, 0.93, -1.65 + iz * 1.1), "#bd3534", 0.008)
        elif (ix + iz) % 3 == 1:
            _box(BOARD, "mini_shop", (0.5, 0.42, 0.45), (-2.8 + ix * 1.4, 0.82, -1.65 + iz * 1.1), "#f1ece0", 0.007)
for x in (-5.7, 5.7):
    _box(BOARD, "board_rail", (0.35, 0.16, 10.2), (x, 0.52, 0), "#bf963d", 0.006)
_label(BOARD, "THE CORNER KEEPS EARNING", (0, 0.68, 4.9), 0.4, "#fff0bc", rot=(-P2, 0, 0))
TOKEN = grp("board_token", (-4.7, 0.68, -4.5), parent=BOARD)
obj("token_body", g_sphere(0.2, 14, 10), mat_emit("#f2c33b", 1.3), parent=TOKEN, ink=0.006, smooth=True)
obj("token_base", g_cyl(0.18, 0.18, 0.06, 16), mat_toon("#b98c35"), (0, -0.15, 0), parent=TOKEN, ink=0.004)


def _set_pool_visibility(pool, active):
    for entry in pool:
        entry["o"].hide_render = not active


def animate_sets(frame, setname):
    BASE_ANIMATE_SETS(frame, setname)

    # Reset reusable pools first: the same frame can be rendered twice when
    # the renderer creates a moving dissolve between two different sets.
    for pool in (COINS, BILLS, SMOKE, RINGS, AMB):
        _set_pool_visibility(pool, False)

    if setname == "diner":
        DINER_CLOCK.rotation_euler.z = math.sin(frame * 0.045) * 0.08
        DINER_HAND.rotation_euler.z = frame * 0.025
        for i, puff in enumerate(SMOKE[:4]):
            puff["o"].hide_render = False
            puff["o"].location = (-4.2 + i * 0.2, 1.05 + i * 0.32 + math.sin(frame * 0.11 + i) * 0.08, -4.7)
            puff["o"].scale = (0.12 + i * 0.025,) * 3
            set_alpha(puff["m"], max(0.08, 0.34 - i * 0.055))
        for i, spark in enumerate(AMB[:6]):
            spark["o"].hide_render = False
            spark["o"].location = (2.0 + math.sin(frame * 0.08 + i) * 2.2, 2.1 + math.cos(frame * 0.1 + i) * 0.7, -1.0 - i * 0.45)

    if setname == "office" and 430 <= frame <= 850:
        u = (frame - 430) / 420
        PAPER.location = (-1.2 + math.sin(u * math.pi) * 0.65, 0.94 + math.sin(u * math.pi) * 0.75, -0.7)
        PAPER.rotation_euler = (0.0, math.sin(u * math.pi) * 0.5, math.cos(u * math.pi) * 0.18)
        pin = OFFICE.children_recursive
        pins = [o for o in pin if o.name.startswith("map_pin")]
        if pins:
            pins[frame // 10 % len(pins)].location.y = 2.65 + (frame % 10) * 0.035
        for i, entry in enumerate(COINS[:12]):
            t = (frame - 430 - i * 5) / 62
            if 0 <= t <= 1:
                entry["o"].hide_render = False
                entry["o"].location = (-1.4 + t * 2.7, 1.0 + math.sin(t * math.pi) * 1.3, -0.2)
                entry["o"].rotation_euler = (math.pi / 2, t * math.pi * 2, 0)

    if setname == "office":
        FAN.rotation_euler.z = frame * 0.14
        OFFICE_CLOCK.rotation_euler.z = math.sin(frame * 0.035) * 0.07
        OFFICE_HAND.rotation_euler.z = frame * 0.02
        if not (430 <= frame <= 850):
            PAPER.location = (-1.2 + math.sin(frame * 0.035) * 0.16, 0.94, -0.7)

    if setname == "lot":
        sign_u = clamp(frame / 38.0)
        SITE_SIGN.location.y = -1.8 * (1.0 - sign_u) ** 2 * (1.0 + 2.0 * sign_u)
        if 16 <= frame <= 70:
            p = (frame - 16) / 54.0
            show(LEASE_INVOICE, True)
            LEASE_INVOICE.location = (-0.5 + p * 1.5, 0.35 + math.sin(p * math.pi) * 1.2, -3.4 + p * 1.0)
            LEASE_INVOICE.rotation_euler = (0.0, p * math.pi * 0.6, p * 0.3)
        elif frame >= 1320:
            p = clamp((frame - 1320) / 90.0)
            show(LEASE_INVOICE, True)
            LEASE_INVOICE.location = (-2.0 + p * 4.4, 0.12 + math.sin(p * math.pi) * 0.24, -3.5 + p * 0.4)
            LEASE_INVOICE.rotation_euler = (0.0, 0.0, math.sin(p * math.pi) * 0.08)
        else:
            show(LEASE_INVOICE, False)
        LOT_CAR.location.x = -9.0 + ((frame * 0.035) % 18)
        LOT_CAR.rotation_euler.y = math.pi if frame % 1028 > 514 else 0
        FLAG.rotation_euler.z = math.sin(frame * 0.11) * 0.18
        for i, entry in enumerate(COINS[:16]):
            t = ((frame - 650 - i * 3) % 96) / 96
            if frame >= 650 and 0 <= t <= 0.92:
                entry["o"].hide_render = False
                entry["o"].location = (-2.0 + t * 5.2, 0.55 + math.sin(t * math.pi) * 1.6, -0.8)
                entry["o"].rotation_euler = (math.pi / 2, t * math.pi * 3, 0)
        if frame > 1230:
            for entry in RINGS[:2]:
                entry["o"].hide_render = False
                pulse = 1.0 + ((frame % 30) / 30) * 1.5
                entry["o"].location = (7.0, 2.6, -2.75)
                entry["o"].rotation_euler = (0, 0, frame * 0.035)
                entry["o"].scale = (pulse,) * 3

    if setname == "board":
        TOKEN.location.x = -4.7 + ((frame * 0.045) % 9.4)
        TOKEN.location.y = 0.68 + abs(math.sin(frame * 0.06)) * 0.24
        TOKEN.rotation_euler.y = frame * 0.08
        for i, entry in enumerate(COINS[:20]):
            t = ((frame - 1050 - i * 2) % 75) / 75
            if frame >= 1050 and t < 0.9:
                entry["o"].hide_render = False
                entry["o"].location = (-4.6 + t * 9.2, 1.0 + math.sin(t * math.pi) * 1.2, -1.8 + (i % 4) * 1.1)
                entry["o"].rotation_euler = (math.pi / 2, t * math.pi * 2, 0)
        for i, entry in enumerate(BILLS[:6]):
            t = ((frame - 1100 - i * 8) % 90) / 90
            if frame >= 1100 and t < 0.8:
                entry["o"].hide_render = False
                entry["o"].location = (-3 + t * 6, 1.6 + math.sin(t * math.pi) * 1.2, 1.2)
                entry["o"].rotation_euler = (math.pi / 2, t * math.pi, t * 0.4)
