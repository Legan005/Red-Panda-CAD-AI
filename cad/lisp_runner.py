"""Envoltorio seguro de AutoLISP con librería ejecutiva de helpers CAD (capas, achurados, cotas, acero, leaders)."""

from __future__ import annotations

import time
import uuid
from pathlib import Path

from core.paths import get_temp_lisp_dir

MAX_STORED_SCRIPTS = 30


def check_parentheses_balance(lisp_code: str) -> tuple[bool, str]:
    """Verifica balance básico de paréntesis respetando cadenas y comentarios ';'."""
    depth = 0
    in_string = False
    escape = False
    in_comment = False
    in_block_comment = False

    i = 0
    n = len(lisp_code)
    while i < n:
        ch = lisp_code[i]
        nxt = lisp_code[i + 1] if i + 1 < n else ""

        if in_block_comment:
            if ch == "|" and nxt == ";":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if in_comment:
            if ch == "\n":
                in_comment = False
            i += 1
            continue

        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            i += 1
            continue

        if ch == ";" and nxt == "|":
            in_block_comment = True
            i += 2
            continue
        if ch == ";":
            in_comment = True
            i += 1
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return False, "Hay un paréntesis de cierre ')' de más en el código AutoLISP."
        i += 1

    if in_block_comment:
        return False, "Hay un comentario de bloque ';|' sin cerrar en el código AutoLISP."
    if in_string:
        return False, "Hay unas comillas sin cerrar en el código AutoLISP."
    if depth != 0:
        return False, f"Faltan {depth} paréntesis de cierre ')' en el código AutoLISP."
    return True, ""


