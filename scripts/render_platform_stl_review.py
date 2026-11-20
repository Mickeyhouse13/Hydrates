"""Render a supplied binary or ASCII STL as an evidence-labelled four-view review image.

This utility does not repair, reinterpret, or modify the mesh. It exists to
make an owner-supplied baseline visually reviewable before any interface CAD
is derived from it.
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import struct

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import PolyCollection
from matplotlib.patches import Patch
from mpl_toolkits.mplot3d.art3d import Poly3DCollection


def load_stl(path: pathlib.Path) -> np.ndarray:
    payload = path.read_bytes()
    if len(payload) < 84:
        raise ValueError(f"{path} is too small to be an STL")
    triangle_count = struct.unpack_from("<I", payload, 80)[0]
    expected_size = 84 + triangle_count * 50
    if len(payload) == expected_size:
        record_type = np.dtype(
            [("normal", "<f4", (3,)), ("vertices", "<f4", (3, 3)), ("attribute", "<u2")]
        )
        records = np.frombuffer(payload, dtype=record_type, count=triangle_count, offset=84)
        return records["vertices"].astype(np.float64)

    try:
        text = payload.decode("ascii")
    except UnicodeDecodeError as error:
        raise ValueError(
            f"STL is neither size-consistent binary nor ASCII: {path}"
        ) from error
    vertices: list[list[float]] = []
    for line in text.splitlines():
        fields = line.strip().split()
        if fields and fields[0].lower() == "vertex" and len(fields) == 4:
            vertices.append([float(value) for value in fields[1:]])
    if not vertices or len(vertices) % 3:
        raise ValueError(f"ASCII STL has an invalid vertex count: {path}")
    return np.asarray(vertices, dtype=np.float64).reshape(-1, 3, 3)


def connected_face_components(faces: np.ndarray) -> np.ndarray:
    """Return a component label per face using exact shared STL vertices."""
    vertex_ids: dict[tuple[float, float, float], int] = {}
    parent: list[int] = []

    def vertex_id(vertex: np.ndarray) -> int:
        key = tuple(float(value) for value in vertex)
        if key not in vertex_ids:
            vertex_ids[key] = len(parent)
            parent.append(len(parent))
        return vertex_ids[key]

    def find(node: int) -> int:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(first: int, second: int) -> None:
        first_root = find(first)
        second_root = find(second)
        if first_root != second_root:
            parent[second_root] = first_root

    face_vertices: list[tuple[int, int, int]] = []
    for face in faces:
        ids = tuple(vertex_id(vertex) for vertex in face)
        face_vertices.append(ids)
        union(ids[0], ids[1])
        union(ids[1], ids[2])

    root_to_label: dict[int, int] = {}
    labels: list[int] = []
    for ids in face_vertices:
        root = find(ids[0])
        root_to_label.setdefault(root, len(root_to_label))
        labels.append(root_to_label[root])
    return np.asarray(labels, dtype=np.int32)


def set_3d_limits(ax, minimum: np.ndarray, maximum: np.ndarray) -> None:
    extent = maximum - minimum
    padding = np.maximum(extent * 0.06, 0.5)
    ax.set_xlim(minimum[0] - padding[0], maximum[0] + padding[0])
    ax.set_ylim(minimum[1] - padding[1], maximum[1] + padding[1])
    ax.set_zlim(minimum[2] - padding[2], maximum[2] + padding[2])
    ax.set_box_aspect(np.maximum(extent, 1.0))


def add_projection(
    ax,
    faces: np.ndarray,
    labels: np.ndarray,
    horizontal_axis: int,
    vertical_axis: int,
    depth_axis: int,
    colors: tuple[str, ...],
    title: str,
) -> None:
    centers = faces.mean(axis=1)
    order = np.argsort(centers[:, depth_axis])
    projected = faces[order][:, :, [horizontal_axis, vertical_axis]]
    facecolors = [colors[int(label) % len(colors)] for label in labels[order]]
    collection = PolyCollection(
        projected,
        facecolors=facecolors,
        edgecolors="#29384c",
        linewidths=0.12,
        alpha=0.96,
        rasterized=True,
    )
    ax.add_collection(collection)
    points = projected.reshape(-1, 2)
    minimum = points.min(axis=0)
    maximum = points.max(axis=0)
    extent = maximum - minimum
    padding = np.maximum(extent * 0.06, 0.5)
    ax.set_xlim(minimum[0] - padding[0], maximum[0] + padding[0])
    ax.set_ylim(minimum[1] - padding[1], maximum[1] + padding[1])
    axis_names = ("X", "Y", "Z")
    ax.set_xlabel(f"{axis_names[horizontal_axis]} (mm)")
    ax.set_ylabel(f"{axis_names[vertical_axis]} (mm)")
    ax.set_aspect("equal", adjustable="box")
    ax.grid(True, linewidth=0.45, alpha=0.45)
    ax.set_axisbelow(True)
    ax.set_title(title, fontsize=12, fontweight="bold", pad=10)


def render(input_path: pathlib.Path, output_path: pathlib.Path) -> None:
    faces = load_stl(input_path)
    labels = connected_face_components(faces)
    minimum = faces.reshape(-1, 3).min(axis=0)
    maximum = faces.reshape(-1, 3).max(axis=0)
    extent = maximum - minimum
    digest = hashlib.sha256(input_path.read_bytes()).hexdigest().upper()

    colors = ("#d9a441", "#44a6a8", "#8c6dc2", "#d56b5d")
    figure = plt.figure(figsize=(15, 10), facecolor="#f5f7fa")
    figure.suptitle(
        f"{input_path.stem} — owner-supplied STL baseline (unchanged)",
        fontsize=19,
        fontweight="bold",
        color="#17263a",
        y=0.97,
    )

    iso_ax = figure.add_subplot(2, 2, 1, projection="3d", facecolor="#ffffff")
    for component in np.unique(labels):
        component_faces = faces[labels == component]
        collection = Poly3DCollection(
            component_faces,
            facecolor=colors[int(component) % len(colors)],
            edgecolor="#29384c",
            linewidth=0.12,
            alpha=0.96,
            rasterized=True,
        )
        iso_ax.add_collection3d(collection)
    set_3d_limits(iso_ax, minimum, maximum)
    iso_ax.view_init(elev=27, azim=-52)
    iso_ax.set_axis_off()
    iso_ax.set_title("Isometric", fontsize=12, fontweight="bold", pad=10)

    top_ax = figure.add_subplot(2, 2, 2, facecolor="#ffffff")
    add_projection(top_ax, faces, labels, 0, 1, 2, colors, "Top / view along −Z")
    front_ax = figure.add_subplot(2, 2, 3, facecolor="#ffffff")
    add_projection(front_ax, faces, labels, 0, 2, 1, colors, "Front / view along −Y")
    side_ax = figure.add_subplot(2, 2, 4, facecolor="#ffffff")
    add_projection(side_ax, faces, labels, 1, 2, 0, colors, "Side / view along −X")

    figure.legend(
        handles=[
            Patch(facecolor=colors[0], edgecolor="#29384c", label="main mesh component"),
            Patch(facecolor=colors[1], edgecolor="#29384c", label="separate mesh component"),
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, 0.935),
        ncol=2,
        frameon=False,
        fontsize=9,
    )

    figure.text(
        0.5,
        0.055,
        f"Digital mesh envelope: {extent[0]:.3f} × {extent[1]:.3f} × {extent[2]:.3f} mm   |   "
        f"{len(faces):,} triangles   |   {len(np.unique(labels))} connected components",
        ha="center",
        fontsize=11,
        color="#26364a",
    )
    figure.text(
        0.5,
        0.030,
        f"SHA-256 {digest}   |   Existing digital evidence only",
        ha="center",
        fontsize=8,
        family="monospace",
        color="#53657b",
    )
    figure.text(
        0.5,
        0.010,
        "NOT the revised design · mounting datums remain unmeasured · not fabrication-ready or pressure-authorized",
        ha="center",
        fontsize=10,
        fontweight="bold",
        color="#a13b2b",
    )
    figure.tight_layout(rect=(0.02, 0.075, 0.98, 0.91))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=180, facecolor=figure.get_facecolor())
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_stl", type=pathlib.Path)
    parser.add_argument("output_png", type=pathlib.Path)
    arguments = parser.parse_args()
    render(arguments.input_stl, arguments.output_png)


if __name__ == "__main__":
    main()
