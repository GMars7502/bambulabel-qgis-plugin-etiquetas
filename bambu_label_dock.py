# -*- coding: utf-8 -*-
"""
Panel de Control y Gestión de Etiquetas BambuLabel Studio para QGIS
Versión 1.2:
- Polígono Lineal Directo (Estilo QGIS)
- Pincel por Flujo y Tramos con Grosor
- Auto-Relleno de Huecos Interiores (Efecto Dona / Árbol)
- Deshacer punto individual (Ctrl+Z / Backspace)
- Esquema dinámico de atributos
"""
import os
import datetime
from qgis.PyQt.QtCore import Qt, QDate, QSize, QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QDockWidget,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QComboBox,
    QSlider,
    QDoubleSpinBox,
    QSpinBox,
    QCheckBox,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QFileDialog,
    QMessageBox,
    QToolButton,
    QAbstractItemView,
    QDialog,
    QScrollArea,
    QFrame,
    QSizePolicy
)
from qgis.PyQt.QtGui import QColor, QFont
from qgis.gui import QgsCollapsibleGroupBox, QgsMapToolPan
from qgis.core import (
    QgsProject,
    QgsVectorLayer,
    QgsRasterLayer,
    QgsField,
    QgsFields,
    QgsFeature,
    QgsGeometry,
    QgsFillSymbol,
    QgsSingleSymbolRenderer,
    QgsCoordinateReferenceSystem,
    QgsVectorFileWriter,
    QgsWkbTypes,
    QgsFeatureRequest,
    QgsUnitTypes,
    NULL,
    QgsVectorLayerUtils
)
from qgis.PyQt.QtCore import QVariant

from .geo import area_m2 as layer_area_m2, to_metric
from .icons import get_icon


# Herramientas del mapa: clave -> (nombre, icono, atributo del dock, ayuda)
TOOL_SPECS = {
    "polygon": ("Polígono lineal", "polygon", "linear_poly_tool",
                "bordes rectos clic a clic; clic derecho, doble clic o Enter para terminar."),
    "stream": ("Pincel flujo", "brush", "stream_tool",
               "pinta a mano alzada manteniendo presionado el ratón."),
    "segment": ("Tramos gruesos", "brush_segment", "segment_tool",
                "segmentos punto a punto con el grosor del pincel."),
    "eraser": ("Borrador", "eraser", "eraser_tool",
               "recorta las etiquetas pasando el pincel por encima."),
    "select": ("Selección", "select", "select_tool",
               "clic sobre una etiqueta para seleccionarla y ver sus datos."),
    "pan": ("Navegar", "pan", None, "mover y acercar el mapa."),
}
DRAW_TOOLS = ("polygon", "stream", "segment", "eraser")

# Ancho mínimo del panel desplegado: debajo de esto el contenido se desplaza, no se deforma.
MIN_PANEL_WIDTH = 230

AREA_FIELDS = ("superficie", "area", "area_m2", "area_ha")
SAVE_STYLE_IDLE = "font-weight: bold;"
SAVE_STYLE_PENDING = "font-weight: bold; background-color: #ffe0b2; color: #e65100;"


