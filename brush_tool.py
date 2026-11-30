# -*- coding: utf-8 -*-
"""
Herramientas de etiquetado para QGIS:
1. Polígono lineal
2. Pincel por flujo (arrastre continuo)
3. Pincel por tramos con grosor
4. Borrador
5. Selección en el mapa
"""
from qgis.gui import QgsMapTool, QgsRubberBand
from qgis.core import (
    QgsWkbTypes,
    QgsGeometry,
    QgsFeature,
    QgsPointXY,
    QgsRectangle,
)
from qgis.PyQt.QtCore import Qt, pyqtSignal, QPoint
from qgis.PyQt.QtGui import QColor

from .geo import (
    apply_smoothing,
    area_m2,
    fill_polygon_holes,
    merge_geometries,
    stroke_geometry,
    transform_geometry,
)


def commit_label(dock, layer, geom, command_name):
    """
    Guarda una figura (geom en el CRS de la capa), fusionándola si corresponde.
    Devuelve True si la capa cambió.
    """
    if not geom or geom.isEmpty():
        return False

    target = None
    if dock.is_merge_enabled():
        for feat in layer.getFeatures(geom.boundingBox()):
            if feat.hasGeometry() and feat.geometry().intersects(geom):
                target = feat
                break

    final_geom = geom
    if target is not None:
        final_geom = merge_geometries(target.geometry(), geom, dock.is_fill_holes_enabled())
        if not final_geom or final_geom.isEmpty():
            return False

    accepted, attrs = dock.confirm_and_get_attributes(final_geom, merge_feature=target)
    if not accepted:
        return False

    layer.beginEditCommand(command_name)
    if target is not None:
        layer.changeGeometry(target.id(), final_geom)
        for name, value in attrs.items():
            idx = layer.fields().indexOf(name)
            if idx != -1:
                layer.changeAttributeValue(target.id(), idx, value)
    else:
        feat = QgsFeature(layer.fields())
        feat.setGeometry(final_geom)
        for name, value in attrs.items():
            idx = layer.fields().indexOf(name)
            if idx != -1:
                feat.setAttribute(idx, value)
        layer.addFeature(feat)

    layer.endEditCommand()
    layer.triggerRepaint()
    return True


class BambuBaseTool(QgsMapTool):
    """Manejo común de las bandas elásticas y de la capa activa."""

    def __init__(self, canvas, dock):
        super().__init__(canvas)
        self.canvas = canvas
        self.dock = dock
        self._bands = []
        self.setCursor(Qt.CrossCursor)

    def _new_band(self, geometry_type, fill, stroke, width):
        band = QgsRubberBand(self.canvas, geometry_type)
        band.setColor(fill)
        band.setStrokeColor(stroke)
        band.setWidth(width)
        self._bands.append(band)
        return band

    def _editable_layer(self):
        layer = self.dock.get_active_layer()
        if not layer or not layer.isValid():
            self.dock.show_message("Seleccione o cree una capa de polígonos primero.")
            return None
        if not layer.isEditable() and not layer.startEditing():
            self.dock.show_message("La capa no permite edición.")
            return None
        return layer

    def _map_crs(self):
        return self.canvas.mapSettings().destinationCrs()

    def dispose(self):
        """Quita las bandas del mapa al descargar el plugin."""
        for band in self._bands:
            self.canvas.scene().removeItem(band)
        self._bands = []


