"""Interactive capped layer cuts of the verified material mesh."""

from dataclasses import replace
from decimal import Decimal

import numpy as np
import pyvista as pv
from trimesh import Trimesh

from .geometry import build_mesh, prepare
from .packing import Packing


def layers(height: float, step: float) -> int:
    return int(Decimal(str(height)) // Decimal(str(step)))


class Viewer:
    """Changes to wall and target are applied together on Regenerate."""

    def __init__(self, packing: Packing, mesh: Trimesh, off_screen: bool = False):
        if packing.config.mode == "stones_solid":
            self.init_solid(packing, mesh, off_screen)
            return
        self.plot = pv.Plotter(off_screen=off_screen, window_size=(1100, 800))
        self.packing = packing
        self.pending = packing.config
        self.layer = layers(self.pending.box_z, self.pending.layer_height)
        self.install(mesh)
        self.plot.set_background("#203440")
        self.plot.add_axes()
        self.plot.add_text(
            "Orbit: left drag   Zoom: wheel", position="lower_left", font_size=10
        )
        if self.layer > 1:
            self.plot.add_slider_widget(
                self.cut,
                (1, self.layer),
                value=self.layer,
                title="Layer",
                pointa=(0.08, 0.84),
                pointb=(0.44, 0.84),
                fmt="%.0f",
                interaction_event="end",
            )
        self.plot.add_slider_widget(
            lambda v: self.stage("wall", v),
            (0.4, max(3.0, self.pending.wall)),
            value=self.pending.wall,
            title="Wall (mm)",
            pointa=(0.56, 0.84),
            pointb=(0.94, 0.84),
        )
        self.plot.add_slider_widget(
            lambda v: self.stage("target_fraction", v),
            (min(0.01, self.pending.target_fraction), 1),
            value=self.pending.target_fraction,
            title="Target stone fraction",
            pointa=(0.56, 0.72),
            pointb=(0.94, 0.72),
        )
        self.plot.add_checkbox_button_widget(
            lambda _: self.regenerate(), position=(20, 50), size=32
        )
        self.plot.add_text("Regenerate", position=(62, 54), font_size=12)
        self.plot.add_checkbox_button_widget(
            lambda _: self.next_seed(), position=(20, 95), size=32
        )
        self.plot.add_text("Next seed + regenerate", position=(62, 99), font_size=12)
        self.cut(self.layer)
        self.plot.view_isometric()
        self.plot.reset_camera()

    def init_solid(self, p: Packing, mesh: Trimesh, off_screen: bool) -> None:
        self.plot = pv.Plotter(
            shape=(1, 2),
            col_weights=[0.32, 0.68],
            border=False,
            window_size=(1250, 900),
            off_screen=off_screen,
        )
        self.pending = p.config
        self.packing = p
        self.layer = layers(p.config.box_z, p.config.layer_height)
        self.hide_walls = self.highlight = False
        self.groups = None
        self.install(mesh)
        self.plot.subplot(0, 0)
        self.plot.set_background("#e5edf0", all_renderers=False)

        def slider(label, y, bounds, value, callback, fmt):
            self.plot.subplot(0, 0)
            self.plot.add_text(
                label,
                position=(0.10, y + 0.065),
                viewport=True,
                font_size=12,
                color="#142d38",
            )
            self.plot.add_slider_widget(
                callback,
                bounds,
                value=value,
                title="",
                fmt=fmt,
                color="#245469",
                pointa=(0.10, y),
                pointb=(0.88, y),
                interaction_event="end",
            )

        if self.layer > 1:
            slider("Layer", 0.89, (1, self.layer), self.layer, self.cut, "%.0f")
        for label, key, y, limits in [
            (
                "Target solid fraction",
                "target_solid_fraction",
                0.76,
                (min(0.01, p.config.target_solid_fraction), 1),
            ),
            (
                "Overlap max",
                "overlap_max",
                0.63,
                (p.config.overlap_mode, max(0.5, p.config.overlap_max)),
            ),
            ("Shape noise", "shape_noise", 0.50, (0, max(0.3, p.config.shape_noise))),
        ]:
            if limits[0] < limits[1]:
                slider(
                    label,
                    y,
                    limits,
                    getattr(p.config, key),
                    lambda v, k=key: self.stage(k, v),
                    "%.3f",
                )
        self.plot.subplot(0, 0)
        for n, (label, callback) in enumerate(
            [
                ("Enter seed", lambda _: self.edit_seed()),
                ("Regenerate", lambda _: self.regenerate()),
                ("Next seed + regenerate", lambda _: self.next_seed()),
                ("Color wall anchors", lambda v: self.toggle("highlight", v)),
                ("Hide walls", lambda v: self.toggle("hide_walls", v)),
            ]
        ):
            y = 345 - n * 55
            self.plot.add_checkbox_button_widget(callback, position=(24, y), size=24)
            self.plot.add_text(label, position=(60, y), font_size=11)
        self.plot.subplot(0, 1)
        self.plot.set_background("#d2dfe3", all_renderers=False)
        self.plot.add_axes(viewport=(0.80, 0, 1, 0.20))
        self.cut(self.layer)
        self.plot.view_isometric()
        self.plot.reset_camera()

    def edit_seed(self) -> None:
        from tkinter import Tk, simpledialog

        root = Tk()
        root.withdraw()
        try:
            seed = simpledialog.askinteger(
                "Seed",
                "Unsigned 32-bit seed",
                parent=root,
                initialvalue=self.pending.seed,
                minvalue=0,
                maxvalue=0xFFFFFFFF,
            )
            if seed is not None:
                self.stage("seed", seed)
                self.cut(self.layer)
        finally:
            root.destroy()

    def toggle(self, key: str, value: bool) -> None:
        setattr(self, key, value)
        self.groups = None
        self.cut(self.layer)

    def stage(self, key: str, value: float) -> None:
        self.pending = replace(self.pending, **{key: value})

    def install(self, mesh: Trimesh) -> None:
        self.surface = pv.PolyData.from_regular_faces(
            np.asarray(mesh.vertices), np.asarray(mesh.faces)
        )

    def next_seed(self) -> None:
        self.pending = replace(self.pending, seed=(self.pending.seed + 1) & 0xFFFFFFFF)
        self.regenerate()

    def regenerate(self) -> None:
        try:
            packing, boundary = prepare(self.pending)
            mesh = build_mesh(packing, boundary)
        except ValueError as exc:
            self.plot.add_text(
                str(exc), position="lower_right", name="error", font_size=10
            )
            return
        self.plot.remove_actor("error")
        self.install(mesh)
        self.packing = packing
        self.groups = None
        self.cut(self.layer)

    def cut(self, value: float) -> None:
        self.layer = int(round(value))
        p = self.packing
        z = self.layer * p.config.layer_height
        if p.config.mode == "stones_solid":
            self.cut_solid(z)
            return
        if z >= self.surface.bounds.z_max:
            clipped = self.surface
        elif z <= self.surface.bounds.z_min:
            clipped = None
        else:
            clipped = self.surface.clip_closed_surface(
                normal=(0, 0, -1), origin=(0, 0, z)
            )
        if clipped is not None and clipped.n_cells:
            self.plot.add_mesh(
                clipped, color="#f2bb84", name="part", reset_camera=False
            )
        else:
            self.plot.remove_actor("part", reset_camera=False)
        s = p.stats
        self.plot.add_text(
            f"Seed {p.config.seed}   Layer {self.layer}   Z {z:.2f} mm\n"
            f"{s['sphere_count']} stones   {s['achieved_fraction']:.1%} stone volume\n"
            f"Material {s['actual_material_fraction']:.1%}   {s['material_volume_mm3'] / 1000:.2f} cm³",
            name="stats",
            position="upper_left",
            font_size=11,
        )

    def cut_solid(self, z: float) -> None:
        from .solid_mesh import display_groups

        self.plot.subplot(0, 1)
        if not self.highlight and not self.hide_walls:
            groups = [(self.surface, "#f2bb84")]
        else:
            if self.groups is None:
                self.groups = [
                    (pv.PolyData.from_regular_faces(m.vertices, m.faces), color)
                    for m, color in display_groups(
                        self.packing, self.hide_walls, self.highlight
                    )
                ]
            groups = self.groups
        for i in range(2):
            name = ("part", "anchors")[i]
            if i >= len(groups) or z <= groups[i][0].bounds.z_min:
                self.plot.remove_actor(name, reset_camera=False)
                continue
            surface, color = groups[i]
            cut = (
                surface
                if z >= surface.bounds.z_max
                else surface.clip_closed_surface(normal=(0, 0, -1), origin=(0, 0, z))
            )
            if cut.n_cells:
                self.plot.add_mesh(cut, color=color, name=name, reset_camera=False)
            else:
                self.plot.remove_actor(name, reset_camera=False)
        s = self.packing.stats
        anchored = s["anchored_large_fraction"]
        lines = [
            f"Seed {s['seed']}  (input {self.pending.seed})   Layer {self.layer}   Z {z:.2f} mm",
            f"{s['sphere_count']} stones   {s['volume_cm3']:.2f} cm³   {s['triangles']:,} triangles",
            f"Solid {s['solid_fraction']:.2%} / target {s['target_solid_fraction']:.2%}   Pores {s['porosity']:.2%}",
            ("Target reached" if s["target_reached"] else "Below target"),
            f"Large anchors {format(anchored, '.1%') if anchored is not None else 'n/a'}   Supported {s['supported_percent']:.1f}%",
            f"{s['mesh_components']} body   {s['stones_removed']} stones removed",
            f"Overlap mean/max {s['mean_overlap_fraction']:.1%} / {s['max_overlap_fraction']:.1%}   Mean neck {s['mean_neck_diameter_mm']:.2f} mm",
            f"Rough permeability {s['rough_kozeny_carman_mm2']:.3g} mm² (non-overlapping sphere model)",
        ]
        self.plot.add_text(
            "\n".join(lines), name="stats", position="upper_left", font_size=10
        )
