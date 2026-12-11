#!/usr/bin/env python3
"""Local CPU 2.5D depth-map estimator using Depth-Anything-V2-Small ONNX."""

from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

from common import load_project

CACHE_DIR = Path.home() / ".cache" / "nanovideobananoskill" / "models"
MODEL_URLS = [
    ("depth_anything_v2_small_q8.onnx", "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model_quantized.onnx"),
    ("depth_anything_v2_small.onnx", "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx"),
]


def ensure_depth_model() -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for fname, _ in MODEL_URLS:
        p = CACHE_DIR / fname
        if p.is_file() and p.stat().st_size > 1_000_000:
            return p

    last_err: Exception | None = None
    for fname, url in MODEL_URLS:
        dst = CACHE_DIR / fname
        tmp = CACHE_DIR / f"{fname}.part"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "NanoVideoBanano/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
                while chunk := resp.read(262144):
                    out.write(chunk)
            if tmp.stat().st_size > 1_000_000:
                tmp.replace(dst)
                return dst
            tmp.unlink(missing_ok=True)
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            last_err = exc
    raise RuntimeError(f"Failed downloading Depth-Anything-V2 ONNX model: {last_err}")


def _postprocess_depth(raw: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
    d = raw.astype(np.float32)
    p2, p98 = np.percentile(d, [2.0, 98.0])
    d = np.clip((d - p2) / max(1e-6, p98 - p2), 0.0, 1.0)
    up = cv2.resize(d, (out_w, out_h), interpolation=cv2.INTER_CUBIC)
    up_u8 = (np.clip(up, 0.0, 1.0) * 255.0).astype(np.uint8)
    smooth = cv2.bilateralFilter(up_u8, d=9, sigmaColor=28, sigmaSpace=28)
    k = max(5, (int(min(out_w, out_h) * 0.012) | 1))
    smooth = cv2.GaussianBlur(smooth, (k, k), sigmaX=k * 0.35)
    return smooth


def estimate_depth_onnx(rgb_img: Image.Image, session: Any) -> np.ndarray:
    orig_w, orig_h = rgb_img.size
    scale = 518.0 / max(orig_w, orig_h)
    tw = max(140, (int(round(orig_w * scale)) // 14) * 14)
    th = max(140, (int(round(orig_h * scale)) // 14) * 14)

    resized = rgb_img.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
    arr = np.asarray(resized, dtype=np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    arr = ((arr - mean) / std).transpose(2, 0, 1)[None, ...]

    input_name = session.get_inputs()[0].name
    out = session.run(None, {input_name: arr})[0]
    depth = np.squeeze(out)
    return _postprocess_depth(depth, orig_w, orig_h)


def estimate_depth_heuristic(rgb_img: Image.Image) -> np.ndarray:
    """Lightweight offline gradient + edge-saliency fallback when onnxruntime is unavailable."""
    orig_w, orig_h = rgb_img.size
    arr = np.asarray(rgb_img.convert("RGB"), dtype=np.float32) / 255.0
    y_grad = np.linspace(0.08, 0.92, orig_h, dtype=np.float32)[:, None] * np.ones((1, orig_w), dtype=np.float32)
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    edges = cv2.GaussianBlur(np.abs(cv2.Laplacian(gray, cv2.CV_32F)), (0, 0), sigmaX=18.0)
    edges = edges / max(1e-5, float(edges.max()))
    depth = np.clip(0.75 * y_grad + 0.25 * edges, 0.0, 1.0)
    return (depth * 255.0).astype(np.uint8)


def generate_project_depth_maps(
    project_dir: Path,
    project: dict[str, Any],
    scene_id: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    session = None
    backend = "heuristic"
    try:
        import onnxruntime as ort  # type: ignore

        model_path = ensure_depth_model()
        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        session = ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
        backend = "depth-anything-v2-small-onnx"
    except Exception as exc:
        backend = f"heuristic ({exc})"

    qa_dir = project_dir / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)
    results = []
    qa_rows: list[Image.Image] = []

    for sc in project.get("scenes", []):
        sid = sc["id"]
        if scene_id and sid != scene_id:
            continue
        layers = sc.get("layers", [])
        layers_dir = project_dir / "scenes" / sid / "layers"
        base_img_path = layers_dir / (layers[0]["file"] if layers else "L1.png")
        if not base_img_path.is_file():
            continue

        depth_path = project_dir / "scenes" / sid / "depth_map.png"
        src_im = Image.open(base_img_path).convert("RGB")
        if force or not depth_path.is_file():
            d_u8 = estimate_depth_onnx(src_im, session) if session is not None else estimate_depth_heuristic(src_im)
            Image.fromarray(d_u8, mode="L").save(depth_path)
        else:
            d_u8 = np.asarray(Image.open(depth_path).convert("L"))

        results.append({"scene_id": sid, "depth_map": str(depth_path), "size": list(src_im.size), "backend": backend})

        # Build side-by-side colorized QA row
        ch = 360
        cw = max(180, int(round(ch * (src_im.width / src_im.height))))
        thumb_src = src_im.resize((cw, ch), Image.Resampling.LANCZOS)
        cmap_bgr = cv2.applyColorMap(cv2.resize(d_u8, (cw, ch), interpolation=cv2.INTER_AREA), cv2.COLORMAP_INFERNO)
        thumb_depth = Image.fromarray(cv2.cvtColor(cmap_bgr, cv2.COLOR_BGR2RGB))

        row = Image.new("RGB", (cw * 2 + 36, ch + 46), (12, 15, 24))
        draw = ImageDraw.Draw(row)
        row.paste(thumb_src, (12, 36))
        row.paste(thumb_depth, (cw + 24, 36))
        draw.text((14, 12), f"{sid} · Source", fill=(235, 242, 255))
        draw.text((cw + 26, 12), f"{sid} · Depth ({backend.split()[0]})", fill=(255, 213, 79))
        qa_rows.append(row)

    qa_path = qa_dir / "qa_depth_maps.png"
    if qa_rows:
        w_max = max(r.width for r in qa_rows)
        h_sum = sum(r.height for r in qa_rows)
        sheet = Image.new("RGB", (w_max, h_sum), (12, 15, 24))
        cy = 0
        for r in qa_rows:
            sheet.paste(r, (0, cy))
            cy += r.height
        sheet.save(qa_path)

    return {"ok": True, "backend": backend, "qa_depth_maps": str(qa_path), "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate local 2.5D depth maps for NanoVideoBanano scenes.")
    parser.add_argument("--project", required=True, help="Path to project directory")
    parser.add_argument("--scene", default=None, help="Optional single scene ID")
    parser.add_argument("--force", action="store_true", help="Recompute depth maps even if cached")
    args = parser.parse_args()

    pdir, project = load_project(Path(args.project))
    res = generate_project_depth_maps(pdir, project, scene_id=args.scene, force=args.force)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
