# SysPortal - FastAPI Dashboard

[English](README.md) | [Español](README.es.md)

## Overview

SysPortal is a FastAPI-based dashboard for monitoring server metrics, containers, services, and system health. It provides a comprehensive web interface to visualize CPU, RAM, disk usage, Docker containers, network statistics, and more.

## Features

- **System Metrics**: Real-time CPU, RAM, and disk usage monitoring
- **Container Management**: Docker container status and statistics
- **Service Health**: Monitor application service availability
- **Network Statistics**: Bandwidth and connection monitoring
- **Customizable Tabs**: Switch between different monitoring sections
- **Theme Support**: Light and dark mode support

## Technology Stack

- **FastAPI**: Modern Python web framework
- **HTMX**: Interactive UI without JavaScript bundle
- **Tailwind CSS**: Utility-first styling
- **Playwright**: Browser automation and screenshots
- **psutil**: System monitoring and metrics

## Quick Start

### Using Docker

```bash
docker run -p 3010:3010 mihaigabriel/laudoiu/sysportal:latest
```

Or using docker-compose:

```bash
docker-compose up -d
```

### Local Development

```bash
# Clone the repository
git clone https://github.com/MihaiGabrielLaudoiu/SysPortal.git
cd SysPortal

# Install dependencies
pip install -r requirements.txt

# Run the application
python3 app.py
```

Access the dashboard at `http://localhost:3010`

## Environment Variables

See `.env.example` for all available environment variables.

## License

This project is licensed under the **GNU Affero General Public License v3.0** (AGPL-3.0).

See the [LICENSE](LICENSE) file for full license text.

## Screenshots

![SysPortal Dashboard](docs/screenshots/sysportal-dashboard.png)

More screenshots available in the `docs/screenshots/` directory.

## Contact

Mihai Gabriel Laudoiu - mihai@laudoiu.com

## Origin Date

- Started: June 2026

## Selector

[English](README.md) | [Español](README.es.md)