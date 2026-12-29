"""Angaben für den Stickzettel: Rahmen, Material und Garnfolge in Alltagssprache."""

import math
from itertools import pairwise
from typing import Any

from truestitch.plan import Plan, bounds
from truestitch.profiles import Profiles, machine, rules

_STABILIZER = {"cutaway": "Schneidvlies", "tearaway": "Reißvlies"}
_TOPPING = {"yes": "ja, wasserlöslich", "optional": "wenn der Stoff rau oder flauschig ist", "no": "nicht nötig"}
_THREAD = {"polyester_40wt": "Polyester, Stärke 40"}
_BOBBIN = {"90wt": "Stick-Unterfaden, Stärke 90"}


def describe(plan: Plan, profiles: Profiles) -> dict[str, Any]:
    speed = profiles.material["speed_spm"]
    return {
        "hoop": choose_hoop(plan),
        "minutes": max(1, round(plan.stitch_count() / speed)),  # ohne Garnwechsel und Schneiden
        "settings": supplies(profiles),
        "jumps": sum(a.command != "jump" and b.command == "jump" for a, b in pairwise(plan.stitches())),
        "colors": [{"color": block.color, "stitches": block.stitch_count()} for block in plan.blocks],
    }


def supplies(profiles: Profiles) -> list[list[str]]:
    """Was zum Sticken auf diesem Stoff bereitliegen und eingestellt sein muss."""
    material = profiles.material
    layers = material["stabilizer"]["layers"]
    return [
        ["Stoff", material["label"]],
        ["Vlies", f"{_STABILIZER[material['stabilizer']['type']]}, {layers} {'Lage' if layers == 1 else 'Lagen'}"],
        ["Folie obenauf", _TOPPING[material["topping"]]],
        ["Nadel", material["needle"]["size"]],
        ["Oberfaden", _THREAD[material["thread"]["type"]]],
        ["Unterfaden", _BOBBIN[material["bobbin_thread"]]],
        ["Höchsttempo", f"{material['speed_spm']} Stiche pro Minute"],
    ]


def choose_hoop(plan: Plan) -> dict[str, Any]:
    """Kleinster vorhandener Rahmen mit genug Abstand zum Rand, sonst der mit dem meisten Platz.

    ``field_mm`` ist das Stickfeld so, wie es um das Motiv liegt, also hochkant oder quer.
    """
    extent = bounds(plan.stitches())  # auch Sprünge müssen hinein
    width, height = extent.size
    # Ohne Randregel muss das Motiv nur hineinpassen.
    needed = rules()["warning"]["hoop_margin_min_mm"] or 0
    hoops = sorted((hoop["field_mm"] for hoop in machine()["hoops"] if hoop["available"]), key=math.prod)
    if not hoops:
        raise ValueError("Im Maschinenprofil ist kein Rahmen als vorhanden markiert (available: true).")
    fields = [field for long, short in hoops for field in ((long, short), (short, long))]

    def margin(field: tuple[float, float]) -> float:
        return min(field[0] - width, field[1] - height) / 2

    best = next((field for field in fields if margin(field) >= needed), None)
    field = best or max(fields, key=margin)
    return {
        "name": f"{max(field)} × {min(field)} mm",
        "field_mm": field,
        "center_mm": extent.center,
        "is_tight": best is None,
    }
