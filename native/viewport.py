"""Native OpenGL arena with simulator-ground-truth diagnostic overlays."""
import math
import random

import numpy as np
import pyqtgraph.opengl as gl
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QMatrix4x4,
                           QPainter, QPen, QVector3D, QVector4D)
from PySide6.QtWidgets import QWidget

from .model import ACTIONS, LEVELS, SIZE


def rgba(hex_color, alpha=1):
    c = QColor(hex_color)
    return c.redF(), c.greenF(), c.blueF(), alpha


class Mesh:
    def __init__(self):
        self.triangles, self.colors = [], []

    def box(self, x, y, z, w, d, h, color):
        vertices = np.array([(x+sx*w/2, y+sy*d/2, z+sz*h/2)
                             for sz in (-1, 1) for sy in (-1, 1) for sx in (-1, 1)])
        faces = [(0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4),
                 (2, 6, 7), (2, 7, 3), (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5)]
        for face in faces:
            self.triangles.append(vertices[list(face)])
            self.colors.append(rgba(color))

    def ellipsoid(self, position, scale, color, rows=8, cols=12, angle=0):
        sphere = gl.MeshData.sphere(rows=rows, cols=cols)
        vertices = sphere.vertexes()*np.asarray(scale)
        if angle:
            c, s = math.cos(angle), math.sin(angle)
            vertices[:, :2] = vertices[:, :2] @ np.array([[c, s], [-s, c]])
        vertices += np.asarray(position)
        for face in sphere.faces():
            self.triangles.append(vertices[face])
            self.colors.append(rgba(color))

    def rod(self, a, b, radius, color):
        a, b = np.asarray(a), np.asarray(b)
        axis = b-a
        axis = axis/np.linalg.norm(axis)
        u = np.cross(axis, [0, 0, 1] if abs(axis[2]) < .9 else [0, 1, 0])
        u = u/np.linalg.norm(u)
        v = np.cross(axis, u)
        ring = [radius*(u*math.cos(t)+v*math.sin(t)) for t in np.linspace(0, 2*math.pi, 7)]
        for r, s in zip(ring, ring[1:]):
            self.triangles.extend([[a+r, a+s, b+r], [a+s, b+s, b+r]])
            self.colors.extend([rgba(color)]*2)

    def item(self, opacity=1.):
        # Bake a fixed world-space key and ambient fill. pyqtgraph's built-in
        # headlight otherwise dims top faces to 20% when looking down.
        triangles = np.asarray(self.triangles, dtype=np.float32)
        colors = np.asarray(self.colors, dtype=np.float32)
        normals = np.cross(triangles[:, 1]-triangles[:, 0], triangles[:, 2]-triangles[:, 0])
        normals /= np.maximum(1e-8, np.linalg.norm(normals, axis=1, keepdims=True))
        light = .63 + .43*np.maximum(0, normals @ [-.48, -.35, .805])
        colors[:, :3] *= light[:, None]
        colors[:, 3] *= opacity
        # A non-indexed triangle mesh needs an RGBA value for every vertex.
        return gl.GLMeshItem(vertexes=triangles, vertexColors=np.repeat(colors[:, None, :], 3, axis=1), smooth=False,
                             computeNormals=False, drawEdges=False,
                             glOptions="translucent" if opacity < 1 else "opaque")


