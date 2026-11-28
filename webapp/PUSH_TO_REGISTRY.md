# Push to Docker Registry - Quick Guide

## Docker Hub (Easiest)

### 1. Login to Docker Hub
```bash
docker login
# Enter your Docker Hub username and password
```

### 2. Build and Push
```bash
# Replace 'yourusername' with your Docker Hub username
./push-to-registry.sh yourusername

# Or with a version tag
./push-to-registry.sh yourusername v1.0.0
```

### 3. Pull on Target Server
```bash
docker pull yourusername/fairy-lights-controller:latest
docker run -d -p 5002:5000 -v /path/to/config.yaml:/app/config.yaml yourusername/fairy-lights-controller:latest
```

---

## GitHub Container Registry

### 1. Create GitHub Personal Access Token
1. Go to https://github.com/settings/tokens
2. Click "Generate new token (classic)"
3. Select scopes: `write:packages`, `read:packages`, `delete:packages`
4. Copy the token

### 2. Login to GitHub Registry
```bash
export CR_PAT=YOUR_TOKEN_HERE
echo $CR_PAT | docker login ghcr.io -u YOUR_GITHUB_USERNAME --password-stdin
```

### 3. Build and Push
```bash
./push-to-registry.sh ghcr.io/yourusername

# Or with version
./push-to-registry.sh ghcr.io/yourusername v1.0.0
```

### 4. Pull on Target Server
```bash
# Public repo
docker pull ghcr.io/yourusername/fairy-lights-controller:latest

# Private repo (need to login first)
echo $CR_PAT | docker login ghcr.io -u YOUR_GITHUB_USERNAME --password-stdin
docker pull ghcr.io/yourusername/fairy-lights-controller:latest
```

---

## Private Docker Registry

### 1. Login to Your Registry
```bash
docker login registry.example.com
# Or with credentials
docker login registry.example.com -u username -p password
```

### 2. Build and Push
```bash
./push-to-registry.sh registry.example.com/yourproject

# Or with version
./push-to-registry.sh registry.example.com/yourproject v1.0.0
```

### 3. Pull on Target Server
```bash
docker login registry.example.com
docker pull registry.example.com/yourproject/fairy-lights-controller:latest
```

---

## Manual Method (Using Environment Variable)

```bash
# Set registry
export DOCKER_REGISTRY=yourusername

# Build and push
./build-multiarch.sh v1.0.0

# The script will:
# - Build for linux/amd64 and linux/arm64
# - Tag as: yourusername/fairy-lights-controller:v1.0.0
# - Tag as: yourusername/fairy-lights-controller:latest
# - Push both tags to registry
```

---

## Advanced: Build Specific Platforms

### Only AMD64 (for x86_64 servers)
```bash
export DOCKER_PLATFORMS=linux/amd64
export DOCKER_REGISTRY=yourusername
./build-multiarch.sh v1.0.0
```

### Only ARM64 (for Raspberry Pi 4/5, Apple Silicon)
```bash
export DOCKER_PLATFORMS=linux/arm64
export DOCKER_REGISTRY=yourusername
./build-multiarch.sh v1.0.0
```

### All Platforms (default)
```bash
export DOCKER_PLATFORMS=linux/amd64,linux/arm64
export DOCKER_REGISTRY=yourusername
./build-multiarch.sh v1.0.0
```

---

## Verify Your Push

### Check on Docker Hub
Visit: https://hub.docker.com/r/yourusername/fairy-lights-controller/tags

### Check on GitHub
Visit: https://github.com/yourusername?tab=packages

### Check Locally
```bash
# Inspect the manifest
docker buildx imagetools inspect yourusername/fairy-lights-controller:latest

# Should show both platforms:
# - linux/amd64
# - linux/arm64
```

---

## Example Workflow

```bash
# 1. Make changes to code
nano app.py

# 2. Test locally
docker-compose up

# 3. Login to registry
docker login

# 4. Build and push
./push-to-registry.sh yourusername v1.0.1

# 5. Deploy on server
ssh user@server
docker pull yourusername/fairy-lights-controller:v1.0.1
docker stop fairy-lights-controller
docker rm fairy-lights-controller
docker run -d \
  --name fairy-lights-controller \
  --restart unless-stopped \
  -p 5002:5000 \
  -v /opt/fairy-lights/config.yaml:/app/config.yaml \
  yourusername/fairy-lights-controller:v1.0.1
```

---

## Troubleshooting

### "denied: requested access to the resource is denied"
- You're not logged in: `docker login`
- Wrong credentials
- Image name doesn't match your username

### "manifest unknown"
- Image hasn't been pushed yet
- Wrong image name or tag
- Check: `docker images | grep fairy`

### "no matching manifest for linux/amd64"
- Multi-arch build failed
- Try building single platform: `docker build --platform linux/amd64 .`

### Build is slow
- First build downloads base images
- Subsequent builds use cache and are faster
- Multi-arch builds build for multiple platforms (takes 2x time)

---

## Size Optimization

The image is approximately:
- **~150MB** compressed
- **~400MB** uncompressed

Includes:
- Python 3.11 slim base
- Flask and dependencies
- Application code
- No unnecessary packages
