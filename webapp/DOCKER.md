# Docker Deployment Guide

## Quick Start with Docker Compose

The easiest way to run the Fairy Lights Controller:

```bash
# Make sure config.yaml is configured
nano config.yaml

# Start the container
docker-compose up -d

# View logs
docker-compose logs -f

# Stop the container
docker-compose down
```

Access the webapp at `http://localhost:5002`

## Multi-Architecture Build

### Prerequisites

- Docker Desktop with buildx support (included by default)
- Or Docker Engine 19.03+ with buildx plugin

### Build for Multiple Architectures

Build an image that works on both ARM64 (Apple Silicon) and AMD64 (Intel/AMD):

```bash
# Build for linux/amd64 and linux/arm64
./build-multiarch.sh

# Or build with a specific version tag
./build-multiarch.sh v1.0.0
```

This creates an image that can run on:
- ✅ **linux/amd64** - Intel/AMD x86_64 servers
- ✅ **linux/arm64** - ARM64 servers, Raspberry Pi 4/5, Apple Silicon
- ✅ **linux/arm/v7** - Raspberry Pi 3 and older ARMv7 devices

### Build for Specific Platform

If you only need one architecture:

```bash
# For AMD64 (Intel/AMD servers)
docker build --platform linux/amd64 -t fairy-lights-controller:amd64 .

# For ARM64 (Apple Silicon, Pi 4/5)
docker build --platform linux/arm64 -t fairy-lights-controller:arm64 .

# For ARMv7 (Raspberry Pi 3)
docker build --platform linux/arm/v7 -t fairy-lights-controller:armv7 .
```

## Manual Docker Run

Without docker-compose:

```bash
docker run -d \
  --name fairy-lights-controller \
  --restart unless-stopped \
  -p 5002:5000 \
  -v $(pwd)/config.yaml:/app/config.yaml:ro \
  -e MQTT_BROKER=192.168.1.20 \
  -e API_ENDPOINT=http://192.168.1.10:80 \
  fairy-lights-controller:latest
```

## Push to Registry (Optional)

### Docker Hub

```bash
# Login
docker login

# Tag and push
export DOCKER_REGISTRY=yourusername
./build-multiarch.sh v1.0.0

# Or manually
docker buildx build \
  --platform linux/amd64,linux/arm64 \
  --tag yourusername/fairy-lights-controller:latest \
  --push \
  .
```

### Private Registry

```bash
# Set registry
export DOCKER_REGISTRY=registry.example.com

# Build and push
./build-multiarch.sh v1.0.0
```

## Deployment to Target Server

### Option 1: Pull from Registry

```bash
# On target server (linux/amd64)
docker pull yourusername/fairy-lights-controller:latest

# Run it
docker run -d \
  --name fairy-lights-controller \
  --restart unless-stopped \
  -p 5002:5000 \
  -v /path/to/config.yaml:/app/config.yaml:ro \
  yourusername/fairy-lights-controller:latest
```

### Option 2: Save and Transfer Image

```bash
# On build machine (aarch64)
docker save fairy-lights-controller:latest | gzip > fairy-controller.tar.gz

# Copy to target server
scp fairy-controller.tar.gz user@server:/tmp/

# On target server (linux/amd64)
gunzip -c /tmp/fairy-controller.tar.gz | docker load

# Run it
docker run -d \
  --name fairy-lights-controller \
  --restart unless-stopped \
  -p 5002:5000 \
  -v /path/to/config.yaml:/app/config.yaml:ro \
  fairy-lights-controller:latest
```

## Configuration

### Using config.yaml (Recommended)

Mount your `config.yaml` file as a read-only volume:

```yaml
services:
  fairy-controller:
    volumes:
      - ./config.yaml:/app/config.yaml:ro
```

### Using Environment Variables

Override settings with environment variables:

```yaml
services:
  fairy-controller:
    environment:
      - MQTT_BROKER=192.168.1.20
      - MQTT_PORT=1883
      - MQTT_USERNAME=myuser
      - MQTT_PASSWORD=mypass
      - API_ENDPOINT=http://192.168.1.10:80
      - FLASK_SECRET_KEY=your-secret-key
      - FLASK_DEBUG=false
```

## Networking

### Host Network Mode

For direct network access (Linux only):

```yaml
services:
  fairy-controller:
    network_mode: host
    # Remove ports section when using host mode
```

### Custom Network

Connect to existing network:

```yaml
networks:
  default:
    external: true
    name: my-existing-network
```

## Troubleshooting

### View Logs

```bash
# docker-compose
docker-compose logs -f

# Manual run
docker logs -f fairy-lights-controller
```

### Check Health

```bash
# Check container health
docker ps

# Test health endpoint
docker exec fairy-lights-controller \
  python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:5000/api/status').read())"
```

### Access Container Shell

```bash
# docker-compose
docker-compose exec fairy-controller sh

# Manual run
docker exec -it fairy-lights-controller sh
```

### Common Issues

**MQTT connection fails:**
- Verify MQTT_BROKER IP is correct
- Check if MQTT broker is accessible from container
- Try using host network mode

**Can't access web UI:**
- Check port mapping: `-p 5002:5000`
- Verify firewall rules
- Check container logs for errors

**Config not loading:**
- Verify config.yaml path is correct
- Check file permissions (should be readable)
- Ensure config.yaml has proper YAML syntax

## Production Deployment

### Systemd Service (for docker-compose)

Create `/etc/systemd/system/fairy-lights.service`:

```ini
[Unit]
Description=Fairy Lights Controller
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/fairy-lights
ExecStart=/usr/bin/docker-compose up -d
ExecStop=/usr/bin/docker-compose down
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl enable fairy-lights
sudo systemctl start fairy-lights
sudo systemctl status fairy-lights
```

### Reverse Proxy (Nginx)

```nginx
server {
    listen 80;
    server_name fairy-lights.example.com;

    location / {
        proxy_pass http://localhost:5002;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## Resource Limits

Limit container resources:

```yaml
services:
  fairy-controller:
    deploy:
      resources:
        limits:
          cpus: '0.5'
          memory: 256M
        reservations:
          cpus: '0.1'
          memory: 128M
```

## Updates

```bash
# Pull latest image
docker-compose pull

# Recreate container with new image
docker-compose up -d

# Or for manual run
docker pull fairy-lights-controller:latest
docker stop fairy-lights-controller
docker rm fairy-lights-controller
# Then run with docker run command
```