class TrackingLayer(QWidget):
    """Keep 2D annotations independent of the 3D depth and blend buffers."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setStyleSheet("background: transparent")
        self.setGeometry(view.rect())

    def paintEvent(self, event):
        if self.view.episode is None:
            return
        region = self.view.getViewport()
        self.view.projection = self.view.projectionMatrix(region, region) * self.view.viewMatrix()
        with QPainter(self) as painter:
            self.view.draw_overlay(painter)


class ArenaViewport(gl.GLViewWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("3D arena viewport")
        self.setMinimumSize(400, 245)
        self.setBackgroundColor("#0a111c")
        self.opts["fov"] = 24
        self.overlays = True
        self.sensor_rays = True
        self.show_trail = True
        self.camera_mode = "Orbit"
        self.episode = None
        self.static_items = []
        self.fps = 0
        self.zoom = 1.
        # Keep the air trails independent of the random choices used for learning.
        rng = random.Random(138)
        self.air_trails = [(rng.uniform(0, SIZE), rng.uniform(-6., 6.),
                            rng.uniform(.35, LEVELS-.35), rng.uniform(.7, 1.3))
                           for _ in range(60)]
        self.sim_time = 0.
        self.pose = np.zeros(5)
        self.frame_number = 0
        self.body, self.wings = self.make_fly()
        shadow = Mesh()
        shadow.ellipsoid((0, 0, 0), (.28, .4, .005), "#081422", 4, 20)
        self.shadow = shadow.item(.65)
        self.shadow.setDepthValue(1)
        for item in [self.body, *self.wings, self.shadow]:
            self.addItem(item)
        self.food_item = None
        self.layer = TrackingLayer(self)
        self.set_camera("Orbit")

    @staticmethod
    def make_fly():
        body = Mesh()
        body.ellipsoid((0, -.27, .38), (.19, .36, .17), "#e8ac63")
        for index in range(3):
            body.ellipsoid((0, -.23-index*.125, .38), (.197-index*.012, .04, .177-index*.012), "#382d40")
        body.ellipsoid((0, .04, .43), (.22, .25, .22), "#79664e")
        body.ellipsoid((0, .3, .46), (.23, .19, .20), "#d69e68")
        for side in (-1, 1):
            body.ellipsoid((side*.16, .37, .49), (.145, .15, .16), "#f65649")
            body.ellipsoid((side*.18, .43, .61), (.035, .035, .025), "#ffdbc1", 5, 6)
            body.rod((side*.07, .42, .59), (side*.12, .59, .69), .015, "#e1bc8c")
            for leg in range(3):
                knee = (side*.33, -.30+leg*.31, .26)
                body.rod((side*.12, -.12+leg*.16, .35), knee, .023, "#c29473")
                body.rod(knee, (side*.44, -.44+leg*.46, .06), .014, "#d5ad85")
        wings = []
        for side in (-1, 1):
            wing = Mesh()
            wing.ellipsoid((side*.35, -.19, .57), (.18, .42, .024), "#d0edfa", 7, 16, side*.81)
            wing.rod((side*.1, .05, .6), (side*.57, -.42, .598), .012, "#779aac")
            wing.rod((side*.24, -.1, .599), (side*.52, -.16, .598), .009, "#779aac")
            wings.append(wing.item())
        return body.item(), wings

    def set_arena(self, arena):
        self.arena = arena
        for item in self.static_items:
            self.removeItem(item)
        self.static_items = []
        mesh = Mesh()
        mesh.box(0, 0, -.2, 13.3, 13.3, .35, "#233747")
        for side in (-1, 1):
            mesh.box(side*6.6, 0, .06, .12, 13.3, .2, "#7896ad")
            mesh.box(0, side*6.6, .06, 13.3, .12, .2, "#7896ad")
            for tick in range(-6, 7):
                mesh.box(side*6.6, tick, .166, .125, .06, .012, "#ddf7ff")
                mesh.box(tick, side*6.6, .166, .06, .125, .012, "#ddf7ff")
        self.columns = []
        for i, (x, z, height) in enumerate(arena.obstacles):
            wx, wy = x-6, 6-z
            levels = arena.blocks[x, z]
            mesh.box(wx+.11, wy+.09, -.009, .98, .93, .009, "#152333")
            column = Mesh()
            column.box(wx, wy, height/2, .79, .79, height, "#788fa6" if i % 2 else "#6c8199")
            for level in range(1, levels):
                column.box(wx, wy, level, .8, .8, .035, "#475e74")
            rim = "#ffb977" if levels == LEVELS else "#aabdd0"
            column.box(wx, wy, height+.015, .8, .8, .033, rim)
            column.box(wx, wy, height+.035, .65, .65, .012, "#899fb5")
            column.box(wx, wy, .12, .805, .805, .065, "#efb669")
            if levels == LEVELS:
                # The amber cap marks a wall that reaches the flight ceiling.
                column.box(wx, wy, height-.12, .81, .81, .11, rim)
                for side in (-1, 1):
                    column.rod((wx-.24, wy+.24*side, height+.06),
                               (wx+.24, wy-.24*side, height+.06), .035, rim)
            solid, ghost = column.item(), column.item(.13)
            ghost.setDepthValue(2)
            ghost.hide()
            self.static_items.extend((solid, ghost))
            self.columns.append((wx, wy, height, solid, ghost))
        self.static_items.append(mesh.item())
        lines = []
        for tick in np.arange(-6.5, 7, 1):
            lines.extend([(tick, -6.5, .002), (tick, 6.5, .002),
                          (-6.5, tick, .002), (6.5, tick, .002)])
        self.static_items.append(gl.GLLinePlotItem(pos=np.asarray(lines, dtype=np.float32),
            mode="lines", color=rgba("#7598ae", .32), width=1., glOptions="translucent"))
        for item in self.static_items:
            self.addItem(item)
        self.last_goal = None

    def set_camera(self, mode):
        self.camera_mode = mode
        self.zoom = 1.
        self.opts["center"] = QVector3D(0, -.77, 1.54)
        if mode == "Overhead":
            self.opts["center"] = QVector3D(0, 0, 0)
            self.setCameraPosition(elevation=90, azimuth=-90)
        elif mode == "Orbit":
            self.setCameraPosition(elevation=30, azimuth=-76)
        else:
            self.setCameraPosition(elevation=39, azimuth=-69)
        self.fit_camera()

    def fit_camera(self):
        aspect = self.width()/max(self.height(), 1)
        if self.camera_mode == "Follow":
            extent = max(7.5, aspect*5.7)
        elif self.camera_mode == "Overhead":
            extent = max(16.2, aspect*15.3)
        else:
            extent = max(19.2, aspect*12.7)
        self.setCameraPosition(distance=self.zoom*extent/(2*math.tan(math.radians(self.opts["fov"]*.5))))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "zoom"):
            self.fit_camera()
        if hasattr(self, "layer"):
            self.layer.setGeometry(self.rect())

    def wheelEvent(self, event):
        step = event.angleDelta().y() or event.pixelDelta().y()
        self.zoom = min(3., max(.25, self.zoom*math.exp(-max(-600, min(600, step))*.001)))
        self.fit_camera()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.set_camera(self.camera_mode)
        event.accept()

    def reveal_subjects(self, fly, food):
        # Fade just the pillars between a tracked subject and the camera.
        # The projection of each viewing ray onto the floor gives the nearest
        # point to a pillar axis and the ray's height above its footprint.
        eye = self.cameraPosition()
        for wx, wy, height, solid, ghost in self.columns:
            obscured = False
            for x, y, h in (fly, food):
                dx, dy = eye.x()-x, eye.y()-y
                t = ((wx-x)*dx+(wy-y)*dy) / max(dx*dx+dy*dy, 1.e-8)
                if 0 < t < 1 and h+t*(eye.z()-h) < height+.44:
                    if math.hypot(wx-x-t*dx, wy-y-t*dy) < .77:
                        obscured = True
                        break
            if ghost.visible() != obscured:
                solid.setVisible(not obscured)
                ghost.setVisible(obscured)

    def update_episode(self, episode, pose, time):
        self.episode = episode
        self.sim_time = time
        self.pose = np.asarray(pose)
        x, y, h, heading, pitch = pose
        matrix = QMatrix4x4()
        matrix.translate(x, y, h+.46)
        matrix.rotate(heading, 0, 0, 1)
        matrix.rotate(pitch, 1, 0, 0)
        matrix.scale(.86)
        matrix.translate(0, 0, -.43)
        self.body.setTransform(matrix)
        for i, wing in enumerate(self.wings):
            side = 1 if i else -1
            wm = QMatrix4x4(matrix)
            wm.translate(.1*side, 0, .59)
            wm.rotate((math.sin(time*38)*26-6)*side, 0, 1, 0)
            wm.translate(-.1*side, 0, -.59)
            wing.setTransform(wm)
        floor = self.arena.blocks.get((round(x+6), round(6-y)), 0)
        sm = QMatrix4x4()
        sm.translate(x, y, floor-.05 if floor else .015)
        sm.rotate(heading, 0, 0, 1)
        sm.scale(1-.12*(h-floor))
        self.shadow.setTransform(sm)
        fx, fz, fh = episode.food
        if self.last_goal != episode.food:
            if self.food_item is not None:
                self.removeItem(self.food_item)
            food = Mesh()
            food.ellipsoid((fx-6, 6-fz, fh+.38), (.31, .31, .27), "#5bffd0")
            food.ellipsoid((fx-6, 6-fz, .05), (.41, .41, .035), "#409f87")
            food.rod((fx-6, 6-fz, fh+.61), (fx-5.92, 6-fz, fh+.78), .03, "#a9f6b8")
            food.ellipsoid((fx-5.83, 6-fz, fh+.75), (.18, .07, .035), "#91f8b5")
            for i in range(fh*5):
                food.rod((fx-6, 6-fz, .13+i*.2), (fx-6, 6-fz, .23+i*.2), .02, "#64e8b3")
            self.food_item = food.item()
            self.addItem(self.food_item)
            self.last_goal = episode.food
        # The model decides a move before it finishes animating. Keep the
        # target visible until the fly actually arrives at the food.
        self.fed = episode.success and math.dist((x, y, h), (fx-6, 6-fz, fh)) < .24
        if self.food_item.visible() == self.fed:
            self.food_item.setVisible(not self.fed)
        if self.camera_mode == "Follow":
            self.opts["center"] = QVector3D(x, y, h+.34)
        self.reveal_subjects((x, y, h+.46), (fx-6, 6-fz, fh+.38))
        self.frame_number += 1
        self.layer.update()
        self.update()

    def project(self, x, y, z):
        p = self.projection.map(QVector4D(float(x), float(y), float(z), 1.))
        if p.w() <= 0:
            return None
        return QPointF((p.x()/p.w()+1)*self.width()/2, (1-p.y()/p.w())*self.height()/2)

    @staticmethod
    def brackets(painter, rect, tint, size, width):
        painter.setPen(QPen(tint, width))
        for side in (-1, 1):
            for end in (-1, 1):
                corner = QPointF(rect.left() if side > 0 else rect.right(),
                                 rect.top() if end > 0 else rect.bottom())
                painter.drawLine(corner, corner+QPointF(size*side, 0))
                painter.drawLine(corner, corner+QPointF(0, size*end))

    def draw_wind(self, painter):
        """Short, fading streaks projected from the same world as the fly."""
        strength = self.arena.wind
        if not strength:
            return
        _, dx, dz, _ = ACTIONS[self.arena.wind_direction]
        # Arena z increases southwards. The world camera uses positive y for north.
        dy = -dz
        count, speed, length = (34, 1.35, .68) if strength == 1 else (60, 2.4, .94)
        half = SIZE/2
        for offset, cross, height, scale in self.air_trails[:count]:
            along = (offset + self.sim_time*speed*scale) % SIZE - half
            x, y = dx*along-dy*cross, dy*along+dx*cross
            tail = min(length*scale, half+along)
            tx, ty = x-dx*tail, y-dy*tail
            # Suppress a streak while any part of it intersects a column.
            if any(self.arena.blocked(round(6+px), round(6-py), int(height))
                   for px, py in ((x, y), (tx, ty), ((x+tx)/2, (y+ty)/2))):
                continue
            a, b = self.project(tx, ty, height), self.project(x, y, height)
            if a is None or b is None or (b-a).manhattanLength() < 3:
                continue
            alpha = int((104 if strength == 1 else 140)*min(1., half-abs(along)))
            fade = QLinearGradient(a, b)
            fade.setColorAt(0., QColor(170, 212, 255, 0))
            fade.setColorAt(1., QColor(210, 235, 255, alpha))
            painter.setPen(QPen(QBrush(fade), 1.45))
            painter.drawLine(a, b)

    def draw_wind_label(self, painter, left):
        """The compass arrow rotates with the camera, including in Follow view."""
        direction, dx, dz, _ = ACTIONS[self.arena.wind_direction]
        strength = "Breeze" if self.arena.wind == 1 else "Strong wind"
        text = f"{strength} to the {direction.lower()}"
        gust = self.episode.gust and self.episode.actual_action == self.arena.wind_direction
        if gust:
            moved = self.episode.trail[-1] != self.episode.trail[-2]
            text += "  ·  Pushed" if moved else "  ·  Push blocked"
        color = QColor("#ffc781" if gust else "#b8dcff")
        center = QPointF(left+15, 19)
        painter.fillRect(QRectF(left, 9, 36+painter.fontMetrics().horizontalAdvance(text), 20),
                         QColor(10, 17, 28, 217))
        painter.setPen(color)
        painter.drawText(QPointF(left+29, 23), text)
        # Project a vector at the centre of the current view so the arrow still
        # tracks the compass when the fly is far from the centre of the arena.
        c = self.opts["center"]
        a = self.project(c.x(), c.y(), c.z())
        b = self.project(c.x()+dx, c.y()-dz, c.z())
        if a is None or b is None:
            return
        delta = b-a
        span = math.hypot(delta.x(), delta.y())
        if span < .1:
            return
        unit = delta/span
        normal = QPointF(-unit.y(), unit.x())
        tip = center+unit*7
        painter.setPen(QPen(color, 1.6))
        painter.drawLine(center-unit*7, tip)
        for side in (-1, 1):
            painter.drawLine(tip-unit*4+normal*(side*3.5), tip)

    def draw_navigation(self, painter):
        # Draw on the same screen-space layer as the tracking boxes, so even
        # thin lines are readable against the floor on high-DPI displays.
        x, y, h = self.pose[:3]
        if self.show_trail:
            path = [self.project(px-6, 6-pz, ph+.46) for px, pz, ph in self.episode.trail[:-1]]
            path.append(self.project(x, y, h+.46))
            painter.setPen(QPen(QColor(193, 159, 255, 190), 2.2))
            for start, end in zip(path, path[1:]):
                if start is not None and end is not None:
                    painter.drawLine(start, end)
        if self.sensor_rays:
            # Use the nearest cell while interpolating a move. Its side rays
            # meet the correct obstacle even before the fly reaches the centre.
            cx, cz, ch = round(6+x), round(6-y), round(h)
            ranges = self.arena.ranges(cx, cz, ch)
            origin = self.project(x, y, h+.5)
            for distance, (_, dx, dz, dh) in zip(ranges, ACTIONS):
                length = distance + dx*(cx-6-x) - dz*(6-cz-y) + dh*(ch-h)
                end = self.project(x+dx*length, y-dz*length, h+.5+dh*length)
                if origin is None or end is None:
                    continue
                delta = end-origin
                span = math.hypot(delta.x(), delta.y())
                if span < 3:
                    continue
                color = QColor("#ffb568" if distance == .5 else "#85edff" if dh else "#5fd7ec")
                painter.setPen(QPen(color, 1.5 if dh else 1.1, Qt.PenStyle.DashLine))
                painter.drawLine(origin+delta*min(.65, 10/span), end)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawEllipse(end, 2.3, 2.3)
            painter.setBrush(Qt.BrushStyle.NoBrush)

    def draw_altimeter(self, painter):
        x, top = 41., self.height()/2 - 45
        scale = 90/(LEVELS-1)
        floor = top+90
        painter.fillRect(QRectF(10, top-36, 55, 142), QColor(10, 17, 28, 198))
        painter.setPen(QColor("#91a9c2"))
        painter.drawText(QPointF(17, top-18), "Height")
        painter.drawLine(QPointF(x, top), QPointF(x, floor))
        for i in range(LEVELS):
            y = floor-i*scale
            painter.drawLine(QPointF(x-4, y), QPointF(x+4, y))
            painter.drawText(QPointF(22, y+4), str(i+1))
        target = floor-self.episode.food[2]*scale
        painter.fillRect(QRectF(x+7, target-1.5, 11, 3), QColor("#68f9c8"))
        painter.setPen(QPen(QColor("#c5afff"), 3))
        painter.setBrush(QColor("#c5afff"))
        painter.drawEllipse(QPointF(x, floor-self.pose[2]*scale), 3., 3.)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def draw_overlay(self, painter):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.draw_wind(painter)
        self.draw_navigation(painter)
        painter.setFont(QFont("Menlo", 11))
        def caption(x, y, text):
            painter.setPen(QColor("#afc3d9"))
            painter.fillRect(QRectF(x-6, y-14, painter.fontMetrics().horizontalAdvance(text)+12, 20),
                             QColor(10, 17, 28, 205))
            painter.drawText(x, y, text)

        arena_name = f"Arena {self.arena.seed}"
        caption(16, 23, arena_name)
        if self.arena.wind:
            self.draw_wind_label(painter, 30+painter.fontMetrics().horizontalAdvance(arena_name))
        if self.isWindow():
            # A detached viewport can also be rendered as a flight replay.
            e = self.episode
            caption(16, self.height()-14, f"Climbs {e.climbs}   Descents {e.descents}   Steps above obstacles {e.overflights}")
        else:
            caption(16, self.height()-14, f"{SIZE} × {SIZE} grid   ·   {LEVELS} levels")
            if self.width() >= 500:
                caption(self.width()-237, self.height()-14, "Drag to rotate  ·  Scroll to zoom")
        if self.overlays:
            for x, z, height in self.arena.obstacles:
                corners = [self.project(x-6+dx, 6-z+dy, h) for dx in (-.43, .43) for dy in (-.43, .43) for h in (.02, height+.08)]
                if any(p is None for p in corners):
                    continue
                left, right = min(p.x() for p in corners), max(p.x() for p in corners)
                top, bottom = min(p.y() for p in corners), max(p.y() for p in corners)
                dxz = abs(self.episode.x-x)+abs(self.episode.z-z)
                near = dxz == 1 and self.episode.h < height
                box = QRectF(left, top, right-left, bottom-top)
                self.brackets(painter, box, QColor("#ffc781") if near else QColor(151, 196, 221, 130), 5, 1.)
                if near and self.camera_mode == "Follow":
                    painter.drawText(QPointF(left, top-5), "Blocked")
            self.draw_altimeter(painter)
            fx, fz, fh = self.episode.food
            x, y, h = self.pose[:3]
            if self.fed:
                self.track(painter, x, y, h+.46, f"Food found  ·  Level {fh+1}", "#68f9c8", 1)
            else:
                self.track(painter, fx-6, 6-fz, fh+.38, f"Food  ·  Level {fh+1}", "#68f9c8", -1)
                self.track(painter, x, y, h+.46, f"Fly  ·  Level {round(h)+1}", "#c5afff", 1)

    def track(self, painter, x, y, altitude, text, tint, side):
        pos = self.project(x, y, altitude)
        if pos is None or not self.rect().contains(pos.toPoint()):
            return
        azimuth = math.radians(self.opts["azimuth"])
        edge = self.project(x-.65*math.sin(azimuth), y+.65*math.cos(azimuth), altitude)
        r = max(11, min(90, abs(edge.x()-pos.x()))) if edge else 12
        color = QColor(tint)
        self.brackets(painter, QRectF(pos.x()-r, pos.y()-r, r*2, r*2), color, 7, 1.6)
        start = pos+QPointF(side*r, -r)
        width = painter.fontMetrics().horizontalAdvance(text)+14
        top = max(32., min(self.height()-25., start.y()-28))
        left = max(4., min(self.width()-width-4, start.x()+13 if side > 0 else start.x()-width-13))
        painter.drawLine(start, QPointF(left if side > 0 else left+width, top+15))
        tag = QRectF(left, top, width, 19)
        painter.fillRect(tag, color)
        painter.setPen(QColor("#121b28"))
        painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)
