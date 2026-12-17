;;; Red Panda CAD AI Assistant - Comando nativo REDPANDA para AutoCAD
;;; Se carga automaticamente desde RedPandaCADAI.bundle al iniciar AutoCAD.

(defun _rp_find_in_bundle (relpath / p base)
  (setq p (findfile relpath))
  (if (and p (findfile p))
    p
    (progn
      (setq base (getenv "APPDATA"))
      (setq p (if base (strcat base "\\Autodesk\\ApplicationPlugins\\RedPandaCADAI.bundle\\Contents\\" relpath) nil))
      (if (and p (findfile p))
        p
        (progn
          (setq base (getenv "ProgramData"))
          (setq p (if base (strcat base "\\Autodesk\\ApplicationPlugins\\RedPandaCADAI.bundle\\Contents\\" relpath) nil))
          (if (and p (findfile p))
            p
            (progn
              (setq base (getenv "ProgramFiles"))
              (setq p (if base (strcat base "\\Autodesk\\ApplicationPlugins\\RedPandaCADAI.bundle\\Contents\\" relpath) nil))
              (if (and p (findfile p)) p nil)
            )
          )
        )
      )
    )
  )
)

(defun _rp_find_exe ()
  (_rp_find_in_bundle "app\\RedPandaCADAI.exe")
)

(defun _rp_find_vbs ()
  (_rp_find_in_bundle "launch_redpanda.vbs")
)

(defun c:REDPANDA (/ exe vbs ok)
  (setq exe (_rp_find_exe))
  (setq ok nil)
  (if exe
    (progn
      (princ "\n[Red Panda AI] Abriendo Red Panda CAD AI Assistant...")
      ;; Comillas escapadas obligatorias cuando la ruta del usuario contiene espacios
      (setq ok (startapp (strcat "\"" exe "\"")))
    )
  )
  (if (not ok)
    (progn
      (setq vbs (_rp_find_vbs))
      (if vbs
        (progn
          (princ "\n[Red Panda AI] Abriendo Red Panda CAD AI Assistant...")
          (setq ok (startapp "wscript.exe" (strcat "\"" vbs "\"")))
        )
      )
    )
  )
  (if (not ok)
    (princ "\n[Red Panda AI] No se encontro RedPandaCADAI.exe. Ejecuta RedPanda_CAD_AI_Setup.exe.")
  )
  (princ)
)

(defun c:_REDPANDA () (c:REDPANDA))

(princ "\n[Red Panda AI] Plugin cargado. Escribe REDPANDA o usa el boton Red Panda AI en la barra superior.")
(princ)
