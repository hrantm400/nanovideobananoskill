#!/usr/bin/env python3
"""Verify RGBA layer alpha channels across all scenes and generate QA overview sheets."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from common import load_project


def natural_layer_key(path: Path) -> tuple[int, str]:
    m = re.search(r"(\d+)", path.stem)
    return (int(m.group(1)) if m else 999, path.name.lower())


def make_checkerboard(w: int, h: int, cell: int = 12) -> Image.Image:
    y, x = np.indices((h, w))
    b = ((x // cell) + (y // cell)) % 2
    dark = np.array([20, 24, 36], dtype=np.uint8)
    light = np.array([34, 40, 56], dtype=np.uint8)
    return Image.fromarray(np.where(b[..., None] == 0, dark, light), mode="RGB").convert("RGBA")


def verify_scene(project_dir: Path, scene: dict[str, Any]) -> tuple[dict[str, Any], Image.Image]:
    sc_id = scene["id"]
    layers_dir = project_dir / "scenes" / sc_id / "layers"
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    configured = [layers_dir / item["file"] for item in scene.get("layers", []) if (layers_dir / item["file"]).is_file()]
    files = configured or sorted([p for p in layers_dir.iterdir() if p.is_file() and p.suffix.lower() in exts], key=natural_layer_key)
    if not files:
        raise FileNotFoundError(f"No layer files found in {layers_dir}")

    report = []
    imgs = []
    base_size = None
    for idx, f in enumerate(files):
        im = Image.open(f)
        arr = np.asarray(im)
        if base_size is None:
            base_size = im.size
        has_alpha = im.mode in ("RGBA", "LA")
        alpha0_pct = float((arr[..., -1] == 0).mean() * 100.0) if has_alpha else 0.0
        warn = None
        if idx > 0 and (not has_alpha or alpha0_pct < 1.0):
            warn = "Non-transparent midground/foreground layer! Re-extract with true RGBA alpha."
        report.append({"file": f.name, "size": list(im.size), "mode": im.mode, "alpha0_pct": round(alpha0_pct, 2), "warning": warn})
        rgba = im.convert("RGBA")
        if rgba.size != base_size:
            rgba = rgba.resize(base_size, Image.LANCZOS)
        imgs.append(rgba)

    comp = imgs[0].copy()
    for layer in imgs[1:]:
        comp = Image.alpha_composite(comp, layer)

    aspect = base_size[0] / base_size[1]
    ch = 420
    cw = max(200, int(round(ch * aspect)))
    pad, hdr = 16, 40
    panels = imgs + ([comp] if len(imgs) > 1 else [])
    row_img = Image.new("RGB", (pad + len(panels) * (cw + pad), pad + hdr + ch + pad), (12, 15, 24))
    draw = ImageDraw.Draw(row_img)
    chk = make_checkerboard(cw, ch, cell=12)

    for i, im in enumerate(panels):
        thumb = im.resize((cw, ch), Image.LANCZOS)
        is_comp = len(imgs) > 1 and i == len(imgs)
        shown = Image.alpha_composite(chk.copy(), thumb).convert("RGB") if (0 < i < len(imgs)) else thumb.convert("RGB")
        x, y = pad + i * (cw + pad), pad + hdr
        row_img.paste(shown, (x, y))
        draw.rectangle([x - 2, y - 2, x + cw + 1, y + ch + 1], outline=(245, 200, 75) if is_comp else (70, 84, 114), width=2)
        title = f"{sc_id} · Composite" if is_comp else f"{sc_id}/{files[i].stem} ({report[i]['mode']})"
        draw.text((x + 4, pad + 12), title, fill=(235, 242, 255))

    return {"scene_id": sc_id, "ok": all(r["warning"] is None for r in report), "layer_count": len(imgs), "base_size": list(base_size), "layers": report}, row_img


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify all scene RGBA layers and generate QA overview.")
    parser.add_argument("--project", required=True, help="Path to NanoVideoBanano project directory")
    parser.add_argument("--scene", default=None, help="Optional single scene ID")
    args = parser.parse_args()

    pdir, project = load_project(Path(args.project))
    qa_dir = pdir / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)

    scene_reports = []
    rows: list[Image.Image] = []
    for sc in project.get("scenes", []):
        if args.scene and sc["id"] != args.scene:
            continue
        rep, row_img = verify_scene(pdir, sc)
        row_img.save(qa_dir / f"{sc['id']}_layers.png")
        scene_reports.append(rep)
        rows.append(row_img)

    if not rows:
        raise SystemExit("No matching scenes found to verify.")

    max_w = max(r.width for r in rows)
    total_h = sum(r.height for r in rows)
    overview = Image.new("RGB", (max_w, total_h), (12, 15, 24))
    cy = 0
    for r in rows:
        overview.paste(r, (0, cy))
        cy += r.height
    overview_path = qa_dir / "qa_layers_overview.png"
    overview.save(overview_path)

    print(
        json.dumps(
            {
                "ok": all(r["ok"] for r in scene_reports),
                "qa_overview": str(overview_path),
                "scenes": scene_reports,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
