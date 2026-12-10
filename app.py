"""Chairs: ModelNet40 meshes beside IKEA furniture data.

Routes
    GET /                          the single page (Three.js viewer + D3 charts)
    GET /api/meshes                list of meshes with measured values and source links
    GET /api/meshes/<model_id>     real vertices and triangles for one mesh
    GET /api/furniture             cleaned furniture rows (?category=Chairs&dims=1)
    GET /api/categories            listing count and median price per category
    GET /api/datacard              dataset URL, license, units, cleaning steps
    GET /healthz                   simple check for the web host
"""
import csv
import json
import math
import os
from pathlib import Path
from statistics import median

from flask import Flask, abort, jsonify, render_template, request

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
MESH_DIR = DATA / "mesh_exports"

app = Flask(__name__)


def _num(value):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _bool(value):
    text = str(value).strip().lower()
    return True if text == "true" else False if text == "false" else None


def load_meshes():
    manifest = json.loads((MESH_DIR / "mesh_manifest.json").read_text())
    with open(MESH_DIR / "mesh_summary.csv", newline="") as fh:
        summary = {row["model_id"]: row for row in csv.DictReader(fh)}
    meshes = {}
    for entry in manifest:
        m = summary[entry["model_id"]]
        ex, ey, ez = (_num(m["extent_x"]), _num(m["extent_y"]), _num(m["extent_z"]))
        meshes[entry["model_id"]] = {
            "model_id": entry["model_id"],
            "category": entry["category"],
            "filename": entry["filename"],
            "source_url": entry["source_url"],
            "bytes": entry["bytes"],
            "geometry_file": entry["geometry"],
            "vertices": int(m["vertices"]),
            "triangles": int(m["triangles"]),
            "extent_x": ex, "extent_y": ey, "extent_z": ez,
            "surface_area": _num(m["surface_area"]),
            "watertight": _bool(m["watertight"]),
            # Assumes Z is up (ModelNet convention). Unit-free, so it is comparable to cm data.
            "height_to_footprint": round(ez / max(ex, ey), 4),
            "units": "model-coordinate units; physical scale not established",
        }
    return meshes


def load_furniture():
    rows = []
    with open(DATA / "furniture_clean.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.append({
                "item_id": r.get("item_id"),
                "name": r.get("name"),
                "category": r.get("category"),
                "price": _num(r.get("price")),
                "old_price": _num(r.get("old_price")),
                "on_sale": _bool(r.get("on_sale")),
                "sellable_online": _bool(r.get("sellable_online")),
                "designer": r.get("designer") or None,
                "short_description": r.get("short_description") or None,
                "width": _num(r.get("width")),
                "depth": _num(r.get("depth")),
                "height": _num(r.get("height")),
                "height_to_footprint": _num(r.get("height_to_footprint")),
                "link": r.get("link") or None,
            })
    return rows


MESHES = load_meshes()
FURNITURE = load_furniture()
DATACARD = json.loads((DATA / "data_card.json").read_text())


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/meshes")
def list_meshes():
    return jsonify(list(MESHES.values()))


@app.get("/api/meshes/<model_id>")
def mesh_geometry(model_id):
    if model_id not in MESHES:  # only serve files named in the manifest
        abort(404)
    path = MESH_DIR / MESHES[model_id]["geometry_file"]
    payload = json.loads(path.read_text())
    return jsonify(payload)


@app.get("/api/furniture")
def furniture():
    category = request.args.get("category")
    need_dims = request.args.get("dims") == "1"
    rows = FURNITURE
    if category and category != "All":
        rows = [r for r in rows if r["category"] == category]
    if need_dims:
        rows = [r for r in rows if r["height"] and (r["width"] or r["depth"])]
    return jsonify(rows)


@app.get("/api/categories")
def categories():
    groups = {}
    for r in FURNITURE:
        groups.setdefault(r["category"], []).append(r["price"])
    out = [
        {"category": c, "listings": len(p), "median_price": median(p), "min_price": min(p), "max_price": max(p)}
        for c, p in groups.items()
    ]
    out.sort(key=lambda d: d["median_price"], reverse=True)
    return jsonify(out)


@app.get("/api/datacard")
def datacard():
    return jsonify(DATACARD)


@app.get("/healthz")
def healthz():
    return {"ok": True, "meshes": len(MESHES), "furniture_rows": len(FURNITURE)}


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
