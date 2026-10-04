"""Deterministic SVG placeholder images for catalog products.

The Instacart dataset ships no photography, so each product gets a generated
tile instead: a department-tinted gradient, a simple glyph, and the product
name. Same product always renders the same image, and nothing is fetched over
the network or stored on disk.
"""

from html import escape

# Palette keyed by Instacart department_id. (base, accent) as hex.
_DEPARTMENT_COLORS: dict[int, tuple[str, str]] = {
    1: ("#38bdf8", "#0369a1"),   # frozen
    2: ("#a3a3a3", "#525252"),   # other
    3: ("#fbbf24", "#b45309"),   # bakery
    4: ("#4ade80", "#15803d"),   # produce
    5: ("#c084fc", "#6b21a8"),   # alcohol
    6: ("#fb7185", "#9f1239"),   # international
    7: ("#22d3ee", "#0e7490"),   # beverages
    8: ("#fdba74", "#c2410c"),   # pets
    9: ("#fcd34d", "#a16207"),   # dry goods pasta
    10: ("#d6d3d1", "#57534e"),  # bulk
    11: ("#f9a8d4", "#be185d"),  # personal care
    12: ("#f87171", "#b91c1c"),  # meat seafood
    13: ("#a8a29e", "#44403c"),  # pantry
    14: ("#fdba74", "#ea580c"),  # breakfast
    15: ("#94a3b8", "#334155"),  # canned goods
    16: ("#fef08a", "#ca8a04"),  # dairy eggs
    17: ("#67e8f9", "#155e75"),  # household
    18: ("#bae6fd", "#0284c7"),  # babies
    19: ("#fb923c", "#9a3412"),  # snacks
    20: ("#facc15", "#854d0e"),  # deli
    21: ("#cbd5e1", "#475569"),  # missing
}

_FALLBACK_COLORS = ("#cbd5e1", "#475569")

WIDTH = 400
HEIGHT = 300


def _initials(product_name: str) -> str:
    words = [w for w in product_name.split() if w[:1].isalnum()]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][:1] + words[1][:1]).upper()


def _wrap(product_name: str, width: int = 22, max_lines: int = 2) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in product_name.split():
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        if len(lines) == max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)

    if not lines:
        return [product_name[:width]]
    # Mark truncation when the name did not fit.
    if len(" ".join(lines)) < len(product_name):
        lines[-1] = lines[-1][: width - 1] + "\u2026"
    return lines


def render_product_svg(product_id: int, product_name: str, department_id: int | None) -> str:
    base, accent = _DEPARTMENT_COLORS.get(department_id or 0, _FALLBACK_COLORS)
    initials = escape(_initials(product_name))
    lines = _wrap(product_name)

    # Nudge the decorative circles per product so neighbouring tiles differ.
    offset_x = (product_id * 37) % 60 - 30
    offset_y = (product_id * 53) % 40 - 20

    label = "".join(
        f'<text x="{WIDTH // 2}" y="{232 + i * 22}" text-anchor="middle" '
        f'font-family="Inter, Segoe UI, system-ui, sans-serif" font-size="15" '
        f'font-weight="500" fill="#1f2937">{escape(line)}</text>'
        for i, line in enumerate(lines)
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-label="{escape(product_name)}">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{base}"/>'
        f'<stop offset="100%" stop-color="{accent}"/>'
        f"</linearGradient></defs>"
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#f8fafc"/>'
        f'<rect width="{WIDTH}" height="200" fill="url(#g)"/>'
        f'<circle cx="{90 + offset_x}" cy="{60 + offset_y}" r="70" fill="#ffffff" opacity="0.14"/>'
        f'<circle cx="{320 - offset_x}" cy="{170 - offset_y}" r="55" fill="#ffffff" opacity="0.10"/>'
        f'<circle cx="{WIDTH // 2}" cy="100" r="46" fill="#ffffff" opacity="0.88"/>'
        f'<text x="{WIDTH // 2}" y="116" text-anchor="middle" '
        f'font-family="Inter, Segoe UI, system-ui, sans-serif" font-size="36" '
        f'font-weight="700" fill="{accent}">{initials}</text>'
        f"{label}"
        f"</svg>"
    )