# =====================================================================
# 1. POLÍGONO LINEAL
# =====================================================================
class BambuLinearPolygonTool(BambuBaseTool):
    feature_added = pyqtSignal()
    point_count_changed = pyqtSignal(int)

    def __init__(self, canvas, dock):
        super().__init__(canvas, dock)
        self.points = []
        self.rubber_band = self._new_band(
            QgsWkbTypes.PolygonGeometry, QColor(46, 204, 113, 100), QColor(39, 174, 96, 255), 2
        )

    def activate(self):
        super().activate()
        self._clear()

    def deactivate(self):
        self._clear()
        super().deactivate()

    def _clear(self):
        self.points = []
        self.rubber_band.reset(QgsWkbTypes.PolygonGeometry)
        self.point_count_changed.emit(0)

    def _preview(self, cursor_point):
        geom = QgsGeometry.fromPolygonXY([self.points + [cursor_point]])
        if geom and not geom.isEmpty():
            self.rubber_band.setToGeometry(geom, None)

    def canvasMoveEvent(self, e):
        if self.points:
            self._preview(self.toMapCoordinates(e.pos()))

    def canvasPressEvent(self, e):
        if not self._editable_layer():
            return

        if e.button() == Qt.LeftButton:
            map_pt = self.toMapCoordinates(e.pos())
            self.points.append(map_pt)
            self.point_count_changed.emit(len(self.points))
            self._preview(map_pt)
        elif e.button() == Qt.RightButton and len(self.points) >= 3:
            self.commit_polygon()

    def canvasDoubleClickEvent(self, e):
        if len(self.points) >= 3:
            self.commit_polygon()

    def undo_last_point(self):
        """Retrocede el último clic colocado."""
        if not self.points:
            return
        self.points.pop()
        self.point_count_changed.emit(len(self.points))
        if self.points:
            self._preview(self.toMapCoordinates(self.canvas.mouseLastXY()))
        else:
            self.rubber_band.reset(QgsWkbTypes.PolygonGeometry)

    def keyPressEvent(self, e):
        key = e.key()
        if key in (Qt.Key_Return, Qt.Key_Enter) and len(self.points) >= 3:
            self.commit_polygon()
        elif key in (Qt.Key_Backspace, Qt.Key_Delete) or (key == Qt.Key_Z and e.modifiers() & Qt.ControlModifier):
            self.undo_last_point()
        elif key == Qt.Key_Escape:
            self._clear()
        else:
            return
        # Evita que el mapa aplique además su acción por defecto.
        e.ignore()

    def commit_polygon(self):
        layer = self.dock.get_active_layer()
        points = list(self.points)
        self._clear()
        if not layer or not layer.isEditable() or len(points) < 3:
            return

        if points[0] != points[-1]:
            points.append(points[0])
        geom = QgsGeometry.fromPolygonXY([points])

        # Una sola pasada de suavizado: cada nivel duplica los vértices.
        level = self.dock.get_smooth_level()
        if level > 0 and len(points) > 4:
            geom = geom.smooth(level, 0.25)

        geom = transform_geometry(geom, self._map_crs(), layer.crs())
        if not geom.isGeosValid():
            geom = geom.makeValid()
        if self.dock.is_fill_holes_enabled():
            geom = fill_polygon_holes(geom)

        if commit_label(self.dock, layer, geom, "Dibujar Polígono Lineal"):
            self.feature_added.emit()


# =====================================================================
# BASE DE LOS PINCELES
# =====================================================================
class BambuBrushBase(BambuBaseTool):
    """
    Mientras se traza, la vista previa es una línea gruesa: añadir un punto cuesta
    lo mismo al principio que al final. El polígono se calcula una vez, al soltar.
    """

    def __init__(self, canvas, dock, color):
        super().__init__(canvas, dock)
        fill = QColor(color)
        fill.setAlpha(30)
        edge = QColor(color)
        edge.setAlpha(180)
        trail = QColor(color)
        trail.setAlpha(110)
        self.trail_band = self._new_band(QgsWkbTypes.LineGeometry, trail, trail, 1)
        self.cursor_band = self._new_band(QgsWkbTypes.PolygonGeometry, fill, edge, 1)

    def activate(self):
        super().activate()
        self.cursor_band.reset(QgsWkbTypes.PolygonGeometry)
        self.cursor_band.show()

    def deactivate(self):
        self._clear_trail()
        self.cursor_band.reset(QgsWkbTypes.PolygonGeometry)
        super().deactivate()

    def _clear_trail(self):
        self.trail_band.reset(QgsWkbTypes.LineGeometry)

    def _radius_in_map_units(self, map_pt):
        layer = self.dock.get_active_layer()
        if not layer:
            return None
        circle = stroke_geometry([map_pt], self.dock.get_brush_radius(), 0, self._map_crs(), layer)
        return transform_geometry(circle, layer.crs(), self._map_crs())

    def _move_cursor(self, map_pt):
        circle = self._radius_in_map_units(map_pt)
        if circle:
            self.cursor_band.setToGeometry(circle, None)

    def _draw_trail(self, points):
        self._clear_trail()
        for point in points:
            self._extend_trail(point)

    def _extend_trail(self, point):
        circle = self._radius_in_map_units(point)
        if circle:
            width = circle.boundingBox().width() / self.canvas.mapUnitsPerPixel()
            self.trail_band.setWidth(max(int(round(width)), 1))
        self.trail_band.addPoint(QgsPointXY(point))
        if self.trail_band.numberOfVertices() == 1:
            # Un solo vértice no se dibuja: se duplica para que se vea.
            self.trail_band.addPoint(QgsPointXY(point))

    def _geometry_for(self, points, layer):
        return stroke_geometry(
            points,
            self.dock.get_brush_radius(),
            self.dock.get_smooth_level(),
            self._map_crs(),
            layer,
        )


