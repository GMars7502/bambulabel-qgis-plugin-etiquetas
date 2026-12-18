# BambuLabel Studio v1.2.3 — Plugin de Etiquetado y Digitalización para QGIS

**BambuLabel Studio** es un complemento (*plugin*) especializado desarrollado en PyQGIS para optimizar y acelerar la delimitación de manchales y copas de bambú sobre ortomosaicos GeoTIFF de dron de gran escala (gigapíxeles).

---

## Cambios de la versión 1.4.0

* **Lista de herramientas:** un solo desplegable agrupado en *Dibujo* (polígono lineal, pincel flujo, tramos gruesos, borrador), *Selección* y *Navegar*. Se mantiene sincronizado con la barra de herramientas y con el mapa.
* **Configuración avanzada** (plegada): suavizado, grosor/radio, rellenar centro, fusionar y ventana de atributos. El nivel de suavizado se lee junto al nombre («Suavizado (leve):») y se quitaron los botones de radio.
* **Panel adaptable:** el contenido se ajusta al ancho y no se deforma al estrechar el panel.
* **Panel plegado:** muestra solo las herramientas de dibujo.
* **Tabla editable:** doble clic en una celda para cambiar un dato (la superficie se calcula sola). Los cambios se escriben en la capa y se guardan en el archivo con el botón **Guardar**, que se resalta mientras haya cambios pendientes.

---

## Cambios de la versión 1.3.0

* El borrador y la fusión ya no cambian el campo `Imagen`.
* Las figuras se transforman al CRS de la capa; área y radio se calculan en metros.
* Al fusionar, la ventana muestra y guarda los datos del polígono existente, y se conservan sus huecos.
* Se pueden seleccionar etiquetas aún sin guardar.
* En GeoPackage, si el borrador parte una etiqueta, cada parte queda como etiqueta propia (antes se perdían partes al guardar).
* La vista previa de los pinceles es una línea gruesa; el polígono (y el relleno de centro) se calcula al soltar.
* Menos vértices por figura, menos refrescos de la tabla y descarga limpia del plugin.

---

## 1. Novedades y Herramientas de la Versión 1.2.3

### 1. Polígono Lineal Directo (Estilo Nativo QGIS)
* **Digitalización precisa sin círculos:** Permite crear polígonos con bordes rectos directos entre vértices (clic a clic), exactamente como la herramienta nativa de polígonos de QGIS, sin buffers circulares indeseados.
* **Previsualización en tiempo real:** Muestra una banda elástica semitransparente que se conecta dinámicamente con el puntero del ratón conforme se van agregando vértices.
* **Finalización:** Se finaliza con un **clic derecho**, **doble clic** o pulsando **Enter**.

### 2. Auto-Relleno de Centros y Huecos (Efecto Dona / Delineado de Árbol)
* Casilla de verificación: **`☑️ Rellenar centro automáticamente (Efecto dona / árbol)`**.
* **Cómo funciona:** Cuando delineas únicamente el contorno exterior de una copa de árbol o realizas un trazado cerrado con forma de dona dejando el centro vacío, el algoritmo descarta automáticamente los huecos interiores (`poly[1:]`) y rellena el 100% del centro sólido como un único polígono limpio.
* **Ahorro de tiempo:** Evita tener que pintar o colorear todo el interior del manchal; basta con recorrer el borde perimetral.

### 3. Ventana Emergente de Confirmación y Edición de Atributos al Terminar
* **Revisión inmediata antes de guardar:** Al terminar de delinear la figura (clic derecho, doble clic o Enter), se abre automáticamente una ventana emergente: **Confirmar Nueva Etiqueta**.
* **Datos calculados en pantalla:**
  * **Superficie calculada:** Muestra el área exacta en $m^2$ y en hectáreas ($ha$).
  * **Perímetro:** Muestra la longitud del borde en metros ($m$).
* **Campos editables con memoria inteligente:**
  * **`id`:** Autoincrementado automáticamente con el número correlativo (editable si deseas asignar otro número).
  * **`Imagen`:** Desplegable con todos los archivos GeoTIFF cargados en el proyecto QGIS, permitiendo tanto **seleccionar un TIFF** de la lista como **escribir libremente cualquier nombre**. El plugin memoriza la imagen para los siguientes trazos.
  * **`Superficie`:** Campo numérico prellenado con el cálculo geométrico en $m^2$ (editable si se desea redondear o ajustar).
* **Decisión en un solo clic o teclado:**
  * **`✅ Aceptar y Cargar (Enter)`**: Guarda la etiqueta en la capa con los datos confirmados.
  * **`❌ Cancelar (Esc)`**: Descarta el polígono dibujado por completo sin guardarlo en el shapefile.
* **Casilla opcional en el panel:** `☑️ Mostrar ventana de atributos al terminar figura` (activa por defecto). Permite desactivarla temporalmente si se prefiere digitalizar en ráfaga masiva.

### 4. Deshacer Clic a Clic Durante el Trazado (Vértice por Vértice)
* Si vas por el 4to o 5to clic y cometes un error en el último punto colocado:
  * Presiona la tecla **`Backspace`** (Retroceso) o **`Ctrl + Z`**.
  * O haz clic en el botón del panel: **`↩️ Deshacer último clic (Puntos actuales: N)`**.
* **Resultado:** Elimina únicamente el último vértice trazado, permitiéndote corregir la trayectoria sin perder el resto del polígono ni tener que empezar de cero.