def wrap_autolisp_safely(raw_lisp: str, result_file_lisp_path: str = "") -> str:
    """Envuelve AutoLISP con protección OSMODE/CMDECHO/FILEDIA/CMDDIA/UNDO/*error* y librería ejecutiva CAD."""
    indented_body = "\n".join(
        f"  {line}" if line.strip() else "" for line in raw_lisp.strip().splitlines()
    )

    escaped_result_path = result_file_lisp_path.replace("\\", "/").replace('"', '\\"')

    return f""";; Script generado por AutoCAD AI Assistant (Motor Ejecutivo)
(vl-load-com)

(defun _ai_active_space (doc)
  (if (and (= (getvar "TILEMODE") 0) (= (getvar "CVPORT") 1))
    (vla-get-PaperSpace doc)
    (vla-get-ModelSpace doc)
  )
)

(defun _acad_ai_write_status (txt / fp)
  (if (and "{escaped_result_path}" (> (strlen "{escaped_result_path}") 0))
    (progn
      (setq fp (open "{escaped_result_path}" "w"))
      (if fp
        (progn
          (write-line txt fp)
          (close fp)
        )
      )
    )
  )
)

(defun _ai_pt3 (pt)
  (list
    (float (car pt))
    (float (cadr pt))
    (if (caddr pt) (float (caddr pt)) 0.0)
  )
)

;; Cargar tipo de linea (CENTER, DASHED, HIDDEN, PHANTOM) de forma segura sin prompts
(defun _ai_load_ltype (ltname / doc lts ok)
  (if (and ltname (not (equal (strcase ltname) "CONTINUOUS")))
    (progn
      (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)))
      (setq lts (vla-get-Linetypes doc))
      (if (vl-catch-all-error-p (vl-catch-all-apply 'vla-Item (list lts ltname)))
        (progn
          (setq ok (vl-catch-all-apply 'vla-Load (list lts ltname "acadiso.lin")))
          (if (vl-catch-all-error-p ok)
            (vl-catch-all-apply 'vla-Load (list lts ltname "acad.lin"))
          )
        )
      )
    )
  )
)

;; 1) Capa segura (ActiveX, cero prompts). Acepta (_ai_layer "A-MUROS" 7) o (_ai_layer_lt "A-EJES" 1 "CENTER")
(defun _ai_layer (lname aci_color / doc layers lyr)
  (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)))
  (setq layers (vla-get-Layers doc))
  (setq lyr (vl-catch-all-apply 'vla-Item (list layers lname)))
  (if (vl-catch-all-error-p lyr)
    (setq lyr (vla-Add layers lname))
  )
  (if (and aci_color (numberp aci_color) (> aci_color 0) (< aci_color 256))
    (vl-catch-all-apply 'vla-put-Color (list lyr aci_color))
  )
  (vl-catch-all-apply 'vla-put-LayerOn (list lyr :vlax-true))
  (vl-catch-all-apply 'vla-put-Freeze (list lyr :vlax-false))
  (setvar "CLAYER" lname)
  lyr
)

(defun _ai_layer_lt (lname aci_color ltname / lyr)
  (setq lyr (_ai_layer lname aci_color))
  (if (and lyr ltname (> (strlen ltname) 0))
    (progn
      (_ai_load_ltype ltname)
      (vl-catch-all-apply 'vla-put-Linetype (list lyr ltname))
    )
  )
  lyr
)

;; 2) Linea rapida por entmake (devuelve ename)
(defun _ai_line (p1 p2)
  (entmakex
    (list
      '(0 . "LINE")
      (cons 10 (_ai_pt3 p1))
      (cons 11 (_ai_pt3 p2))
    )
  )
)

;; 3) Polilinea 2D por entmake: pts = '((x1 y1) (x2 y2) ...), closed_flag = T o nil (devuelve ename)
(defun _ai_pline (pts closed_flag / dxf)
  (setq dxf
    (list
      '(0 . "LWPOLYLINE")
      '(100 . "AcDbEntity")
      '(100 . "AcDbPolyline")
      (cons 90 (length pts))
      (cons 70 (if closed_flag 1 0))
    )
  )
  (foreach pt pts
    (setq dxf (append dxf (list (cons 10 (list (float (car pt)) (float (cadr pt)))))))
  )
  (entmakex dxf)
)

;; 4) Rectangulo cerrado por entmake (devuelve ename, listo para _ai_hatch o _.EXTRUDE)
(defun _ai_rect (p1 p2 / x1 y1 x2 y2)
  (setq x1 (float (car p1)) y1 (float (cadr p1))
        x2 (float (car p2)) y2 (float (cadr p2)))
  (_ai_pline (list (list x1 y1) (list x2 y1) (list x2 y2) (list x1 y2)) T)
)

;; 5) Circulo por entmake (devuelve ename)
(defun _ai_circle (center radius)
  (entmakex
    (list
      '(0 . "CIRCLE")
      (cons 10 (_ai_pt3 center))
      (cons 40 (float radius))
    )
  )
)

;; 6) Varilla / punto de acero relleno (circulo solido por LWPOLYLINE con bulge=1 y ancho=radio -> diametro exacto 2r)
(defun _ai_rebar (center radius / cx cy r)
  (setq cx (float (car center)) cy (float (cadr center))
        r (max (float radius) 0.003))
  (entmakex
    (list
      '(0 . "LWPOLYLINE")
      '(100 . "AcDbEntity")
      '(100 . "AcDbPolyline")
      '(90 . 2)
      '(70 . 1)
      (cons 43 r)
      (cons 10 (list (- cx (/ r 2.0)) cy))
      '(42 . 1.0)
      (cons 10 (list (+ cx (/ r 2.0)) cy))
      '(42 . 1.0)
    )
  )
)

;; 7) Achurado profesional por ActiveX (AR-CONC, EARTH, ANSI31, ANSI32, SOLID) sobre una polilinea cerrada
(defun _ai_hatch (boundary_ename pattern scale angle_deg / doc spc hatch obj loop_arr ok pat)
  (if boundary_ename
    (progn
      (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)))
      (setq spc (_ai_active_space doc))
      (setq obj (vl-catch-all-apply 'vlax-ename->vla-object (list boundary_ename)))
      (if (not (vl-catch-all-error-p obj))
        (progn
          (setq pat (if (and pattern (> (strlen pattern) 0)) (strcase pattern) "ANSI31"))
          ;; 1 = acHatchPatternTypePredefined (constante numerica segura en todas las versiones)
          (setq hatch (vl-catch-all-apply 'vla-AddHatch (list spc 1 pat :vlax-true)))
          (if (vl-catch-all-error-p hatch)
            (setq hatch (vl-catch-all-apply 'vla-AddHatch (list spc 1 "ANSI31" :vlax-true)))
          )
          (if (not (vl-catch-all-error-p hatch))
            (progn
              (setq loop_arr (vlax-make-safearray vlax-vbObject '(0 . 0)))
              (vlax-safearray-put-element loop_arr 0 obj)
              (vl-catch-all-apply 'vla-AppendOuterLoop (list hatch loop_arr))
              (if (and scale (numberp scale) (> scale 0.0) (not (equal pat "SOLID")))
                (vl-catch-all-apply 'vla-put-PatternScale (list hatch (float scale)))
              )
              (if (and angle_deg (numberp angle_deg) (not (equal pat "SOLID")))
                (vl-catch-all-apply 'vla-put-PatternAngle (list hatch (* (float angle_deg) (/ pi 180.0))))
              )
              (setq ok (vl-catch-all-apply 'vla-Evaluate (list hatch)))
              (if (vl-catch-all-error-p ok)
                (vl-catch-all-apply 'vla-Delete (list hatch))
              )
            )
          )
        )
      )
    )
  )
)

;; 8) Texto seguro por entmake (centrado por defecto; usa _ai_text_left para alineado a la izquierda)
(defun _ai_text (pt height txt / p3 h)
  (setq p3 (_ai_pt3 pt))
  (setq h (float (if (and height (numberp height) (> height 0.0)) height 0.15)))
  (entmakex
    (list
      '(0 . "TEXT")
      (cons 10 p3)
      (cons 11 p3)
      (cons 40 h)
      (cons 1 (if txt (vl-princ-to-string txt) ""))
      '(72 . 1)
      '(73 . 2)
    )
  )
)

(defun _ai_text_left (pt height txt / p3 h)
  (setq p3 (_ai_pt3 pt))
  (setq h (float (if (and height (numberp height) (> height 0.0)) height 0.12)))
  (entmakex
    (list
      '(0 . "TEXT")
      (cons 10 p3)
      (cons 40 h)
      (cons 1 (if txt (vl-princ-to-string txt) ""))
    )
  )
)

;; 9) Llamada tecnica / directriz (leader) sin prompts: punto origen p1, codo p2, hombro p3, texto y altura
(defun _ai_leader (p1 p2 p3 txt height / h tx_pt)
  (setq h (float (if (and height (numberp height) (> height 0.0)) height 0.10)))
  (_ai_rebar p1 (* h 0.22))
  (_ai_pline (list p1 p2 p3) nil)
  (if (>= (car p3) (car p2))
    (progn
      (setq tx_pt (list (+ (float (car p3)) (* h 0.45)) (- (float (cadr p3)) (* h 0.35))))
      (_ai_text_left tx_pt h txt)
    )
    (progn
      (setq tx_pt (list (- (float (car p3)) (* h 0.45)) (float (cadr p3))))
      (entmakex
        (list
          '(0 . "TEXT")
          (cons 10 (_ai_pt3 tx_pt))
          (cons 11 (_ai_pt3 tx_pt))
          (cons 40 h)
          (cons 1 (if txt (vl-princ-to-string txt) ""))
          '(72 . 2)
          '(73 . 2)
        )
      )
    )
  )
)

;; 10) Cota alineada profesional por ActiveX (horizontal, vertical o inclinada; cero prompts)
(defun _ai_dim (p1 p2 dim_pt / doc spc)
  (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)))
  (setq spc (_ai_active_space doc))
  (vl-catch-all-apply
    'vla-AddDimAligned
    (list
      spc
      (vlax-3d-point (_ai_pt3 p1))
      (vlax-3d-point (_ai_pt3 p2))
      (vlax-3d-point (_ai_pt3 dim_pt))
    )
  )
)

;; 11) Burbuja de eje arquitectonico (circulo + etiqueta centrada)
(defun _ai_grid_bubble (pt radius label)
  (_ai_circle pt radius)
  (_ai_text pt (* (float radius) 0.9) label)
)

;; Helper interno de rotacion 2D alrededor de un punto origen (local dx, dy -> WCS)
(defun _ai_rot_pt (orig ang_rad dx dy / ca sa)
  (setq ca (cos ang_rad) sa (sin ang_rad))
  (list
    (+ (float (car orig)) (- (* (float dx) ca) (* (float dy) sa)))
    (+ (float (cadr orig)) (+ (* (float dx) sa) (* (float dy) ca)))
    0.0
  )
)

;; 12) Insertar un bloque ya existente en el dibujo actual (cero prompts)
(defun _ai_insert_block (bname pt sx sy rot_deg / doc spc res rad)
  (if (and bname (tblsearch "BLOCK" bname))
    (progn
      (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)))
      (setq spc (_ai_active_space doc))
      (setq rad (* (float (if rot_deg rot_deg 0.0)) (/ pi 180.0)))
      (setq res
        (vl-catch-all-apply
          'vla-InsertBlock
          (list
            spc
            (vlax-3d-point (_ai_pt3 pt))
            bname
            (float (if (and sx (/= sx 0.0)) sx 1.0))
            (float (if (and sy (/= sy 0.0)) sy 1.0))
            1.0
            rad
          )
        )
      )
      (if (vl-catch-all-error-p res) nil res)
    )
    nil
  )
)

;; 13) Puerta arquitectonica abatible ejecutiva (pt bisagra, ancho, ang_deg muro, swing=1 izq / -1 der)
(defun _ai_door (pt width angle_deg swing / rad s w th j a1 a2)
  (setq rad (* (float (if angle_deg angle_deg 0.0)) (/ pi 180.0)))
  (setq s (if (and swing (< (float swing) 0.0)) -1.0 1.0))
  (setq w (max (float (if width width 0.90)) 0.30))
  (setq th (* w 0.05))
  (setq j (* w 0.055))
  ;; Marcos (jambas) en ambos extremos
  (_ai_pline (list (_ai_rot_pt pt rad 0.0 (- j)) (_ai_rot_pt pt rad j (- j)) (_ai_rot_pt pt rad j j) (_ai_rot_pt pt rad 0.0 j)) T)
  (_ai_pline (list (_ai_rot_pt pt rad (- w j) (- j)) (_ai_rot_pt pt rad w (- j)) (_ai_rot_pt pt rad w j) (_ai_rot_pt pt rad (- w j) j)) T)
  ;; Hoja de puerta abierta a 90 grados
  (_ai_pline
    (list
      (_ai_rot_pt pt rad 0.0 0.0)
      (_ai_rot_pt pt rad th 0.0)
      (_ai_rot_pt pt rad th (* s w))
      (_ai_rot_pt pt rad 0.0 (* s w))
    )
    T
  )
  ;; Arco de abatimiento 90 grados
  (if (> s 0.0)
    (setq a1 rad a2 (+ rad (/ pi 2.0)))
    (setq a1 (- rad (/ pi 2.0)) a2 rad)
  )
  (entmakex
    (list
      '(0 . "ARC")
      (cons 10 (_ai_pt3 pt))
      (cons 40 w)
      (cons 50 a1)
      (cons 51 a2)
    )
  )
)

;; 14) Ventana arquitectonica ejecutiva (pt inicio, ancho, espesor muro, ang_deg)
(defun _ai_window (pt width thickness angle_deg / rad w t2 g j)
  (setq rad (* (float (if angle_deg angle_deg 0.0)) (/ pi 180.0)))
  (setq w (max (float (if width width 1.20)) 0.30))
  (setq t2 (/ (max (float (if thickness thickness 0.15)) 0.02) 2.0))
  (setq g (* t2 0.28))
  (setq j (* w 0.045))
  ;; Contorno exterior del vano
  (_ai_pline
    (list
      (_ai_rot_pt pt rad 0.0 (- t2))
      (_ai_rot_pt pt rad w (- t2))
      (_ai_rot_pt pt rad w t2)
      (_ai_rot_pt pt rad 0.0 t2)
    )
    T
  )
  ;; Marcos laterales
  (_ai_line (_ai_rot_pt pt rad j (- t2)) (_ai_rot_pt pt rad j t2))
  (_ai_line (_ai_rot_pt pt rad (- w j) (- t2)) (_ai_rot_pt pt rad (- w j) t2))
  ;; Doble linea de canceleria / vidrio al centro
  (_ai_line (_ai_rot_pt pt rad j (- g)) (_ai_rot_pt pt rad (- w j) (- g)))
  (_ai_line (_ai_rot_pt pt rad j g) (_ai_rot_pt pt rad (- w j) g))
)

;; 15) Simbolo arquitectonico de Nivel de Piso Terminado (N.P.T. +0.00)
(defun _ai_level (pt label height / h r cx cy p_top p_bot p_lft p_rgt p_end)
  (setq h (max (float (if height height 0.12)) 0.04))
  (setq r (* h 0.85))
  (setq cx (float (car pt)) cy (float (cadr pt)))
  (setq p_top (list cx (+ cy r) 0.0)
        p_bot (list cx (- cy r) 0.0)
        p_lft (list (- cx r) cy 0.0)
        p_rgt (list (+ cx r) cy 0.0)
        p_end (list (+ cx (* r 6.2)) cy 0.0))
  (_ai_circle pt r)
  (_ai_line (list cx (- cy (* r 1.35))) (list cx (+ cy (* r 1.35))))
  (_ai_line (list (- cx (* r 1.35)) cy) p_end)
  ;; Dos cuadrantes opuestos rellenos con entidad SOLID (cero dependencias de hatch)
  (entmakex (list '(0 . "SOLID") (cons 10 (_ai_pt3 pt)) (cons 11 p_top) (cons 12 p_rgt) (cons 13 p_rgt)))
  (entmakex (list '(0 . "SOLID") (cons 10 (_ai_pt3 pt)) (cons 11 p_bot) (cons 12 p_lft) (cons 13 p_lft)))
  (_ai_text_left (list (+ cx (* r 1.55)) (+ cy (* h 0.25))) h (if label label "N.P.T. +0.00"))
)

;; 16) Simbolo arquitectonico minimalista de Norte
(defun _ai_north (pt radius / r cx cy p_n p_s p_e p_w p_mid)
  (setq r (max (float (if radius radius 0.40)) 0.10))
  (setq cx (float (car pt)) cy (float (cadr pt)))
  (setq p_n (list cx (+ cy r) 0.0)
        p_s (list cx (- cy r) 0.0)
        p_e (list (+ cx (* r 0.42)) (- cy (* r 0.25)) 0.0)
        p_w (list (- cx (* r 0.42)) (- cy (* r 0.25)) 0.0)
        p_mid (list cx (- cy (* r 0.05)) 0.0))
  (_ai_circle pt r)
  ;; Mitad derecha rellena + mitad izquierda delineada
  (entmakex (list '(0 . "SOLID") (cons 10 p_n) (cons 11 p_e) (cons 12 p_mid) (cons 13 p_mid)))
  (_ai_pline (list p_n p_w p_mid p_e p_n) nil)
  (_ai_line (list cx (+ cy (* r 1.0))) (list cx (+ cy (* r 1.25))))
  (_ai_line p_s (list cx (- cy (* r 1.2))))
  (_ai_text (list cx (+ cy (* r 1.55))) (* r 0.55) "N")
)

;; 17) Marca de corte arquitectonico (circulo + flecha direccional + letra)
(defun _ai_section_mark (pt angle_deg label radius / rad r p_tip p_b1 p_b2)
  (setq rad (* (float (if angle_deg angle_deg 0.0)) (/ pi 180.0)))
  (setq r (max (float (if radius radius 0.28)) 0.08))
  (_ai_circle pt r)
  (setq p_tip (_ai_rot_pt pt rad (* r 1.65) 0.0)
        p_b1  (_ai_rot_pt pt rad (* r 0.85) (* r 0.65))
        p_b2  (_ai_rot_pt pt rad (* r 0.85) (- (* r 0.65))))
  (entmakex (list '(0 . "SOLID") (cons 10 p_tip) (cons 11 p_b1) (cons 12 p_b2) (cons 13 p_b2)))
  (_ai_text pt (* r 0.9) (if label label "A"))
)

(defun _acad_ai_safe_run ( / *error* _doc _old_osmode _old_cmdecho _old_filedia _old_cmddia _undo_open _last_before _nxt _et _lim _ent _cnt _minx _miny _maxx _maxy _obj _p1 _p2 _ll _ur _bb_ok )
  (setq _doc (vla-get-ActiveDocument (vlax-get-acad-object)))
  (setq _old_osmode (getvar "OSMODE"))
  (setq _old_cmdecho (getvar "CMDECHO"))
  (setq _old_filedia (getvar "FILEDIA"))
  (setq _old_cmddia (getvar "CMDDIA"))
  (setq _undo_open nil)
  (setq _last_before (entlast))
  ;; Avanzar mas alla de subentidades (ATTRIB/VERTEX/SEQEND) si _last_before es bloque con atributos o polilinea compleja
  (if _last_before
    (progn
      (setq _nxt (entnext _last_before))
      (while (and _nxt (member (cdr (assoc 0 (entget _nxt))) '("ATTRIB" "VERTEX" "SEQEND")))
        (setq _last_before _nxt)
        (setq _nxt (entnext _nxt))
      )
    )
  )

  (defun *error* (msg / _elim)
    (setq _elim 0)
    (while (and (> (getvar "CMDACTIVE") 0) (< _elim 10))
      (vl-catch-all-apply 'command-s (list ""))
      (setq _elim (1+ _elim))
    )
    (if _undo_open
      (progn
        (setq _undo_open nil)
        (vl-catch-all-apply 'vla-EndUndoMark (list _doc))
      )
    )
    (if _old_osmode (setvar "OSMODE" _old_osmode))
    (if _old_cmdecho (setvar "CMDECHO" _old_cmdecho))
    (if _old_filedia (setvar "FILEDIA" _old_filedia))
    (if _old_cmddia (setvar "CMDDIA" _old_cmddia))
    (_acad_ai_write_status (strcat "ERROR|" (if msg msg "Error desconocido en AutoLISP")))
    (if (and msg
             (not (wcmatch (strcase msg) "*BREAK*,*CANCEL*,*EXIT*,*QUIT*")))
      (princ (strcat "\\n[AutoCAD IA] Error en ejecucion: " msg "\\n"))
    )
    (princ)
  )

  (setvar "CMDECHO" 0)
  (setvar "OSMODE" 0)
  (setvar "FILEDIA" 0)
  (setvar "CMDDIA" 0)
  (vl-catch-all-apply 'vla-StartUndoMark (list _doc))
  (setq _undo_open T)

  ;; --- Inicio del codigo generado ---
{indented_body}
  ;; --- Fin del codigo generado ---

  ;; Cerrar cualquier comando que hubiera quedado abierto (con limite seguro)
  (setq _lim 0)
  (while (and (> (getvar "CMDACTIVE") 0) (< _lim 10))
    (vl-catch-all-apply 'command-s (list ""))
    (setq _lim (1+ _lim))
  )

  (if _undo_open
    (progn
      (setq _undo_open nil)
      (vl-catch-all-apply 'vla-EndUndoMark (list _doc))
    )
  )
  (if _old_osmode (setvar "OSMODE" _old_osmode))
  (if _old_cmdecho (setvar "CMDECHO" _old_cmdecho))
  (if _old_filedia (setvar "FILEDIA" _old_filedia))
  (if _old_cmddia (setvar "CMDDIA" _old_cmddia))

  ;; Contar entidades nuevas reales (omitiendo subentidades ATTRIB/VERTEX/SEQEND) y calcular caja envolvente
  (setq _cnt 0 _minx nil _miny nil _maxx nil _maxy nil)
  (setq _ent (if _last_before (entnext _last_before) (entnext)))
  (while _ent
    (setq _et (cdr (assoc 0 (entget _ent))))
    (if (not (member _et '("ATTRIB" "VERTEX" "SEQEND")))
      (progn
        (setq _cnt (1+ _cnt))
        (setq _obj (vl-catch-all-apply 'vlax-ename->vla-object (list _ent)))
        (if (not (vl-catch-all-error-p _obj))
          (progn
            (setq _bb_ok (vl-catch-all-apply 'vla-GetBoundingBox (list _obj '_p1 '_p2)))
            (if (not (vl-catch-all-error-p _bb_ok))
              (progn
                (setq _ll (vlax-safearray->list _p1))
                (setq _ur (vlax-safearray->list _p2))
                (setq _minx (if _minx (min _minx (car _ll)) (car _ll)))
                (setq _miny (if _miny (min _miny (cadr _ll)) (cadr _ll)))
                (setq _maxx (if _maxx (max _maxx (car _ur)) (car _ur)))
                (setq _maxy (if _maxy (max _maxy (cadr _ur)) (cadr _ur)))
              )
            )
          )
        )
      )
    )
    (setq _ent (entnext _ent))
  )

  (if (and _minx _miny _maxx _maxy)
    (_acad_ai_write_status
      (strcat "OK|" (itoa _cnt) "|"
              (rtos _minx 2 4) "|" (rtos _miny 2 4) "|"
              (rtos _maxx 2 4) "|" (rtos _maxy 2 4))
    )
    (_acad_ai_write_status (strcat "OK|" (itoa _cnt)))
  )

  (princ (strcat "\\n[AutoCAD IA] Operacion completada (" (itoa _cnt) " objetos nuevos).\\n"))
  (princ)
)
(_acad_ai_safe_run)
(princ)
"""


