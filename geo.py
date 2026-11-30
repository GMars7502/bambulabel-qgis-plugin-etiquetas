# -*- coding: utf-8 -*-
"""
Transformaciones de coordenadas y operaciones geométricas.

Se dibuja en el CRS del mapa, se mide en un CRS métrico y se guarda en el CRS de la capa.
"""
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsGeometry,
    QgsPointXY,
    QgsProject,
    QgsUnitTypes,
)


def _transform(src, dst):
    return QgsCoordinateTransform(src, dst, QgsProject.instance())


def transform_geometry(geom, src, dst):
    """Devuelve una copia de la geometría transformada de src a dst."""
    result = QgsGeometry(geom)
    if src != dst:
        result.transform(_transform(src, dst))
    return result


def metric_crs(layer, geom):
    """CRS de la capa si está en metros; si no, la zona UTM de la geometría."""
    crs = layer.crs()
    if not crs.isGeographic() and crs.mapUnits() == QgsUnitTypes.DistanceMeters:
        return crs
    wgs84 = QgsCoordinateReferenceSystem("EPSG:4326")
    center = transform_geometry(geom, crs, wgs84).boundingBox().center()
    zone = min(max(int((center.x() + 180) // 6) + 1, 1), 60)
    base = 32600 if center.y() >= 0 else 32700
    return QgsCoordinateReferenceSystem(f"EPSG:{base + zone}")


def to_metric(layer, geom):
    """Geometría de la capa llevada a metros, para medir área y perímetro."""
    return transform_geometry(geom, layer.crs(), metric_crs(layer, geom))


def area_m2(layer, geom):
    return to_metric(layer, geom).area()


def fill_polygon_holes(geom):
    """Descarta los anillos interiores, dejando el polígono sólido."""
    if not geom or geom.isEmpty():
        return geom

    if geom.isMultipart():
        filled = [[poly[0]] for poly in geom.asMultiPolygon() if poly]
        if filled:
            return QgsGeometry.fromMultiPolygonXY(filled)
    else:
        poly = geom.asPolygon()
        if poly:
            return QgsGeometry.fromPolygonXY([poly[0]])

    return geom


def merge_geometries(original, stroke, fill_holes):
    """
    Une un trazo con un polígono existente. Con fill_holes se rellenan los huecos
    que forme la unión, pero se conservan los que el polígono ya tenía.
    """
    union = original.combine(stroke)
    if not fill_holes:
        return union

    previous_holes = fill_polygon_holes(original).difference(original)
    result = fill_polygon_holes(union)
    if previous_holes and not previous_holes.isEmpty():
        keep = previous_holes.difference(stroke)
        if keep and not keep.isEmpty():
            result = result.difference(keep)
    return result


def apply_smoothing(points, iterations=2, weight=0.25):
    """Filtro de media móvil para amortiguar el temblor de la mano."""
    if len(points) < 3 or iterations <= 0:
        return points

    smoothed = list(points)
    for _ in range(iterations):
        new_pts = [smoothed[0]]
        for i in range(1, len(smoothed) - 1):
            px = (1.0 - 2.0 * weight) * smoothed[i].x() + weight * (smoothed[i - 1].x() + smoothed[i + 1].x())
            py = (1.0 - 2.0 * weight) * smoothed[i].y() + weight * (smoothed[i - 1].y() + smoothed[i + 1].y())
            new_pts.append(QgsPointXY(px, py))
        new_pts.append(smoothed[-1])
        smoothed = new_pts

    return smoothed


def stroke_geometry(map_points, radius_m, smooth_level, map_crs, layer):
    """
    Polígono de un trazo de pincel, en el CRS de la capa.
    El radio se aplica en metros, sea cual sea el CRS del mapa o de la capa.
    """
    if not map_points:
        return None

    first = transform_geometry(QgsGeometry.fromPointXY(map_points[0]), map_crs, layer.crs())
    work_crs = metric_crs(layer, first)
    to_work = _transform(map_crs, work_crs)
    points = [to_work.transform(p) if map_crs != work_crs else p for p in map_points]

    if len(points) == 1:
        geom = QgsGeometry.fromPointXY(points[0]).buffer(radius_m, 8)
    else:
        line = QgsGeometry.fromPolylineXY(apply_smoothing(points, smooth_level))
        # Quita vértices redundantes antes del buffer, que es la operación cara.
        line = line.simplify(min(radius_m * 0.05, 0.10))
        geom = line.buffer(radius_m, 8)

    # Tolerancia del orden de un píxel de ortomosaico de dron.
    geom = geom.simplify(min(radius_m * 0.02, 0.03))
    return transform_geometry(geom, work_crs, layer.crs())