class BambuDragBrush(BambuBrushBase):
    """Pincel que traza mientras se mantiene presionado el botón izquierdo."""

    def __init__(self, canvas, dock, color):
        super().__init__(canvas, dock, color)
        self.is_drawing = False
        self.raw_points = []

    def deactivate(self):
        self.is_drawing = False
        self.raw_points = []
        super().deactivate()

    def canvasPressEvent(self, e):
        if e.button() != Qt.LeftButton or not self._editable_layer():
            return
        map_pt = self.toMapCoordinates(e.pos())
        self.is_drawing = True
        self.raw_points = [map_pt]
        self._clear_trail()
        self._extend_trail(map_pt)

    def canvasMoveEvent(self, e):
        map_pt = self.toMapCoordinates(e.pos())
        self._move_cursor(map_pt)
        if not self.is_drawing:
            return
        # Registra un punto cada pocos píxeles, no en cada evento del ratón.
        if self.raw_points[-1].distance(map_pt) >= 3 * self.canvas.mapUnitsPerPixel():
            self.raw_points.append(map_pt)
            self._extend_trail(map_pt)

    def canvasReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self.is_drawing:
            return
        self.is_drawing = False
        self.raw_points.append(self.toMapCoordinates(e.pos()))
        points, self.raw_points = self.raw_points, []
        self._clear_trail()

        layer = self.dock.get_active_layer()
        if layer and layer.isEditable():
            self._apply(layer, self._geometry_for(points, layer))

    def _apply(self, layer, geom):
        raise NotImplementedError


# =====================================================================
# 2. PINCEL POR FLUJO
# =====================================================================
class BambuStreamingBrushTool(BambuDragBrush):
    feature_added = pyqtSignal()

    def __init__(self, canvas, dock):
        super().__init__(canvas, dock, QColor(46, 204, 113))

    def _apply(self, layer, geom):
        if geom and self.dock.is_fill_holes_enabled():
            geom = fill_polygon_holes(geom)
        if commit_label(self.dock, layer, geom, "Pintar etiqueta (Flujo)"):
            self.feature_added.emit()


# =====================================================================
# 3. PINCEL POR TRAMOS CON GROSOR
# =====================================================================
class BambuSegmentBrushTool(BambuBrushBase):
    feature_added = pyqtSignal()
    point_count_changed = pyqtSignal(int)

    def __init__(self, canvas, dock):
        super().__init__(canvas, dock, QColor(46, 204, 113))
        self.points = []

    def activate(self):
        super().activate()
        self._clear()

    def deactivate(self):
        self._clear()
        super().deactivate()

    def _clear(self):
        self.points = []
        self._clear_trail()
        self.point_count_changed.emit(0)

    def canvasMoveEvent(self, e):
        map_pt = self.toMapCoordinates(e.pos())
        self._move_cursor(map_pt)
        if self.points and self.trail_band.numberOfVertices() > 1:
            # Solo se mueve el extremo libre de la línea.
            self.trail_band.movePoint(QgsPointXY(map_pt))

    def canvasPressEvent(self, e):
        if not self._editable_layer():
            return

        if e.button() == Qt.LeftButton:
            self.points.append(self.toMapCoordinates(e.pos()))
            self.point_count_changed.emit(len(self.points))
            self._preview()
        elif e.button() == Qt.RightButton and self.points:
            self.commit_segments()

    def canvasDoubleClickEvent(self, e):
        if self.points:
            self.commit_segments()

    def _preview(self):
        if not self.points:
            self._clear_trail()
            return
        cursor = self.toMapCoordinates(self.canvas.mouseLastXY())
        self._draw_trail(apply_smoothing(self.points, self.dock.get_smooth_level()) + [cursor])

    def undo_last_point(self):
        """Retrocede el último punto del trazado."""
        if self.points:
            self.points.pop()
            self.point_count_changed.emit(len(self.points))
            self._preview()

    def keyPressEvent(self, e):
        key = e.key()
        if key in (Qt.Key_Return, Qt.Key_Enter) and self.points:
            self.commit_segments()
        elif key in (Qt.Key_Backspace, Qt.Key_Delete) or (key == Qt.Key_Z and e.modifiers() & Qt.ControlModifier):
            self.undo_last_point()
        elif key == Qt.Key_Escape:
            self._clear()
        else:
            return
        e.ignore()

    def commit_segments(self):
        layer = self.dock.get_active_layer()
        points = list(self.points)
        self._clear()
        if not layer or not layer.isEditable() or not points:
            return

        geom = self._geometry_for(points, layer)
        if geom and self.dock.is_fill_holes_enabled():
            geom = fill_polygon_holes(geom)
        if commit_label(self.dock, layer, geom, "Pintar etiqueta (Segmentos)"):
            self.feature_added.emit()


