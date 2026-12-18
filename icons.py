# -*- coding: utf-8 -*-
import os
from qgis.PyQt.QtGui import QPixmap, QPainter, QColor, QPen, QBrush, QIcon, QPolygonF, QFont
from qgis.PyQt.QtCore import Qt, QPointF, QRectF

def create_icon_pixmap(name, size=32):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)

    if name == "brush":
        # Freehand streaming brush
        p.setPen(QPen(QColor(27, 94, 32), 2))
        p.setBrush(QBrush(QColor(76, 175, 80)))
        p.drawEllipse(6, 12, 14, 14)
        p.setPen(QPen(QColor(121, 85, 72), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(16, 16, 28, 4)

    elif name == "polygon":
        # Linear polygon tool (QGIS style straight line boundaries)
        p.setPen(QPen(QColor(46, 125, 50), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QBrush(QColor(165, 214, 167, 180)))
        poly = QPolygonF([QPointF(6, 22), QPointF(10, 8), QPointF(24, 6), QPointF(26, 20), QPointF(16, 26)])
        p.drawPolygon(poly)
        p.setBrush(QBrush(QColor(27, 94, 32)))
        for pt in [QPointF(6, 22), QPointF(10, 8), QPointF(24, 6), QPointF(26, 20), QPointF(16, 26)]:
            p.drawEllipse(pt, 2, 2)

    elif name == "brush_segment":
        # Segment brush with thickness
        p.setPen(QPen(QColor(46, 125, 50), 2.5, Qt.DashLine, Qt.RoundCap))
        p.drawLine(6, 24, 16, 10)
        p.drawLine(16, 10, 26, 16)
        p.setPen(QPen(QColor(27, 94, 32), 1.5))
        p.setBrush(QBrush(QColor(129, 199, 132)))
        p.drawEllipse(4, 22, 5, 5)
        p.drawEllipse(14, 8, 5, 5)
        p.drawEllipse(24, 14, 5, 5)

    elif name == "eraser":
        p.setPen(QPen(QColor(60, 60, 60), 1.5))
        p.setBrush(QBrush(QColor(240, 98, 146)))
        poly = QPolygonF([QPointF(6, 20), QPointF(16, 6), QPointF(26, 13), QPointF(16, 27)])
        p.drawPolygon(poly)
        p.setBrush(QBrush(QColor(255, 255, 255)))
        poly_white = QPolygonF([QPointF(6, 20), QPointF(11, 13), QPointF(21, 20), QPointF(16, 27)])
        p.drawPolygon(poly_white)

    elif name == "undo":
        p.setPen(QPen(QColor(25, 118, 210), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawArc(6, 10, 20, 16, 0, 180 * 16)
        p.drawLine(6, 18, 6, 10)
        p.drawLine(6, 10, 14, 10)

    elif name == "redo":
        p.setPen(QPen(QColor(25, 118, 210), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawArc(6, 10, 20, 16, 0, -180 * 16)
        p.drawLine(26, 18, 26, 10)
        p.drawLine(26, 10, 18, 10)

    elif name == "undo_point":
        # Undo single vertex point
        p.setPen(QPen(QColor(230, 81, 0), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(8, 10, 16, 14, 0, 180 * 16)
        p.drawLine(8, 17, 8, 10)
        p.drawLine(8, 10, 14, 10)
        p.setBrush(QBrush(QColor(230, 81, 0)))
        p.drawEllipse(19, 18, 3, 3)

    elif name == "fill_hole":
        # Donut to solid fill icon
        p.setPen(QPen(QColor(56, 142, 60), 2))
        p.setBrush(QBrush(QColor(200, 230, 201)))
        p.drawEllipse(4, 4, 24, 24)
        p.setBrush(QBrush(QColor(76, 175, 80)))
        p.drawEllipse(10, 10, 12, 12)

    elif name == "table":
        p.setPen(QPen(QColor(40, 40, 40), 1.5))
        p.setBrush(QBrush(QColor(245, 245, 245)))
        p.drawRect(4, 5, 24, 22)
        p.setBrush(QBrush(QColor(56, 142, 60)))
        p.drawRect(4, 5, 24, 6)
        p.drawLine(4, 16, 28, 16)
        p.drawLine(4, 22, 28, 22)
        p.drawLine(12, 11, 12, 27)
        p.drawLine(20, 11, 20, 27)

    elif name == "new_layer":
        p.setPen(QPen(QColor(46, 125, 50), 1.5))
        p.setBrush(QBrush(QColor(200, 230, 201)))
        poly = QPolygonF([QPointF(4, 18), QPointF(14, 6), QPointF(26, 10), QPointF(22, 26), QPointF(8, 24)])
        p.drawPolygon(poly)
        p.setPen(QPen(QColor(27, 94, 32), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(22, 16, 22, 26)
        p.drawLine(17, 21, 27, 21)

    elif name == "export":
        p.setPen(QPen(QColor(67, 160, 71), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(16, 22, 16, 6)
        p.drawLine(10, 12, 16, 6)
        p.drawLine(22, 12, 16, 6)
        p.setPen(QPen(QColor(80, 80, 80), 2))
        p.drawLine(6, 24, 6, 28)
        p.drawLine(6, 28, 26, 28)
        p.drawLine(26, 28, 26, 24)

    elif name == "import":
        p.setPen(QPen(QColor(30, 136, 229), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(16, 6, 16, 22)
        p.drawLine(10, 16, 16, 22)
        p.drawLine(22, 16, 16, 22)
        p.setPen(QPen(QColor(80, 80, 80), 2))
        p.drawLine(6, 24, 6, 28)
        p.drawLine(6, 28, 26, 28)
        p.drawLine(26, 28, 26, 24)

    elif name == "zoom":
        p.setPen(QPen(QColor(50, 50, 50), 2))
        p.setBrush(QBrush(QColor(227, 242, 253)))
        p.drawEllipse(6, 6, 14, 14)
        p.setPen(QPen(QColor(50, 50, 50), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(17, 17, 26, 26)

    elif name == "delete":
        p.setPen(QPen(QColor(211, 47, 47), 2.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(8, 8, 24, 24)
        p.drawLine(24, 8, 8, 24)

    elif name == "logo":
        p.setPen(QPen(QColor(27, 94, 32), 1.5))
        p.setBrush(QBrush(QColor(76, 175, 80)))
        p.drawRoundedRect(10, 4, 12, 24, 3, 3)
        p.setPen(QPen(QColor(27, 94, 32), 2))
        p.drawLine(10, 12, 22, 12)
        p.drawLine(10, 20, 22, 20)
        p.setBrush(QBrush(QColor(129, 199, 132)))
        poly_leaf = QPolygonF([QPointF(22, 12), QPointF(30, 8), QPointF(26, 15)])
        p.drawPolygon(poly_leaf)
        poly_leaf2 = QPolygonF([QPointF(10, 20), QPointF(2, 16), QPointF(6, 23)])
        p.drawPolygon(poly_leaf2)

    elif name == "refresh":
        # Circular refresh / sync arrows
        pen = QPen(QColor(46, 125, 50), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.drawArc(6, 6, 20, 20, 35 * 16, 135 * 16)
        p.drawArc(6, 6, 20, 20, 215 * 16, 135 * 16)
        # Top-right arrowhead
        p.drawLine(24, 11, 25, 5)
        p.drawLine(24, 11, 18, 11)
        # Bottom-left arrowhead
        p.drawLine(8, 21, 7, 27)
        p.drawLine(8, 21, 14, 21)

    elif name == "collapse_panel":
        # Fold dock to right compact icon rail
        p.setPen(QPen(QColor(55, 71, 79), 1.8))
        p.setBrush(QBrush(QColor(236, 239, 241)))
        p.drawRoundedRect(3, 4, 26, 24, 3, 3)
        p.setBrush(QBrush(QColor(165, 214, 167)))
        p.drawRect(21, 4, 8, 24)
        p.setPen(QPen(QColor(27, 94, 32), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(7, 16, 17, 16)
        p.drawLine(13, 11, 18, 16)
        p.drawLine(13, 21, 18, 16)

    elif name == "expand_panel":
        # Unfold dock from compact icon rail to full panel
        p.setPen(QPen(QColor(27, 94, 32), 1.8))
        p.setBrush(QBrush(QColor(232, 245, 233)))
        p.drawRoundedRect(3, 4, 26, 24, 3, 3)
        p.setBrush(QBrush(QColor(76, 175, 80)))
        p.drawRect(22, 4, 7, 24)
        p.setPen(QPen(QColor(27, 94, 32), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(19, 16, 8, 16)
        p.drawLine(13, 11, 8, 16)
        p.drawLine(13, 21, 8, 16)

    elif name == "attributes":
        # Tag / form attributes icon for Section 3
        p.setPen(QPen(QColor(13, 71, 161), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QBrush(QColor(187, 222, 251)))
        poly = QPolygonF([QPointF(5, 6), QPointF(17, 6), QPointF(27, 16), QPointF(16, 27), QPointF(5, 16)])
        p.drawPolygon(poly)
        p.setBrush(QBrush(QColor(255, 255, 255)))
        p.drawEllipse(9, 9, 4, 4)
        p.drawLine(12, 16, 19, 16)
        p.drawLine(12, 20, 17, 20)

    elif name == "history_save":
        # Save diskette + history icon for Section 4
        p.setPen(QPen(QColor(38, 50, 56), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QBrush(QColor(144, 202, 249)))
        poly = QPolygonF([QPointF(5, 5), QPointF(22, 5), QPointF(27, 10), QPointF(27, 27), QPointF(5, 27)])
        p.drawPolygon(poly)
        p.setBrush(QBrush(QColor(255, 255, 255)))
        p.drawRect(9, 5, 11, 8)
        p.drawRect(8, 17, 16, 10)

    elif name == "select":
        # Highlighted yellow/green polygon + selection cursor arrow
        p.setPen(QPen(QColor(245, 127, 23), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QBrush(QColor(255, 241, 118, 220)))
        poly = QPolygonF([QPointF(4, 18), QPointF(9, 6), QPointF(24, 9), QPointF(21, 24), QPointF(9, 25)])
        p.drawPolygon(poly)
        # Selection pointer cursor on top-right
        p.setPen(QPen(QColor(33, 33, 33), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QBrush(QColor(255, 255, 255)))
        arrow = QPolygonF([
            QPointF(16, 14), QPointF(16, 28), QPointF(20, 24),
            QPointF(24, 29), QPointF(26, 27), QPointF(22, 22), QPointF(27, 22)
        ])
        p.drawPolygon(arrow)

    elif name == "pan":
        # Mano para navegar el mapa
        p.setPen(QPen(QColor(55, 71, 79), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QBrush(QColor(255, 224, 178)))
        p.drawRoundedRect(8, 14, 16, 13, 4, 4)
        for x, top in ((9, 6), (13, 4), (17, 4), (21, 6)):
            p.drawRoundedRect(x, top, 3, 12, 1.5, 1.5)
        p.drawRoundedRect(4, 14, 5, 3, 1.5, 1.5)

    p.end()
    return pm

def get_icon(name):
    return QIcon(create_icon_pixmap(name))
