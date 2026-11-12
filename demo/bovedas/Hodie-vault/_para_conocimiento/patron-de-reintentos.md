---
fecha: {{HOY-3}}
tipo: leccion
---
# Patrón de reintentos con espera creciente

Cuando una integración externa falla de forma intermitente, reintentar con esperas crecientes (1 s, 2 s, 4 s…) y un máximo de intentos evita saturar el servicio y deja trazas claras. Registrar siempre el último error y avisar al usuario cuando se agotan los intentos.