class WrapCheckBox(QWidget):
    """Casilla con texto que se ajusta en varias líneas, para no fijar un ancho mínimo."""
    toggled = pyqtSignal(bool)

    def __init__(self, text, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self._box = QCheckBox()
        self._label = QLabel(text)
        self._label.setWordWrap(True)
        self._label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._label.mousePressEvent = lambda event: self._box.toggle()
        self._box.toggled.connect(self.toggled)
        row.addWidget(self._box, 0, Qt.AlignTop)
        row.addWidget(self._label, 1)

    def isChecked(self):
        return self._box.isChecked()

    def setChecked(self, checked):
        self._box.setChecked(checked)

    def setToolTip(self, text):
        super().setToolTip(text)
        self._box.setToolTip(text)
        self._label.setToolTip(text)


class BambuConfirmLabelDialog(QDialog):
    """
    Ventana emergente que muestra la geometría recién dibujada,
    calcula id y Superficie, y permite al usuario verificar o escribir
    el nombre de la Imagen (u otros atributos) antes de dar Aceptar o Cancelar.
    """
    def __init__(self, parent, layer, geom, default_attrs, raster_names, is_merge=False):
        super().__init__(parent)
        self.setWindowTitle("Confirmar Nueva Etiqueta — BambuLabel")
        self.setMinimumWidth(460)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        self.layer = layer
        self.geom = geom
        self.default_attrs = default_attrs
        self.input_widgets = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        # 1. Resumen Geométrico
        grp_summary = QGroupBox("1. Información de la Geometría Digitalizada")
        l_sum = QGridLayout(grp_summary)
        l_sum.setContentsMargins(10, 10, 10, 10)
        l_sum.setSpacing(8)

        metric_geom = to_metric(layer, geom)
        area_m2 = round(metric_geom.area(), 2)
        perimeter_m = round(metric_geom.length(), 2)

        lbl_sup_title = QLabel("Superficie Calculada:")
        lbl_sup_title.setStyleSheet("font-weight: bold; color: #1b5e20;")
        lbl_sup_val = QLabel(f"<b>{area_m2:,.2f} m²</b> &nbsp;&nbsp;({area_m2 / 10000.0:.4f} ha)")
        lbl_sup_val.setStyleSheet("color: #1b5e20; font-size: 13px;")
        l_sum.addWidget(lbl_sup_title, 0, 0)
        l_sum.addWidget(lbl_sup_val, 0, 1)

        lbl_per_title = QLabel("Perímetro:")
        lbl_per_val = QLabel(f"{perimeter_m:,.2f} m")
        lbl_per_val.setStyleSheet("color: #444;")
        l_sum.addWidget(lbl_per_title, 1, 0)
        l_sum.addWidget(lbl_per_val, 1, 1)

        if is_merge:
            lbl_merge = QLabel("⚠️ <i>Se fusionará con un polígono existente. Se muestran sus datos.</i>")
            lbl_merge.setStyleSheet("color: #e65100; font-weight: bold;")
            l_sum.addWidget(lbl_merge, 2, 0, 1, 2)

        layout.addWidget(grp_summary)

        # 2. Atributos a Registrar
        grp_fields = QGroupBox("2. Atributos a Registrar en la Capa")
        f_layout = QGridLayout(grp_fields)
        f_layout.setContentsMargins(10, 10, 10, 10)
        f_layout.setSpacing(8)

        first_focus_widget = None
        row = 0

        for field in layer.fields():
            fname = field.name()
            fn_l = fname.lower()
            if fn_l == "fid":
                continue
            default_val = default_attrs.get(fname, "")

            lbl_f = QLabel(f"<b>{fname}:</b>")
            f_layout.addWidget(lbl_f, row, 0)

            if fn_l in ("imagen", "image"):
                combo_img = QComboBox()
                combo_img.setEditable(True)
                for r in raster_names:
                    combo_img.addItem(r)
                if default_val:
                    idx = combo_img.findText(str(default_val))
                    if idx != -1:
                        combo_img.setCurrentIndex(idx)
                    else:
                        combo_img.setEditText(str(default_val))
                combo_img.setToolTip("Nombre de la imagen TIFF asociada (puedes seleccionarlo o escribirlo libremente)")
                f_layout.addWidget(combo_img, row, 1)
                self.input_widgets[fname] = combo_img
                first_focus_widget = combo_img

            elif fn_l == "id":
                spin_id = QSpinBox()
                spin_id.setRange(0, 99999999)
                try:
                    spin_id.setValue(int(default_val) if default_val is not None else 1)
                except:
                    spin_id.setValue(1)
                f_layout.addWidget(spin_id, row, 1)
                self.input_widgets[fname] = spin_id
                if not first_focus_widget:
                    first_focus_widget = spin_id

            elif fn_l in ("superficie", "area", "area_m2"):
                spin_area = QDoubleSpinBox()
                spin_area.setRange(0.0, 99999999.0)
                spin_area.setDecimals(2)
                spin_area.setSuffix(" m²")
                try:
                    spin_area.setValue(float(default_val) if default_val is not None else area_m2)
                except:
                    spin_area.setValue(area_m2)
                f_layout.addWidget(spin_area, row, 1)
                self.input_widgets[fname] = spin_area

            elif fn_l == "area_ha":
                spin_ha = QDoubleSpinBox()
                spin_ha.setRange(0.0, 999999.0)
                spin_ha.setDecimals(4)
                spin_ha.setSuffix(" ha")
                try:
                    spin_ha.setValue(float(default_val) if default_val is not None else round(area_m2 / 10000.0, 4))
                except:
                    spin_ha.setValue(round(area_m2 / 10000.0, 4))
                f_layout.addWidget(spin_ha, row, 1)
                self.input_widgets[fname] = spin_ha

            else:
                txt = QLineEdit(str(default_val) if default_val is not None else "")
                f_layout.addWidget(txt, row, 1)
                self.input_widgets[fname] = txt
                if not first_focus_widget:
                    first_focus_widget = txt

            row += 1

        layout.addWidget(grp_fields)

        # 3. Botones Aceptar / Cancelar
        h_btn = QHBoxLayout()
        h_btn.addStretch(1)

        btn_cancel = QPushButton("❌ Cancelar (Esc)")
        btn_cancel.setStyleSheet("padding: 6px 14px; font-weight: bold;")
        btn_cancel.clicked.connect(self.reject)
        h_btn.addWidget(btn_cancel)

        btn_ok = QPushButton("✅ Aceptar y Cargar (Enter)")
        btn_ok.setDefault(True)
        btn_ok.setStyleSheet("padding: 6px 18px; font-weight: bold; background-color: #2ecc71; color: white;")
        btn_ok.clicked.connect(self.accept)
        h_btn.addWidget(btn_ok)

        layout.addLayout(h_btn)

        if first_focus_widget:
            first_focus_widget.setFocus()

    def get_attributes(self):
        res = {}
        for fname, widget in self.input_widgets.items():
            if isinstance(widget, QComboBox):
                res[fname] = widget.currentText().strip()
            elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
                res[fname] = widget.value()
            elif isinstance(widget, QLineEdit):
                res[fname] = widget.text().strip()
        return res


class BambuLabelDockWidget(QDockWidget):
    # Clave de la herramienta activa; vacía si no es una de las del plugin.
    tool_changed = pyqtSignal(str)

    def __init__(self, iface, parent=None):
        super().__init__("BambuLabel Studio — Etiquetado Rápido", parent)
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.linear_poly_tool = None
        self.stream_tool = None
        self.segment_tool = None
        self.eraser_tool = None
        self.select_tool = None

        self.custom_attr_inputs = {}
        self._is_panel_collapsed = False
        self._saved_expanded_width = 350
        self._saved_expanded_height = 600
        self._syncing_selection = False
        self._connected_layers = {}
        self._attr_layer_id = None
        self._display_fields = []

        # Agrupa varias peticiones de refresco seguidas en una sola.
        self._table_timer = QTimer(self)
        self._table_timer.setSingleShot(True)
        self._table_timer.setInterval(0)
        self._table_timer.timeout.connect(self.update_features_table)

        self.init_ui()
        self.refresh_layers_list()
        self.refresh_raster_list()

        self._project_connections = [
            (QgsProject.instance().layersAdded, self.refresh_layers_list),
            (QgsProject.instance().layersRemoved, self.refresh_layers_list),
            (QgsProject.instance().layersAdded, self.refresh_raster_list),
            (QgsProject.instance().layersRemoved, self.refresh_raster_list),
            (self.canvas.mapToolSet, self.on_map_tool_changed),
        ]
        for signal, slot in self._project_connections:
            signal.connect(slot)
        self.on_map_tool_changed(self.canvas.mapTool())

    def cleanup(self):
        """Desconecta las señales externas antes de destruir el panel."""
        self._table_timer.stop()
        connections = list(self._project_connections)
        for layer in self._connected_layers.values():
            connections.append((layer.editingStopped, self.schedule_table_refresh))
            connections.append((layer.selectionChanged, self.on_qgis_layer_selection_changed))
            connections.append((layer.layerModified, self.update_save_state))
            connections.append((layer.editingStarted, self.update_save_state))
            connections.append((layer.editingStopped, self.update_save_state))
        for signal, slot in connections:
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        self._project_connections = []
        self._connected_layers = {}

    def schedule_table_refresh(self, *args):
        self._table_timer.start()

    def set_tools(self, linear_poly_tool, stream_tool, segment_tool, eraser_tool, select_tool=None):
        self.linear_poly_tool = linear_poly_tool
        self.stream_tool = stream_tool
        self.segment_tool = segment_tool
        self.eraser_tool = eraser_tool
        self.select_tool = select_tool

        self.linear_poly_tool.feature_added.connect(self.schedule_table_refresh)
        self.linear_poly_tool.point_count_changed.connect(self.on_point_count_changed)

        self.stream_tool.feature_added.connect(self.schedule_table_refresh)

        self.segment_tool.feature_added.connect(self.schedule_table_refresh)
        self.segment_tool.point_count_changed.connect(self.on_point_count_changed)

        self.eraser_tool.features_modified.connect(self.schedule_table_refresh)

        if self.select_tool:
            self.select_tool.feature_selected.connect(self.on_map_feature_selected)

    def init_ui(self):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(8, 6, 8, 8)
        layout.setSpacing(8)

        # Barra superior con el botón de plegado
        h_top_bar = QHBoxLayout()
        h_top_bar.setContentsMargins(0, 0, 0, 2)
        lbl_brand = QLabel("🌿 <b>BambuLabel</b>")
        lbl_brand.setStyleSheet("color: #1b5e20; font-size: 11px;")
        h_top_bar.addWidget(lbl_brand)
        h_top_bar.addStretch(1)

        self.btn_collapse_panel = QToolButton()
        self.btn_collapse_panel.setIcon(get_icon("collapse_panel"))
        self.btn_collapse_panel.setIconSize(QSize(18, 18))
        self.btn_collapse_panel.setText(" Plegar")
        self.btn_collapse_panel.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_collapse_panel.setToolTip("Plegar el panel: queda solo la barra con las herramientas de dibujo")
        self.btn_collapse_panel.setStyleSheet(
            "QToolButton { background-color: #e8f5e9; color: #1b5e20; font-weight: bold; "
            "border: 1px solid #a5d6a7; border-radius: 4px; padding: 2px 8px; }"
            "QToolButton:hover { background-color: #c8e6c9; }"
        )
        self.btn_collapse_panel.clicked.connect(self.collapse_to_icon_bar)
        h_top_bar.addWidget(self.btn_collapse_panel)
        layout.addLayout(h_top_bar)

        # ==========================================
        # 1. CAPA DE ETIQUETAS
        # ==========================================
        grp_layer = QgsCollapsibleGroupBox("1. Capa de etiquetas")
        grp_layer.setCollapsed(True)
        self.grp_layer = grp_layer
        l_lay = QVBoxLayout(grp_layer)

        h_combo = QHBoxLayout()
        self.combo_layers = QComboBox()
        self.combo_layers.currentIndexChanged.connect(self.on_layer_selection_changed)
        h_combo.addWidget(self.combo_layers, 1)

        btn_refresh = QToolButton()
        btn_refresh.setIcon(get_icon("refresh"))
        btn_refresh.setToolTip("Refrescar capas disponibles")
        btn_refresh.clicked.connect(self.refresh_layers_list)
        h_combo.addWidget(btn_refresh)
        l_lay.addLayout(h_combo)

        h_layer_btns = QHBoxLayout()
        self.btn_new_layer = QPushButton(" Nueva capa")
        self.btn_new_layer.setIcon(get_icon("new_layer"))
        self.btn_new_layer.setToolTip("Crear una capa nueva de etiquetas (.shp o .gpkg)")
        self.btn_new_layer.setStyleSheet("font-weight: bold; background-color: #e8f5e9; color: #1b5e20;")
        self.btn_new_layer.clicked.connect(self.create_new_layer_dialog)
        h_layer_btns.addWidget(self.btn_new_layer)

        self.btn_load_layer = QPushButton(" Cargar")
        self.btn_load_layer.setIcon(get_icon("import"))
        self.btn_load_layer.setToolTip("Cargar una capa de etiquetas existente")
        self.btn_load_layer.clicked.connect(self.load_existing_layer)
        h_layer_btns.addWidget(self.btn_load_layer)
        l_lay.addLayout(h_layer_btns)

        self.chk_editing = WrapCheckBox("Modo edición (lápiz)")
        self.chk_editing.setToolTip("Activa o desactiva la edición de la capa, igual que el lápiz de QGIS")
        self.chk_editing.toggled.connect(self.toggle_layer_editing)
        l_lay.addWidget(self.chk_editing)

        layout.addWidget(grp_layer)

        # ==========================================
        # 2. HERRAMIENTAS
        # ==========================================
        grp_tools = QgsCollapsibleGroupBox("2. Herramientas")
        grp_tools.setCollapsed(False)
        self.grp_tools = grp_tools
        l_tools = QVBoxLayout(grp_tools)

        self.combo_tool = QComboBox()
        self._build_tool_combo()
        self.combo_tool.activated.connect(self.on_tool_combo_activated)
        l_tools.addWidget(self.combo_tool)

        # Selección y Navegar: botones directos junto a la lista de dibujo
        h_nav = QHBoxLayout()
        self._nav_buttons = {}
        for key in ("select", "pan"):
            name, icon_name, _attr, tip = TOOL_SPECS[key]
            btn = QPushButton(" " + name)
            btn.setIcon(get_icon(icon_name))
            btn.setCheckable(True)
            btn.setToolTip(tip)
            btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            btn.clicked.connect(lambda _checked=False, k=key: self._on_nav_clicked(k))
            h_nav.addWidget(btn)
            self._nav_buttons[key] = btn
        l_tools.addLayout(h_nav)

        self.btn_undo_point = QPushButton(" Deshacer clic")
        self.btn_undo_point.setIcon(get_icon("undo_point"))
        self.btn_undo_point.setToolTip("Elimina el último clic del trazado (Backspace / Ctrl+Z)")
        self.btn_undo_point.setEnabled(False)
        self.btn_undo_point.setStyleSheet("color: #e65100; font-weight: bold;")
        self.btn_undo_point.clicked.connect(self.undo_last_point_clicked)
        l_tools.addWidget(self.btn_undo_point)

        # Ajustes poco frecuentes, plegados por defecto
        grp_adv = QgsCollapsibleGroupBox("Configuración avanzada")
        grp_adv.setCollapsed(True)
        self.grp_advanced = grp_adv
        l_adv = QVBoxLayout(grp_adv)

        h_smooth = QHBoxLayout()
        self.lbl_smooth_desc = QLabel()
        self.lbl_smooth_desc.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        h_smooth.addWidget(self.lbl_smooth_desc, 1)
        self.spin_smooth = QSpinBox()
        self.spin_smooth.setRange(0, 4)
        self.spin_smooth.setValue(1)
        self.spin_smooth.setMaximumWidth(60)
        self.spin_smooth.setToolTip("0 = sin filtro. Más alto = curvas más suaves y menos temblor.")
        self.spin_smooth.valueChanged.connect(self.on_spin_smooth_changed)
        h_smooth.addWidget(self.spin_smooth)
        l_adv.addLayout(h_smooth)
        self.on_spin_smooth_changed(self.spin_smooth.value())

        h_rad = QHBoxLayout()
        lbl_rad = QLabel("Grosor / radio:")
        lbl_rad.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        h_rad.addWidget(lbl_rad, 1)
        self.spin_radius = QDoubleSpinBox()
        self.spin_radius.setRange(0.2, 50.0)
        self.spin_radius.setValue(2.5)
        self.spin_radius.setSingleStep(0.5)
        self.spin_radius.setSuffix(" m")
        self.spin_radius.setMaximumWidth(90)
        self.spin_radius.setToolTip("Radio del pincel, del borrador y de los tramos gruesos")
        self.spin_radius.valueChanged.connect(self.on_spin_radius_changed)
        h_rad.addWidget(self.spin_radius)
        l_adv.addLayout(h_rad)

        self.chk_fill_holes = WrapCheckBox("Rellenar el centro (efecto dona / árbol)")
        self.chk_fill_holes.setChecked(True)
        self.chk_fill_holes.setToolTip(
            "Al delinear solo el contorno de una figura con hueco interior,\n"
            "el centro se rellena y queda un polígono sólido."
        )
        l_adv.addWidget(self.chk_fill_holes)

        self.chk_merge = WrapCheckBox("Fusionar con polígonos que se toquen")
        self.chk_merge.setChecked(True)
        l_adv.addWidget(self.chk_merge)

        self.chk_confirm_dialog = WrapCheckBox("Mostrar ventana de atributos al terminar")
        self.chk_confirm_dialog.setChecked(True)
        self.chk_confirm_dialog.setToolTip(
            "Al completar la figura se abre una ventana para revisar y editar los datos\n"
            "(id, Imagen, Superficie) antes de guardarla o cancelarla."
        )
        l_adv.addWidget(self.chk_confirm_dialog)

        l_tools.addWidget(grp_adv)
        layout.addWidget(grp_tools)

        # ==========================================
        # 3. ATRIBUTOS DE LA CAPA ACTIVA
        # ==========================================
        self.grp_attr = QgsCollapsibleGroupBox("3. Atributos")
        self.grp_attr.setCollapsed(True)
        self.layout_attr = QVBoxLayout(self.grp_attr)

        # Etiqueta sobre el desplegable: así no fuerza un ancho mínimo.
        self.layout_attr.addWidget(QLabel("Imagen activa:"))
        self.combo_raster = QComboBox()
        self.combo_raster.setEditable(True)
        self.combo_raster.setToolTip("GeoTIFF asignado a la columna 'Imagen' (editable o seleccionable)")
        self.layout_attr.addWidget(self.combo_raster)

        self.widget_dynamic_fields = QWidget()
        self.grid_dynamic = QGridLayout(self.widget_dynamic_fields)
        self.grid_dynamic.setContentsMargins(0, 0, 0, 0)
        self.layout_attr.addWidget(self.widget_dynamic_fields)

        layout.addWidget(self.grp_attr)

        # ==========================================
        # 4. HISTORIAL Y GUARDADO
        # ==========================================
        grp_hist = QgsCollapsibleGroupBox("4. Historial y guardado")
        grp_hist.setCollapsed(True)
        self.grp_hist = grp_hist
        l_hist = QVBoxLayout(grp_hist)

        h_undo = QHBoxLayout()
        self.btn_undo = QPushButton(" Deshacer")
        self.btn_undo.setIcon(get_icon("undo"))
        self.btn_undo.setToolTip("Deshace la última figura (Ctrl+Z)")
        self.btn_undo.clicked.connect(self.undo_action)
        h_undo.addWidget(self.btn_undo)

        self.btn_redo = QPushButton(" Rehacer")
        self.btn_redo.setIcon(get_icon("redo"))
        self.btn_redo.setToolTip("Rehace lo deshecho (Ctrl+Y)")
        self.btn_redo.clicked.connect(self.redo_action)
        h_undo.addWidget(self.btn_redo)
        l_hist.addLayout(h_undo)

        h_save = QHBoxLayout()
        self.btn_save = QPushButton("💾 Guardar")
        self.btn_save.setToolTip("Escribe los cambios en el archivo de la capa")
        self.btn_save.setStyleSheet(SAVE_STYLE_IDLE)
        self.btn_save.clicked.connect(self.save_edits)
        h_save.addWidget(self.btn_save)

        self.btn_full_table = QPushButton(" Tabla (F6)")
        self.btn_full_table.setIcon(get_icon("table"))
        self.btn_full_table.setToolTip("Abre la tabla de atributos completa de QGIS")
        self.btn_full_table.clicked.connect(self.open_full_attribute_table)
        h_save.addWidget(self.btn_full_table)
        l_hist.addLayout(h_save)

        layout.addWidget(grp_hist)

        # ==========================================
        # 5. TABLA DE ETIQUETAS (editable)
        # ==========================================
        grp_table = QgsCollapsibleGroupBox("5. Etiquetas creadas")
        grp_table.setCollapsed(False)
        self.grp_table = grp_table
        l_table = QVBoxLayout(grp_table)

        lbl_tbl_hint = QLabel("Doble clic en una celda para editarla. Los cambios se guardan con «Guardar».")
        lbl_tbl_hint.setWordWrap(True)
        lbl_tbl_hint.setStyleSheet("color: #555; font-size: 11px;")
        l_table.addWidget(lbl_tbl_hint)

        h_table_top = QHBoxLayout()
        self.btn_refresh_table = QPushButton(" Actualizar")
        self.btn_refresh_table.setIcon(get_icon("refresh"))
        self.btn_refresh_table.setToolTip("Recarga la tabla y recalcula los totales")
        self.btn_refresh_table.clicked.connect(self.refresh_features_table_manual)
        h_table_top.addWidget(self.btn_refresh_table)

        self.btn_save_table = QPushButton("💾 Guardar")
        self.btn_save_table.setToolTip("Escribe en el archivo las ediciones, los dibujos y los borrados pendientes")
        self.btn_save_table.setStyleSheet(SAVE_STYLE_IDLE)
        self.btn_save_table.clicked.connect(self.save_edits)
        h_table_top.addWidget(self.btn_save_table)
        l_table.addLayout(h_table_top)

        self.table_features = QTableWidget(0, 3)
        self.table_features.setHorizontalHeaderLabels(["ID", "Imagen", "Superficie"])
        self.table_features.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_features.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_features.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.table_features.setMinimumHeight(140)
        self.table_features.cellClicked.connect(self.on_table_cell_clicked)
        self.table_features.cellDoubleClicked.connect(self.on_table_cell_double_clicked)
        self.table_features.itemChanged.connect(self.on_table_item_changed)
        l_table.addWidget(self.table_features)

        self.lbl_selected_info = QLabel("Etiqueta seleccionada: ninguna")
        self.lbl_selected_info.setWordWrap(True)
        self.lbl_selected_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_selected_info.setStyleSheet(
            "background-color: #fffde7; border: 1px solid #ffe082; border-radius: 4px; "
            "padding: 5px 7px; color: #333; font-size: 11px;"
        )
        l_table.addWidget(self.lbl_selected_info)

        self.lbl_summary = QLabel("Total polígonos: 0 | Superficie: 0.00 ha")
        self.lbl_summary.setWordWrap(True)
        self.lbl_summary.setStyleSheet("font-weight: bold; color: #2e7d32;")
        l_table.addWidget(self.lbl_summary)

        h_tab_acts = QHBoxLayout()
        self.btn_select_table_map = QPushButton(" Elegir")
        self.btn_select_table_map.setIcon(get_icon("select"))
        self.btn_select_table_map.setToolTip("Activa la herramienta Selección para elegir una etiqueta en el mapa")
        self.btn_select_table_map.clicked.connect(self.activate_select_tool)
        h_tab_acts.addWidget(self.btn_select_table_map)

        self.btn_zoom_selected = QPushButton(" Zoom")
        self.btn_zoom_selected.setIcon(get_icon("zoom"))
        self.btn_zoom_selected.setToolTip("Acerca el mapa a la etiqueta de la fila elegida")
        self.btn_zoom_selected.clicked.connect(self.zoom_to_selected)
        h_tab_acts.addWidget(self.btn_zoom_selected)

        self.btn_delete_selected = QPushButton(" Borrar")
        self.btn_delete_selected.setIcon(get_icon("delete"))
        self.btn_delete_selected.setToolTip("Elimina la etiqueta de la fila elegida")
        self.btn_delete_selected.clicked.connect(self.delete_selected_feature)
        h_tab_acts.addWidget(self.btn_delete_selected)
        l_table.addLayout(h_tab_acts)

        layout.addWidget(grp_table)

        # ==========================================
        # 6. EXPORTACIÓN
        # ==========================================
        grp_export = QgsCollapsibleGroupBox("6. Exportar")
        grp_export.setCollapsed(True)
        self.grp_export = grp_export
        l_exp = QHBoxLayout(grp_export)

        btn_exp_shp = QPushButton(" SHP")
        btn_exp_shp.setIcon(get_icon("export"))
        btn_exp_shp.setToolTip("Exportar la capa a Shapefile")
        btn_exp_shp.clicked.connect(lambda: self.export_layer("shp"))
        l_exp.addWidget(btn_exp_shp)

        btn_exp_geojson = QPushButton(" GeoJSON")
        btn_exp_geojson.setIcon(get_icon("export"))
        btn_exp_geojson.setToolTip("Exportar la capa a GeoJSON")
        btn_exp_geojson.clicked.connect(lambda: self.export_layer("geojson"))
        l_exp.addWidget(btn_exp_geojson)

        layout.addWidget(grp_export)

        layout.addStretch(1)

        # Adaptación al ancho: nada fuerza un ancho mínimo grande.
        for button in container.findChildren(QPushButton):
            button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        for combo in container.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(3)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setWidget(container)

        # ==========================================
        # BARRA COMPACTA (PANEL PLEGADO): solo herramientas de dibujo
        # ==========================================
        self.compact_bar = QWidget()
        self.compact_bar.setVisible(False)
        l_compact = QVBoxLayout(self.compact_bar)
        l_compact.setContentsMargins(4, 6, 4, 6)
        l_compact.setSpacing(6)

        self.btn_expand_panel = QToolButton()
        self.btn_expand_panel.setIcon(get_icon("expand_panel"))
        self.btn_expand_panel.setIconSize(QSize(24, 24))
        self.btn_expand_panel.setFixedSize(40, 36)
        self.btn_expand_panel.setToolTip("Desplegar el panel completo")
        self.btn_expand_panel.setStyleSheet(
            "QToolButton { background-color: #c8e6c9; border: 1px solid #81c784; border-radius: 5px; }"
            "QToolButton:hover { background-color: #a5d6a7; }"
        )
        self.btn_expand_panel.clicked.connect(lambda: self.expand_from_icon_bar(None))
        l_compact.addWidget(self.btn_expand_panel, 0, Qt.AlignHCenter)

        sep_line = QFrame()
        sep_line.setFrameShape(QFrame.HLine)
        sep_line.setFrameShadow(QFrame.Sunken)
        l_compact.addWidget(sep_line)

        self._tool_buttons = {}
        for key in DRAW_TOOLS:
            name, icon_name, _attr, tip = TOOL_SPECS[key]
            btn_tool = QToolButton()
            btn_tool.setIcon(get_icon(icon_name))
            btn_tool.setIconSize(QSize(22, 22))
            btn_tool.setFixedSize(40, 36)
            btn_tool.setCheckable(True)
            btn_tool.setToolTip(f"{name}: {tip}")
            btn_tool.setStyleSheet(
                "QToolButton { background-color: #fafafa; border: 1px solid #dcdcdc; border-radius: 5px; }"
                "QToolButton:hover { background-color: #e8f5e9; border-color: #81c784; }"
                "QToolButton:checked { background-color: #c8e6c9; border: 2px solid #388e3c; }"
            )
            btn_tool.clicked.connect(lambda ch=False, k=key: self.activate_tool(k))
            l_compact.addWidget(btn_tool, 0, Qt.AlignHCenter)
            self._tool_buttons[key] = btn_tool

        l_compact.addStretch(1)

        root_widget = QWidget()
        root_layout = QHBoxLayout(root_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self.scroll_area)
        root_layout.addWidget(self.compact_bar)
        self.setWidget(root_widget)

    def collapse_to_icon_bar(self):
        """Pliega el panel dejando solo la barra vertical con las herramientas de dibujo."""
        if not self._is_panel_collapsed:
            self._saved_expanded_width = max(self.width(), MIN_PANEL_WIDTH)
            self._saved_expanded_height = max(self.height(), 450)
            self._is_panel_collapsed = True

        self.scroll_area.setVisible(False)
        self.compact_bar.setVisible(True)
        self.setWindowTitle("")
        self.setMinimumWidth(48)
        self.setMaximumWidth(56)

        if self.isFloating():
            self.resize(54, self.height())
        else:
            mw = self.iface.mainWindow()
            if mw and hasattr(mw, "resizeDocks"):
                mw.resizeDocks([self], [54], Qt.Horizontal)

    def expand_from_icon_bar(self, target_section=None):
        """Despliega el panel completo y, opcionalmente, abre la sección elegida."""
        self._is_panel_collapsed = False
        self.setWindowTitle("BambuLabel Studio — Etiquetado Rápido")
        self.setMinimumWidth(MIN_PANEL_WIDTH)
        self.setMaximumWidth(16777215)

        self.compact_bar.setVisible(False)
        self.scroll_area.setVisible(True)

        restore_w = max(self._saved_expanded_width, MIN_PANEL_WIDTH)
        if self.isFloating():
            self.resize(restore_w, max(self._saved_expanded_height, self.height()))
        else:
            mw = self.iface.mainWindow()
            if mw and hasattr(mw, "resizeDocks"):
                mw.resizeDocks([self], [restore_w], Qt.Horizontal)

        if target_section is not None:
            target_section.setCollapsed(False)
            QTimer.singleShot(40, lambda: self.scroll_area.ensureWidgetVisible(target_section))

    # ==========================================
    # LÓGICA DE HERRAMIENTAS
    # ==========================================
    def _build_tool_combo(self):
        """Lista de herramientas agrupada: Dibujo, Selección y Navegar."""
        combo = self.combo_tool
        for key in DRAW_TOOLS:
            name, icon_name, _attr, tip = TOOL_SPECS[key]
            combo.addItem(get_icon(icon_name), name, key)
            combo.setItemData(combo.count() - 1, tip, Qt.ToolTipRole)

        combo.setToolTip("Herramientas de dibujo")
        if hasattr(combo, "setPlaceholderText"):
            combo.setPlaceholderText("Dibujo")
        combo.setCurrentIndex(-1)

    def on_tool_combo_activated(self, index):
        key = self.combo_tool.itemData(index)
        if key:
            self.activate_tool(key)

    def _on_nav_clicked(self, key):
        self.activate_tool(key)
        # Si la herramienta ya estaba activa no hay cambio en el mapa: reajusta el botón
        self.on_map_tool_changed(self.canvas.mapTool())

    def _key_for_tool(self, tool):
        if tool is None:
            return None
        if isinstance(tool, QgsMapToolPan):
            return "pan"
        for key, spec in TOOL_SPECS.items():
            attr = spec[2]
            if attr and getattr(self, attr, None) is tool:
                return key
        return None

    def on_map_tool_changed(self, new_tool=None, old_tool=None):
        """Mantiene la lista y la barra compacta alineadas con la herramienta del mapa."""
        key = self._key_for_tool(new_tool)
        self.combo_tool.setCurrentIndex(self.combo_tool.findData(key) if key else -1)
        for tool_key, button in self._tool_buttons.items():
            button.setChecked(tool_key == key)
        for tool_key, button in self._nav_buttons.items():
            button.setChecked(tool_key == key)
        self.tool_changed.emit(key or "")

    def activate_tool(self, key):
        if key == "pan":
            self.iface.actionPan().trigger()
            return

        if not self.get_active_layer():
            texts = {
                "eraser": "Seleccione una capa de etiquetas antes de usar el borrador.",
                "select": "Seleccione una capa de etiquetas antes de seleccionar en el mapa.",
            }
            QMessageBox.warning(
                self, "Atención",
                texts.get(key, "Seleccione o cree una capa de etiquetas antes de dibujar."),
            )
            self.on_map_tool_changed(self.canvas.mapTool())
            return

        tool = getattr(self, TOOL_SPECS[key][2])
        if tool:
            self.canvas.setMapTool(tool)

    def on_point_count_changed(self, count):
        self.btn_undo_point.setEnabled(count > 0)
        if count > 0:
            self.btn_undo_point.setText(f" Deshacer clic ({count})")
        else:
            self.btn_undo_point.setText(" Deshacer clic")

    def undo_last_point_clicked(self):
        curr_tool = self.canvas.mapTool()
        if hasattr(curr_tool, "undo_last_point"):
            curr_tool.undo_last_point()

    def activate_linear_poly(self):
        self.activate_tool("polygon")

    def activate_stream_brush(self):
        self.activate_tool("stream")

    def activate_segment_brush(self):
        self.activate_tool("segment")

    def activate_eraser(self):
        self.activate_tool("eraser")

    def activate_select_tool(self):
        self.activate_tool("select")

    def activate_pan(self):
        self.activate_tool("pan")

    def is_fill_holes_enabled(self):
        return self.chk_fill_holes.isChecked()

    def get_brush_radius(self):
        return self.spin_radius.value()

    def on_spin_radius_changed(self, val):
        pass

    def get_smooth_level(self):
        return self.spin_smooth.value()

    def on_spin_smooth_changed(self, val):
        labels = {0: "estricto", 1: "leve", 2: "medio", 3: "alto", 4: "ultra"}
        self.lbl_smooth_desc.setText(f"Suavizado ({labels.get(val, 'leve')}):")

    def is_merge_enabled(self):
        return self.chk_merge.isChecked()

    # ==========================================
    # LÓGICA DE CAPAS Y PROYECTO
    # ==========================================
    def refresh_layers_list(self, *args):
        # Olvida las capas que ya no están en el proyecto.
        alive = QgsProject.instance().mapLayers()
        self._connected_layers = {k: v for k, v in self._connected_layers.items() if k in alive}
        current_id = self.get_active_layer().id() if self.get_active_layer() else None
        self.combo_layers.blockSignals(True)
        self.combo_layers.clear()

        polygon_layers = []
        for lyr in QgsProject.instance().mapLayers().values():
            if isinstance(lyr, QgsVectorLayer) and lyr.geometryType() == QgsWkbTypes.PolygonGeometry:
                polygon_layers.append(lyr)
                self.combo_layers.addItem(lyr.name(), lyr.id())

        if current_id:
            idx = self.combo_layers.findData(current_id)
            if idx != -1:
                self.combo_layers.setCurrentIndex(idx)
        elif polygon_layers:
            self.combo_layers.setCurrentIndex(0)

        self.combo_layers.blockSignals(False)
        self.on_layer_selection_changed()

    def get_available_raster_names(self):
        rasters = []
        for lyr in QgsProject.instance().mapLayers().values():
            if isinstance(lyr, QgsRasterLayer):
                rasters.append(lyr.name())
        return sorted(rasters)

    def refresh_raster_list(self, *args):
        self.combo_raster.blockSignals(True)
        current_text = self.combo_raster.currentText()
        self.combo_raster.clear()

        rasters = self.get_available_raster_names()
        for rname in rasters:
            self.combo_raster.addItem(rname)

        if current_text:
            idx = self.combo_raster.findText(current_text)
            if idx != -1:
                self.combo_raster.setCurrentIndex(idx)
            else:
                self.combo_raster.setEditText(current_text)

        self.combo_raster.blockSignals(False)

    def set_active_image_name(self, img_name):
        if not img_name:
            return
        idx = self.combo_raster.findText(img_name)
        if idx != -1:
            self.combo_raster.setCurrentIndex(idx)
        else:
            self.combo_raster.addItem(img_name)
            self.combo_raster.setCurrentIndex(self.combo_raster.count() - 1)

    def get_active_layer(self):
        lyr_id = self.combo_layers.currentData()
        if lyr_id:
            return QgsProject.instance().mapLayer(lyr_id)
        return None

    def on_layer_selection_changed(self):
        layer = self.get_active_layer()
        if layer:
            self.chk_editing.blockSignals(True)
            self.chk_editing.setChecked(layer.isEditable())
            self.chk_editing.blockSignals(False)
            if layer.id() not in self._connected_layers:
                layer.editingStopped.connect(self.schedule_table_refresh)
                layer.selectionChanged.connect(self.on_qgis_layer_selection_changed)
                layer.layerModified.connect(self.update_save_state)
                layer.editingStarted.connect(self.update_save_state)
                layer.editingStopped.connect(self.update_save_state)
                self._connected_layers[layer.id()] = layer
            # Solo al cambiar de capa, para no borrar lo escrito en los campos.
            if layer.id() != self._attr_layer_id:
                self._attr_layer_id = layer.id()
                self.rebuild_dynamic_attribute_inputs(layer)
            self.update_features_table()
            sel_ids = layer.selectedFeatureIds()
            self.on_map_feature_selected(sel_ids[-1] if sel_ids else None)
        else:
            self._attr_layer_id = None
            self.update_features_table()
            self.lbl_selected_info.setText("Etiqueta seleccionada: ninguna")
        self.update_save_state()

    def rebuild_dynamic_attribute_inputs(self, layer):
        for i in reversed(range(self.grid_dynamic.count())):
            item = self.grid_dynamic.itemAt(i)
            if item.widget():
                item.widget().setParent(None)

        self.custom_attr_inputs = {}
        fields = [f.name() for f in layer.fields()]

        row = 0
        for fname in fields:
            fname_lower = fname.lower()
            if fname_lower in ("id", "superficie", "area", "area_m2", "area_ha"):
                continue
            if fname_lower in ("imagen", "image"):
                continue

            lbl = QLabel(f"{fname}:")
            inp = QLineEdit()
            self.grid_dynamic.addWidget(lbl, row, 0)
            self.grid_dynamic.addWidget(inp, row, 1)
            self.custom_attr_inputs[fname] = inp
            row += 1

    def toggle_layer_editing(self, state):
        layer = self.get_active_layer()
        if not layer:
            return
        if state:
            if not layer.isEditable():
                layer.startEditing()
        else:
            if layer.isEditable():
                res = QMessageBox.question(
                    self,
                    "Guardar Cambios",
                    "¿Desea guardar los cambios realizados en la capa de etiquetas antes de cerrar edición?",
                    QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
                )
                if res == QMessageBox.Save:
                    if not layer.commitChanges():
                        QMessageBox.critical(self, "Error", f"No se pudieron guardar los cambios:\n{layer.commitErrors()}")
                elif res == QMessageBox.Discard:
                    layer.rollBack()
                else:
                    self.chk_editing.setChecked(True)
        self.chk_editing.setChecked(layer.isEditable())

    def create_new_layer_dialog(self):
        default_dir = r"D:\TRABAJO_BAMBU\BAMBUTECH_INFORME_1\06_ETIQUETAS"
        if not os.path.exists(default_dir):
            default_dir = QgsProject.instance().homePath() or os.path.expanduser("~")

        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
        suggested_path = os.path.join(default_dir, f"etiquetas_bambu_{timestamp}.shp")

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Crear Nueva Capa de Etiquetas Shapefile",
            suggested_path,
            "ESRI Shapefile (*.shp);;GeoPackage (*.gpkg)"
        )
        if not path:
            return

        crs_32718 = QgsCoordinateReferenceSystem("EPSG:32718")

        # Standard user schema: id, Imagen, Superficie
        fields = QgsFields()
        fields.append(QgsField("id", QVariant.Int))
        fields.append(QgsField("Imagen", QVariant.String, len=100))
        fields.append(QgsField("Superficie", QVariant.Double, prec=2))

        driver_name = "GPKG" if path.lower().endswith(".gpkg") else "ESRI Shapefile"
        writer = QgsVectorFileWriter(
            path,
            "UTF-8",
            fields,
            QgsWkbTypes.Polygon,
            crs_32718,
            driver_name
        )
        if writer.hasError() != QgsVectorFileWriter.NoError:
            QMessageBox.critical(self, "Error al crear capa", f"No se pudo crear el archivo:\n{writer.errorMessage()}")
            return
        del writer

        layer_name = os.path.splitext(os.path.basename(path))[0]
        vlayer = QgsVectorLayer(path, layer_name, "ogr")
        if not vlayer.isValid():
            QMessageBox.critical(self, "Error", "No se pudo cargar la capa recién creada.")
            return

        sym = QgsFillSymbol.createSimple({
            "color": "46,204,113,85",
            "outline_color": "39,174,96,255",
            "outline_width": "0.6",
            "outline_width_unit": "MM"
        })
        vlayer.setRenderer(QgsSingleSymbolRenderer(sym))

        QgsProject.instance().addMapLayer(vlayer)
        vlayer.startEditing()
        self.refresh_layers_list()

        idx = self.combo_layers.findData(vlayer.id())
        if idx != -1:
            self.combo_layers.setCurrentIndex(idx)

        QMessageBox.information(
            self,
            "Capa Creada con Éxito",
            f"Se creó la capa con campos estándar [id, Imagen, Superficie]:\n{path}"
        )

    def load_existing_layer(self):
        default_dir = r"D:\TRABAJO_BAMBU\BAMBUTECH_INFORME_1\06_ETIQUETAS"
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Cargar Capa de Etiquetas",
            default_dir,
            "Vectores (*.shp *.geojson *.gpkg *.json);;Todos los archivos (*.*)"
        )
        if not path:
            return

        layer_name = os.path.splitext(os.path.basename(path))[0]
        vlayer = QgsVectorLayer(path, layer_name, "ogr")
        if vlayer.isValid():
            QgsProject.instance().addMapLayer(vlayer)
            self.refresh_layers_list()
            idx = self.combo_layers.findData(vlayer.id())
            if idx != -1:
                self.combo_layers.setCurrentIndex(idx)
        else:
            QMessageBox.critical(self, "Error", "No se pudo abrir el archivo seleccionado.")

    def get_active_image_name(self):
        txt = self.combo_raster.currentText().strip()
        if txt:
            return txt
        for lyr in QgsProject.instance().mapLayers().values():
            if isinstance(lyr, QgsRasterLayer):
                return lyr.name()
        return "Desconocida"

    def get_new_feature_attributes(self, geom):
        layer = self.get_active_layer()
        if not layer:
            return {}

        fields = [f.name() for f in layer.fields()]
        attrs = {}

        # 1. ID
        id_field_name = None
        for fn in fields:
            if fn.lower() == "id":
                id_field_name = fn
                break

        if id_field_name:
            attrs[id_field_name] = self._next_id(layer, id_field_name)

        # 2. Imagen
        img_val = self.get_active_image_name()
        for fn in fields:
            if fn.lower() in ("imagen", "image"):
                attrs[fn] = img_val
                break

        # 3. Superficie
        area_m2 = round(layer_area_m2(layer, geom), 2)
        for fn in fields:
            fn_l = fn.lower()
            if fn_l in ("superficie", "area", "area_m2"):
                attrs[fn] = area_m2
                break
            elif fn_l == "area_ha":
                attrs[fn] = round(area_m2 / 10000.0, 4)

        # 4. Custom fields
        for fn, inp in self.custom_attr_inputs.items():
            if fn in fields and inp.text().strip():
                attrs[fn] = inp.text().strip()

        return attrs

    def is_confirm_dialog_enabled(self):
        return self.chk_confirm_dialog.isChecked()

    def confirm_and_get_attributes(self, geom, merge_feature=None):
        """
        Prepara los atributos de la figura y, si está activo, pide confirmación.
        Al fusionar se parte de los datos del polígono existente.
        Retorna: (accepted: bool, attr_dict: dict)
        """
        layer = self.get_active_layer()
        if not layer:
            return False, {}

        if merge_feature is None:
            attrs = self.get_new_feature_attributes(geom)
        else:
            attrs = {}
            for field in layer.fields():
                name = field.name()
                if name.lower() == "fid":
                    continue
                value = merge_feature[name]
                attrs[name] = None if value == NULL else value
            attrs.update(self._area_attributes(layer, geom))

        if not self.is_confirm_dialog_enabled():
            # Sin ventana, al fusionar solo se actualiza la superficie.
            if merge_feature is not None:
                return True, self._area_attributes(layer, geom)
            return True, attrs

        raster_names = self.get_available_raster_names()
        dlg = BambuConfirmLabelDialog(
            self, layer, geom, attrs, raster_names, is_merge=merge_feature is not None
        )
        accepted = dlg.exec_() == QDialog.Accepted
        confirmed = dlg.get_attributes() if accepted else {}
        dlg.deleteLater()
        if not accepted:
            return False, {}

        if merge_feature is not None:
            # No convierte en texto vacío los campos que estaban sin valor.
            confirmed = {
                k: v for k, v in confirmed.items()
                if k.lower() != "fid" and not (v == "" and attrs.get(k) is None)
            }
        else:
            for name, value in confirmed.items():
                if name.lower() in ("imagen", "image"):
                    self.set_active_image_name(value)
                    break
        return True, confirmed

    def _area_attributes(self, layer, geom):
        """Valores de los campos de superficie para la geometría dada."""
        area = layer_area_m2(layer, geom)
        values = {}
        for field in layer.fields():
            name = field.name()
            if name.lower() in ("superficie", "area", "area_m2"):
                values[name] = round(area, 2)
            elif name.lower() == "area_ha":
                values[name] = round(area / 10000.0, 4)
        return values

    def add_split_part(self, layer, source, geom):
        """Nueva etiqueta con los datos de la original, id propio y su superficie."""
        values = {}
        for idx, field in enumerate(layer.fields()):
            name = field.name()
            if name.lower() == "fid":
                continue
            values[idx] = source[name]
            if name.lower() == "id":
                values[idx] = self._next_id(layer, name)
        for name, value in self._area_attributes(layer, geom).items():
            values[layer.fields().indexOf(name)] = value
        layer.addFeature(QgsVectorLayerUtils.createFeature(layer, geom, values))

    def _next_id(self, layer, id_field_name):
        # Solo lee la columna id, sin geometrías.
        request = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
        request.setSubsetOfAttributes([id_field_name], layer.fields())
        existing = [
            int(f[id_field_name]) for f in layer.getFeatures(request)
            if str(f[id_field_name]).isdigit()
        ]
        return max(existing, default=0) + 1

    def update_feature_attributes_after_edit(self, layer, fid, geom):
        """Recalcula solo la superficie: Imagen y demás campos no se tocan."""
        for name, value in self._area_attributes(layer, geom).items():
            layer.changeAttributeValue(fid, layer.fields().indexOf(name), value)

    # ==========================================
    # DESHACER / REHACER / GUARDAR
    # ==========================================
    def undo_action(self):
        layer = self.get_active_layer()
        if layer and layer.isEditable():
            layer.undoStack().undo()
            self.update_features_table()

    def redo_action(self):
        layer = self.get_active_layer()
        if layer and layer.isEditable():
            layer.undoStack().redo()
            self.update_features_table()

    def update_save_state(self, *args):
        """Resalta el botón Guardar mientras haya cambios sin escribir en el archivo."""
        layer = self.get_active_layer()
        pending = bool(layer and layer.isEditable() and layer.isModified())
        for button in (self.btn_save, self.btn_save_table):
            button.setText("💾 Guardar *" if pending else "💾 Guardar")
            button.setStyleSheet(SAVE_STYLE_PENDING if pending else SAVE_STYLE_IDLE)

    def save_edits(self):
        layer = self.get_active_layer()
        if not layer:
            return
        bar = self.iface.messageBar()
        if not layer.isEditable():
            bar.pushInfo("BambuLabel", "No hay cambios pendientes: la capa no está en edición.")
            return
        if not layer.isModified():
            bar.pushInfo("BambuLabel", "No hay cambios pendientes por guardar.")
            return

        if layer.commitChanges():
            layer.startEditing()
            self.chk_editing.blockSignals(True)
            self.chk_editing.setChecked(True)
            self.chk_editing.blockSignals(False)
            self.update_save_state()
            # Se lee de nuevo el conteo desde el archivo para confirmar el guardado.
            name = os.path.basename(layer.source().split("|")[0])
            bar.pushSuccess(
                "BambuLabel",
                f"Guardado en disco: {layer.featureCount()} etiquetas en {name}.",
            )
        else:
            QMessageBox.critical(self, "Error", f"No se pudieron guardar los cambios:\n{layer.commitErrors()}")

    def open_full_attribute_table(self):
        layer = self.get_active_layer()
        if layer:
            self.iface.showAttributeTable(layer)

    # ==========================================
    # TABLA RESUMEN EN EL PANEL (DINÁMICA)
    # ==========================================
    def refresh_features_table_manual(self):
        """Actualiza manualmente la tabla de etiquetas y el estado de edición."""
        layer = self.get_active_layer()
        if layer:
            self.chk_editing.blockSignals(True)
            self.chk_editing.setChecked(layer.isEditable())
            self.chk_editing.blockSignals(False)
        self.update_features_table()
        mw = self.iface.mainWindow()
        if mw and mw.statusBar():
            mw.statusBar().showMessage("BambuLabel: Tabla de etiquetas actualizada.", 2500)

    def update_features_table(self):
        layer = self.get_active_layer()
        if not layer:
            self.table_features.setRowCount(0)
            self.lbl_summary.setText("Sin capa seleccionada")
            return

        self._table_timer.stop()
        features = list(layer.getFeatures())
        field_names = [f.name() for f in layer.fields()]

        display_fields = []
        for pref in ["id", "Id", "ID", "Imagen", "imagen", "Superficie", "superficie", "area", "Area"]:
            if pref in field_names and pref not in display_fields:
                display_fields.append(pref)

        for fn in field_names:
            if fn not in display_fields and len(display_fields) < 4:
                display_fields.append(fn)

        if not display_fields:
            display_fields = ["ID", "Superficie"]

        self._display_fields = display_fields
        self.table_features.blockSignals(True)
        self.table_features.setColumnCount(len(display_fields))
        self.table_features.setHorizontalHeaderLabels(display_fields)
        self.table_features.setRowCount(len(features))

        total_area_m2 = 0.0
        crs = layer.crs()
        projected_m = not crs.isGeographic() and crs.mapUnits() == QgsUnitTypes.DistanceMeters
        self.table_features.setUpdatesEnabled(False)

        for row, feat in enumerate(features):
            geom = feat.geometry()
            if geom.isNull():
                area_m2 = 0.0
            else:
                area_m2 = geom.area() if projected_m else layer_area_m2(layer, geom)
            total_area_m2 += area_m2

            for col_idx, col_name in enumerate(display_fields):
                f_idx = layer.fields().indexOf(col_name)
                val_str = ""
                if f_idx != -1:
                    val = feat.attributes()[f_idx]
                    if val is None or val == NULL:
                        val_str = ""
                    elif isinstance(val, float):
                        val_str = f"{val:.2f}"
                    else:
                        val_str = str(val)
                elif col_name in ("Área", "Superficie"):
                    val_str = f"{area_m2:.1f}"

                item = QTableWidgetItem(val_str)
                if col_idx == 0:
                    item.setData(Qt.UserRole, feat.id())
                if f_idx == -1 or col_name.lower() in AREA_FIELDS:
                    # La superficie se calcula sola a partir de la geometría.
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table_features.setItem(row, col_idx, item)

        self.table_features.setUpdatesEnabled(True)
        self.table_features.blockSignals(False)
        total_ha = total_area_m2 / 10000.0
        self.lbl_summary.setText(f"Total polígonos: {len(features)} | Superficie: {total_ha:.3f} ha ({total_area_m2:.1f} m²)")

    def _parse_field_value(self, field, text):
        """Convierte el texto de una celda al tipo del campo; ValueError si no encaja."""
        text = text.strip()
        ftype = field.type()
        if ftype in (QVariant.Int, QVariant.UInt, QVariant.LongLong, QVariant.ULongLong):
            return int(text) if text else None
        if ftype == QVariant.Double:
            return float(text.replace(",", ".")) if text else None
        return text

    def on_table_item_changed(self, item):
        """Escribe en la capa lo que se edita en la tabla del panel."""
        layer = self.get_active_layer()
        if not layer or item.column() >= len(self._display_fields):
            return

        id_item = self.table_features.item(item.row(), 0)
        fid = id_item.data(Qt.UserRole) if id_item else None
        idx = layer.fields().indexOf(self._display_fields[item.column()])
        if fid is None or idx == -1:
            return

        try:
            value = self._parse_field_value(layer.fields()[idx], item.text())
        except ValueError:
            self.show_message(f"Valor no válido para «{layer.fields()[idx].name()}». Se restauró el anterior.")
            self.update_features_table()
            return

        if not layer.isEditable():
            if not layer.startEditing():
                self.show_message("La capa no permite edición.")
                self.update_features_table()
                return
            self.chk_editing.blockSignals(True)
            self.chk_editing.setChecked(True)
            self.chk_editing.blockSignals(False)

        layer.beginEditCommand("Editar atributo")
        changed = layer.changeAttributeValue(fid, idx, value)
        layer.endEditCommand()
        if not changed:
            self.show_message("No se pudo modificar el atributo.")
            self.update_features_table()
            return

        # Muestra el valor tal como quedó guardado en la capa.
        self.table_features.blockSignals(True)
        item.setText("" if value is None else str(value))
        self.table_features.blockSignals(False)
        self.update_selected_feature_info(layer, fid)
        self.update_save_state()

    def update_selected_feature_info(self, layer, fid):
        """Muestra en el recuadro inferior todos los datos de la etiqueta seleccionada."""
        if not layer or fid is None:
            self.lbl_selected_info.setText("Etiqueta seleccionada: ninguna")
            return

        feat = layer.getFeature(fid)
        if not feat or not feat.isValid():
            self.lbl_selected_info.setText("Etiqueta seleccionada: ninguna")
            return

        parts = []
        for field in layer.fields():
            fname = field.name()
            val = feat[fname]
            if isinstance(val, float):
                val_str = f"{val:,.2f}"
            else:
                val_str = str(val) if val is not None else ""
            if fname.lower() in ("superficie", "area", "area_m2") and val_str:
                val_str = f"{val_str} m²"
            parts.append(f"<b>{fname}:</b> {val_str or '—'}")

        if not parts:
            geom = feat.geometry()
            area_m2 = 0.0 if geom.isNull() else layer_area_m2(layer, geom)
            parts.append(f"<b>FID:</b> {fid}")
            parts.append(f"<b>Área geom.:</b> {area_m2:,.2f} m²")

        self.lbl_selected_info.setText("📌 <b>Etiqueta seleccionada:</b><br>" + " &nbsp;|&nbsp; ".join(parts))

    def on_qgis_layer_selection_changed(self, *args):
        """Sincroniza la tabla cuando el usuario selecciona usando BambuSelectTool o herramientas nativas de QGIS."""
        if self._syncing_selection:
            return
        layer = self.get_active_layer()
        if not layer:
            return
        sel_ids = layer.selectedFeatureIds()
        self.on_map_feature_selected(sel_ids[-1] if sel_ids else None)

    def _find_table_row_by_fid(self, fid):
        for r in range(self.table_features.rowCount()):
            it = self.table_features.item(r, 0)
            if it and it.data(Qt.UserRole) == fid:
                return r
        return -1

    def on_map_feature_selected(self, fid):
        """Resalta en la tabla la etiqueta seleccionada en el mapa y muestra sus datos."""
        if self._syncing_selection:
            return

        self._syncing_selection = True
        try:
            if fid is None:
                self.table_features.blockSignals(True)
                self.table_features.clearSelection()
                self.table_features.blockSignals(False)
                self.lbl_selected_info.setText("Etiqueta seleccionada: ninguna")
                return

            layer = self.get_active_layer()
            if not layer:
                return

            if hasattr(self, "grp_table") and self.grp_table.isCollapsed():
                self.grp_table.setCollapsed(False)

            row = self._find_table_row_by_fid(fid)
            if row == -1:
                self.update_features_table()
                row = self._find_table_row_by_fid(fid)

            if row != -1:
                self.table_features.blockSignals(True)
                self.table_features.selectRow(row)
                self.table_features.setCurrentCell(row, 0)
                item = self.table_features.item(row, 0)
                if item:
                    self.table_features.scrollToItem(item, QAbstractItemView.PositionAtCenter)
                self.table_features.blockSignals(False)

            self.update_selected_feature_info(layer, fid)
        finally:
            self._syncing_selection = False

    def on_table_cell_clicked(self, row, col):
        """Un clic en la tabla selecciona el polígono en el mapa y muestra sus datos."""
        if self._syncing_selection:
            return
        layer = self.get_active_layer()
        if not layer:
            return
        item = self.table_features.item(row, 0)
        if not item:
            return
        fid = item.data(Qt.UserRole)
        self._syncing_selection = True
        try:
            layer.selectByIds([fid])
            self.update_selected_feature_info(layer, fid)
        finally:
            self._syncing_selection = False

    def on_table_cell_double_clicked(self, row, col):
        # En celdas no editables (superficie) el doble clic acerca el mapa.
        item = self.table_features.item(row, col)
        if item and not (item.flags() & Qt.ItemIsEditable):
            self.zoom_to_selected()

    def zoom_to_selected(self):
        layer = self.get_active_layer()
        if not layer:
            return

        row = self.table_features.currentRow()
        if row == -1:
            return

        item = self.table_features.item(row, 0)
        if not item:
            return

        fid = item.data(Qt.UserRole)
        feat = layer.getFeature(fid)
        if feat and feat.geometry():
            box = self.canvas.mapSettings().layerExtentToOutputExtent(layer, feat.geometry().boundingBox())
            box.scale(1.5)
            self.canvas.setExtent(box)
            self.canvas.refresh()
            layer.selectByIds([fid])

    def delete_selected_feature(self):
        layer = self.get_active_layer()
        if not layer or not layer.isEditable():
            QMessageBox.warning(self, "Atención", "Active el modo edición antes de eliminar.")
            return

        row = self.table_features.currentRow()
        if row == -1:
            return

        item = self.table_features.item(row, 0)
        fid = item.data(Qt.UserRole)

        layer.beginEditCommand("Eliminar etiqueta")
        layer.deleteFeature(fid)
        layer.endEditCommand()
        layer.triggerRepaint()
        self.update_features_table()

    # ==========================================
    # EXPORTACIÓN
    # ==========================================
    def export_layer(self, fmt):
        layer = self.get_active_layer()
        if not layer:
            QMessageBox.warning(self, "Atención", "No hay capa de etiquetas activa para exportar.")
            return

        default_dir = r"D:\TRABAJO_BAMBU\BAMBUTECH_INFORME_1\06_ETIQUETAS"
        if not os.path.exists(default_dir):
            default_dir = QgsProject.instance().homePath() or os.path.expanduser("~")

        if fmt == "shp":
            filter_str = "ESRI Shapefile (*.shp)"
            ext = ".shp"
            driver = "ESRI Shapefile"
        else:
            filter_str = "GeoJSON (*.geojson *.json)"
            ext = ".geojson"
            driver = "GeoJSON"

        suggested = os.path.join(default_dir, f"{layer.name()}_export{ext}")
        path, _ = QFileDialog.getSaveFileName(self, f"Exportar Capa a {driver}", suggested, filter_str)
        if not path:
            return

        if not path.lower().endswith(ext):
            path += ext

        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = driver
        options.fileEncoding = "UTF-8"
        options.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteFile

        transform_context = QgsProject.instance().transformContext()
        if hasattr(QgsVectorFileWriter, "writeAsVectorFormatV3"):
            res = QgsVectorFileWriter.writeAsVectorFormatV3(layer, path, transform_context, options)
            err = res[0]
            msg = res[1] if len(res) > 1 else ""
        else:
            res = QgsVectorFileWriter.writeAsVectorFormatV2(layer, path, transform_context, options)
            err = res[0]
            msg = res[1] if len(res) > 1 else ""

        if err == QgsVectorFileWriter.NoError:
            QMessageBox.information(self, "Exportación Exitosa", f"Capa exportada correctamente a:\n{path}")
        else:
            QMessageBox.critical(self, "Error en Exportación", f"No se pudo exportar:\n{msg}")

    def show_message(self, text):
        self.iface.messageBar().pushMessage("BambuLabel", text, level=1, duration=4)