# =====================================================================
# 4. BORRADOR
# =====================================================================
class BambuEraserTool(BambuDragBrush):
    features_modified = pyqtSignal()

    def __init__(self, canvas, dock):
        super().__init__(canvas, dock, QColor(233, 30, 99))

    def _apply(self, layer, geom):
        if not geom or geom.isEmpty():
            return

        hits = [
            f for f in layer.getFeatures(geom.boundingBox())
            if f.hasGeometry() and f.geometry().intersects(geom)
        ]
        if not hits:
            return

        layer.beginEditCommand("Borrar trazo de etiqueta")
        for feat in hits:
            diff = feat.geometry().difference(geom)
            if diff.isEmpty() or area_m2(layer, diff) < 0.05:
                layer.deleteFeature(feat.id())
            else:
                self._save_remainder(layer, feat, diff)
        layer.endEditCommand()
        layer.triggerRepaint()
        self.features_modified.emit()

    def _save_remainder(self, layer, feat, diff):
        """
        Guarda lo que queda tras borrar. Si la etiqueta se parte y la capa solo admite
        polígonos simples (p. ej. GeoPackage), cada parte pasa a ser una etiqueta:
        de lo contrario al guardar se perderían todas menos una.
        """
        parts = [diff]
        single_only = (
            not QgsWkbTypes.isMultiType(layer.wkbType())
            and layer.storageType() != "ESRI Shapefile"
        )
        if single_only and diff.isMultipart():
            parts = sorted(diff.asGeometryCollection(), key=lambda g: g.area(), reverse=True)

        layer.changeGeometry(feat.id(), parts[0])
        self.dock.update_feature_attributes_after_edit(layer, feat.id(), parts[0])
        for part in parts[1:]:
            if area_m2(layer, part) >= 0.05:
                self.dock.add_split_part(layer, feat, part)


# =====================================================================
# 5. SELECCIÓN EN EL MAPA (sincronizada con la tabla)
# =====================================================================
class BambuSelectTool(BambuBaseTool):
    """Clic sobre una etiqueta para seleccionarla y ver sus datos en la tabla."""
    # object y no int: las etiquetas sin guardar tienen id negativo; None = nada.
    feature_selected = pyqtSignal(object)

    def __init__(self, canvas, dock):
        super().__init__(canvas, dock)
        self.setCursor(Qt.PointingHandCursor)

    def canvasPressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return

        layer = self.dock.get_active_layer()
        if not layer or not layer.isValid():
            self.dock.show_message("Seleccione una capa de etiquetas válida.")
            return

        layer_pt = self.toLayerCoordinates(layer, e.pos())
        pt_offset = self.toLayerCoordinates(layer, QPoint(e.pos().x() + 5, e.pos().y() + 5))
        dx = max(abs(pt_offset.x() - layer_pt.x()), 1e-9)
        dy = max(abs(pt_offset.y() - layer_pt.y()), 1e-9)

        search_rect = QgsRectangle(
            layer_pt.x() - dx,
            layer_pt.y() - dy,
            layer_pt.x() + dx,
            layer_pt.y() + dy,
        )
        click_geom = QgsGeometry.fromRect(search_rect)
        pt_geom = QgsGeometry.fromPointXY(layer_pt)

        exact_hits = []
        near_hits = []
        for feat in layer.getFeatures(search_rect):
            geom = feat.geometry()
            if not geom or geom.isEmpty():
                continue
            if geom.contains(pt_geom):
                exact_hits.append(feat)
            elif geom.intersects(click_geom):
                near_hits.append(feat)

        candidates = exact_hits or near_hits
        if candidates:
            # Con polígonos superpuestos se prioriza el de menor área.
            fid = min(candidates, key=lambda f: f.geometry().area()).id()
            layer.selectByIds([fid])
            self.feature_selected.emit(fid)
        else:
            layer.removeSelection()
            self.feature_selected.emit(None)
