"""Medições de silhueta e apoio para revisão de animações."""
from collections import defaultdict

import numpy as np

from .motion import silhouette_foot
from .prompt_composer import ACTIONS


ACTION_IDS = {name: key for key, (name, _, _) in ACTIONS.items()} | {"Idle": "idle"}
GROUND_ACTIONS = {"idle", "walk", "attack", "crouch"}
JUMP_ACTIONS = {"jump", "double_jump", "jump_attack"}
STEADY_ACTIONS = {"idle", "walk"}
GUARD_ACTIONS = JUMP_ACTIONS | {"attack", "crouch", "land"}
STATIONARY_ACTIONS = {"idle", "crouch"}


def review(document, reference_frame=None):
    """Indica quadros a inspecionar. A silhueta e a base estimada variam com o gesto."""
    if reference_frame is not None and (type(reference_frame) is not int
                                        or not 0 <= reference_frame < len(document.state.frames)):
        raise ValueError("Quadro de referência inexistente.")

    rows, groups = [], defaultdict(list)
    for index, frame in enumerate(document.state.frames):
        effects = {i for i, layer in enumerate(frame.layers) if layer.name.startswith("Efeito · ")}
        body = document.composite(index, exclude_layers=effects)
        y = np.nonzero(body[..., 3])[0]
        foot = frame.anchors.get("apoio")
        confirmed = foot is not None
        if not confirmed and y.size:
            foot = silhouette_foot(body)
        rows.append({"frame": index, "clip": frame.clip, "direction": frame.direction,
                     "height_px": int(y.max() - y.min() + 1) if y.size else 0,
                     "area_px": int(y.size), "foot": foot,
                     "foot_source": "marked" if confirmed else "silhouette" if foot else None,
                     "grounded": confirmed, "issues": [] if y.size else [{"code": "empty_pose"}]})
        groups[ACTION_IDS.get(frame.clip), frame.direction, frame.clip].append(index)

    candidates = defaultdict(list)
    for (action, direction, _), indices in groups.items():
        if action in GROUND_ACTIONS:
            expected_contacts = indices
        elif action in JUMP_ACTIONS:
            expected_contacts = [indices[0], indices[-1]]
        elif action == "land":
            expected_contacts = [indices[-1]]
        else:
            expected_contacts = []
        for index in expected_contacts:
            rows[index]["grounded"] = True
        for index in indices:
            row = rows[index]
            if not row["foot"] or not row["area_px"]:
                continue
            if index == reference_frame:
                priority = 0
            elif row["foot_source"] == "marked":
                priority = 1
            elif action in ("still", "idle"):
                priority = 2 if action == "still" else 3
            elif row["grounded"]:
                priority = 4
            else:
                continue
            candidates[direction].append((priority, index))

    if reference_frame is not None and not rows[reference_frame]["area_px"]:
        raise ValueError("O quadro de referência está vazio.")
    references = {direction: rows[min(items)[1]] for direction, items in candidates.items()}
    ground_tolerance = max(1, round(document.height * .02))
    lateral_tolerance = max(1, round(document.width * .03))
    for (action, direction, _), indices in groups.items():
        reference = references.get(direction)
        for position, index in enumerate(indices):
            row = rows[index]
            if not row["area_px"]:
                continue
            if reference is not None and row["grounded"] and row["foot"] is not None:
                delta = row["foot"][1] - reference["foot"][1]
                if abs(delta) > ground_tolerance:
                    row["issues"].append({"code": "ground_offset", "dy": delta, "reference": reference["frame"]})
            first = rows[indices[0]]
            if action in STATIONARY_ACTIONS and first["foot"] and row["foot"]:
                delta = row["foot"][0] - first["foot"][0]
                if abs(delta) > lateral_tolerance:
                    row["issues"].append({"code": "support_shift", "dx": delta, "reference": first["frame"]})
            previous = rows[indices[position - 1]] if position else None
            in_guard = action in GUARD_ACTIONS and position in (0, len(indices) - 1) and row["grounded"]
            baseline = reference if action in STEADY_ACTIONS or in_guard else None
            comparisons = (baseline, previous) if baseline is not previous else (baseline,)
            for comparison in comparisons:
                if not comparison or not comparison["area_px"]:
                    continue
                height_delta = row["height_px"] - comparison["height_px"]
                area_delta = row["area_px"] - comparison["area_px"]
                if (abs(height_delta) >= max(2, round(comparison["height_px"] * .08))
                        and abs(area_delta) >= max(6, round(comparison["area_px"] * .12))):
                    row["issues"].append({"code": "silhouette_change", "height_delta_px": height_delta,
                                          "area_delta_px": area_delta, "reference": comparison["frame"]})
                    break

    return {"ground_tolerance_px": ground_tolerance, "lateral_tolerance_px": lateral_tolerance,
            "references": {direction: {"frame": row["frame"], "ground_y": row["foot"][1],
                                       "source": row["foot_source"]} for direction, row in references.items()},
            "review_frames": sum(bool(row["issues"]) for row in rows), "frames": rows}
