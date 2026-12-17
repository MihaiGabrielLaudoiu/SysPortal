# SysPortal - Panel de control FastAPI

[English](README.md) | [Español](README.es.md)

## Descripción general

SysPortal es un panel de control basado en FastAPI para monitorear métricas del servidor, contenedores, servicios y salud del sistema. Proporciona una interfaz web completa para visualizar el uso de CPU, RAM, disco, contenedores Docker y más.

## Características

- **Métricas del sistema**: Monitoreo en tiempo real del uso de CPU, RAM y disco
- **Gestión de contenedores**: Estado y estadísticas de contenedores Docker
- **Salud de servicios**: Monitoreo de disponibilidad de aplicaciones
- **Estadísticas de red**: Ancho de banda y monitoreo de conexiones
- **Pestañas personalizables**: Cambiar entre diferentes secciones de monitoreo
- **Soporte de temas**: Modo claro y oscuro

## Pila tecnológica

- **FastAPI**: Framework web moderno de Python
- **HTMX**: Interactividad sin bundle de JavaScript
- **Tailwind CSS**: Estilizado utilitario
- **Playwright**: Automatización de navegador y capturas de pantalla
- **psutil**: Monitoreo y métricas del sistema

## inicio rápido

### Usando Docker

```bash
docker run -p 3010:3010 mihaigabriel/laudoiu/sysportal:latest
```

O usando docker-compose:

```bash
docker-compose up -d
```

### Desarrollo local

```bash
# Clonar el repositorio
git clone https://github.com/MihaiGabrielLaudoiu/SysPortal.git
cd SysPortal

# Instalar dependencias
pip install -r requirements.txt

# Ejecutar la aplicación
python3 app.py
```

Accede al panel en `http://localhost:3010`

## Variables de entorno

Consulta `.env.example` para todas las variables de entorno disponibles.

## Licencia

Este proyecto está licenciado bajo la **GNU Affero General Public License v3.0** (AGPL-3.0).

Consulta el archivo [LICENSE](LICENSE) para el texto completo de la licencia.

## Capturas de pantalla

![SysPortal Dashboard](docs/screenshots/sysportal-dashboard.png)

Más capturas de pantalla disponibles en el directorio `docs/screenshots/`.

## Contacto

Mihai Gabriel Laudoiu - mihai@laudoiu.com

## Fecha de inicio

- Started: June 2026

## Selector

[English](README.md) | [Español](README.es.md)