### 4. Pinceles Especiales con Anti-Tambaleo
* 🖌️ **Pincel por Flujo (*Streaming*):** Permite pintar a mano alzada manteniendo presionado el ratón. Incluye filtro de suavizado (media móvil) con 5 niveles ajustables (`0` a `4`) para amortiguar el temblor natural de la mano.
* 📏 **Pincel por Tramos Gruesos:** Trazado punto a punto aplicando un ancho de franja uniforme en metros.
* 🧹 **Borrador Inteligente:** Permite recortar o sustraer áreas de polígonos ya creados simplemente pasando sobre ellos.

### 5. Modo Plegado a Barra de Símbolos y Secciones Acordeón
* **Plegado lateral a barra de símbolos (Despejar mapa):**
  * En la parte superior derecha del panel dispones del botón **`Plegar panel`**. Al pulsarlo, el panel se contrae a una delgada **barra vertical de símbolos (~54 px)** para no tapar el ortomosaico mientras digitalizas.
  * En ese modo compacto verás en la parte superior el **botón de despliegue** para restaurar el ancho original, seguido de **6 iconos** correspondientes a las 6 secciones del plugin. Si haces clic sobre cualquiera de los 6 símbolos, el panel se despliega automáticamente y abre directamente esa sección.
* **Botón de actualización en Sección 5 (`Actualizar`):**
  * En **5. Etiquetas Creadas** se incorporó un botón compacto **`🔄 Actualizar`** en la cabecera de la tabla para refrescar al instante los registros, atributos y el cálculo total de superficie si realizaste ediciones externas en la tabla de QGIS (`F6`) o con la herramienta de vértices.
* **Secciones acordeón (`QgsCollapsibleGroupBox`) y *ScrollArea*:**
  * Las secciones 1, 3, 4 y 6 inician plegadas por defecto, mientras que las secciones 2 (Herramientas de Dibujo) y 5 (Etiquetas Creadas) inician visibles, con desplazamiento vertical suave.

### 6. Selección Bidireccional Mapa ↔ Tabla y Visor de Datos
* **Botón `Seleccionar` / `🎯 Seleccionar en mapa`** (en la Sección 2, Sección 5 y barra superior de herramientas):
  * Haz clic sobre cualquier etiqueta dibujada en el mapa para resaltarla de inmediato en amarillo.
  * Automáticamente se despliega la sección **5. Etiquetas Creadas**, se resalta y enfoca su fila en la tabla y se muestran debajo todos sus datos (`id`, nombre completo de la `Imagen`, `Superficie`, etc.).
  * También funciona de forma inversa: al hacer **un clic** en cualquier fila de la tabla, el polígono se resalta en el mapa y muestra sus datos; con **doble clic** hace zoom directo. También es compatible con la herramienta nativa de selección de QGIS.

### 7. Respeto Estricto de Atributos del Usuario
* **Cero imposición de columnas ajenas:** El plugin respeta exactamente tus columnas: `id`, `Imagen`, `Superficie` (o las que contenga tu capa activa).
* **Autocompletado inteligente:**
  * `id`: Incremento numérico automático correlativo.
  * `Imagen`: Asigna en tiempo real el nombre del GeoTIFF activo sobre el que estás trabajando.
  * `Superficie`: Calcula automáticamente el área exacta en metros cuadrados ($m^2$) de cada geometría.

---

## 2. Guía Rápida de Uso

### Paso 1: Recargar el plugin en QGIS
1. En QGIS, dirígete a: **Complementos** ➔ **Administrar e instalar complementos...**
2. En la pestaña **Instalados**, desmarca y vuelve a marcar **`BambuLabel - Pincel y Gestión de Etiquetas`** para refrescar a la versión 1.2.

### Paso 2: Cargar o crear la capa de trabajo
* **Cargar tu capa actual:** Clic en **`📂 Cargar SHP`** (ej. `Manchal_Bambu.shp`, `cocani80msm_rgb.shp`). Reconocerá automáticamente tus campos `id, Imagen, Superficie`.
* **Crear nueva capa:** Clic en **`➕ Nueva Capa (.shp)`**.

### Paso 3: Elegir el modo de dibujo
1. **Para delinear copas con precisión:** Selecciona **`Polígono Lineal`**.
   * Haz clic en cada borde de la copa.
   * Si te equivocas en un punto: pulsa **`Backspace`** o **`Ctrl + Z`**.
   * Con la casilla **`Rellenar centro automáticamente`** activada, solo recorre el contorno y haz **clic derecho**: el interior se rellenará solo.
2. **Para trazos rápidos a mano alzada:** Selecciona **`Pincel Flujo`** y ajusta el **Suavizado** en nivel 2.
3. **Para borrar excedentes:** Selecciona **`Borrador`**.

### Paso 4: Inspección y guardado
* La tabla del panel lista todas las etiquetas con su `id`, `Imagen` y `Superficie (m²)`.
* Haz **doble clic** sobre cualquier fila para hacer zoom inmediato a esa etiqueta.
* Haz clic en **`💾 Guardar Cambios en Disco`** para consolidar el archivo Shapefile.

---

## 3. Rutas de Archivos

* **Plugin instalado en QGIS:** `C:\Users\chara\AppData\Roaming\QGIS\QGIS3\profiles\default\python\plugins\bambu_label\`
* **Copia de seguridad en el proyecto:** `D:\TRABAJO_BAMBU\BAMBUTECH_INFORME_1\bambu_label_qgis_plugin\`