def _cleanup_old_scripts(folder: Path) -> None:
    try:
        files = sorted(
            folder.glob("ai_exec_*"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old_file in files[MAX_STORED_SCRIPTS * 2 :]:
            try:
                old_file.unlink()
            except OSError:
                pass
    except Exception:
        pass


def _to_ascii_safe_path(path_obj: Path) -> str:
    """Convierte a ruta corta 8.3 en Windows si contiene acentos/no-ASCII (compatibilidad AutoCAD LISPSYS=0)."""
    raw = str(path_obj.resolve())
    try:
        raw.encode("ascii")
        return raw.replace("\\", "/")
    except UnicodeEncodeError:
        pass
    try:
        import ctypes
        parent = str(path_obj.parent.resolve())
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(parent, buf, len(buf))
        if n > 0 and n < len(buf):
            short_full = str(Path(buf.value) / path_obj.name)
            return short_full.replace("\\", "/")
    except Exception:
        pass
    return raw.replace("\\", "/")


def write_temp_lisp_script(raw_lisp: str) -> tuple[Path, Path, str]:
    """Valida, envuelve y guarda un script .lsp temporal y su ruta de archivo de estado."""
    ok, err = check_parentheses_balance(raw_lisp)
    if not ok:
        raise ValueError(err)

    temp_dir = get_temp_lisp_dir()
    _cleanup_old_scripts(temp_dir)

    stem = f"ai_exec_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    script_path = temp_dir / f"{stem}.lsp"
    result_path = temp_dir / f"{stem}_res.txt"

    result_lisp_path = _to_ascii_safe_path(result_path)
    wrapped = wrap_autolisp_safely(raw_lisp, result_lisp_path)
    script_path.write_text(wrapped, encoding="utf-8")

    lisp_path = _to_ascii_safe_path(script_path).replace('"', '\\"')
    load_command = f'(load "{lisp_path}")\n'
    return script_path, result_path, load_command
