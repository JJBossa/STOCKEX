# STK-10C · Progreso

## A · Inventario

`origin/main` en `f8d83d3` incorpora STK-10B por el PR #25, incluida la migración 0031. La rama de trabajo parte de ese commit. Se revisaron los antecedentes STK-01A/B, STK-09B1A/B/C/D, STK-09B3, STK-10A y STK-10B y se inició la línea base en bases desechables.

El inventario se centra en identidad del navegador, permisos efectivos, ámbitos por objeto, API, archivos e integraciones. El código distingue las escrituras financieras protegidas, las rutas heredadas suspendidas y las excepciones CSRF que autentican por otro mecanismo. Se identificaron escrituras de notificaciones accesibles por GET y un autocompletado heredado que comprobaba solamente el inicio de sesión y podía devolver texto de excepciones. Las páginas privadas requieren asimismo una respuesta coherente cuando se restaura una pestaña de una sesión anterior.
