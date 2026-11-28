# Kubernetes Deployment Guide

This directory contains Kubernetes manifests for deploying the Fairy Lights Controller.

## Quick Start

### 1. Update Configuration

Edit `configmap.yaml` to configure your MQTT broker, API endpoint, and devices:

```bash
nano configmap.yaml
```

Update these values:
- `mqtt.broker` - Your MQTT broker IP/hostname
- `api.endpoint` - Your API server URL
- `devices` - Your fairy lights devices with MAC addresses

### 2. Update Image

Edit `deployment.yaml` and update the image to point to your Docker registry:

```yaml
image: yourusername/fairy-lights-controller:latest
# Or
image: ghcr.io/yourusername/fairy-lights-controller:latest
```

### 3. Update Ingress

Edit `ingress.yaml` and set your domain:

```yaml
host: fairy-lights.example.com  # Change to your domain
```

### 4. Deploy

```bash
# Apply all manifests
kubectl apply -f .

# Or apply individually
kubectl apply -f configmap.yaml
kubectl apply -f deployment.yaml
kubectl apply -f service.yaml
kubectl apply -f ingress.yaml
```

### 5. Verify Deployment

```bash
# Check pods
kubectl get pods -l app=fairy-lights-controller

# Check service
kubectl get svc fairy-lights-controller

# Check ingress
kubectl get ingress fairy-lights-controller

# View logs
kubectl logs -l app=fairy-lights-controller -f
```

## Manifests

### configmap.yaml
- Contains application configuration (config.yaml)
- Update with your MQTT broker, API endpoint, and devices
- Mounted as read-only volume in the pod

### deployment.yaml
- Deploys the Fairy Lights Controller application
- Single replica (stateless, can be scaled if needed)
- Health checks configured (liveness and readiness probes)
- Resource limits: 128Mi-256Mi RAM, 100m-500m CPU
- Runs as non-root user (UID 1000)

### service.yaml
- ClusterIP service exposing port 80
- Routes traffic to pods on port 5000
- Used by Ingress for external access

### ingress.yaml
- External access to the application
- Configure with your domain name
- Supports TLS/SSL (commented out by default)
- nginx-ingress compatible annotations

### secret.yaml.example
- Template for Kubernetes secrets
- Flask secret key
- Optional: MQTT credentials
- Copy to `secret.yaml` and customize

## Configuration Options

### Using ConfigMap (Recommended)

The application reads configuration from `/app/config.yaml` mounted from the ConfigMap.

To update configuration:
```bash
kubectl edit configmap fairy-lights-config
kubectl rollout restart deployment fairy-lights-controller
```

### Using Environment Variables

You can override config values with environment variables in `deployment.yaml`:

```yaml
env:
- name: MQTT_BROKER
  value: "192.168.1.20"
- name: MQTT_PORT
  value: "1883"
- name: API_ENDPOINT
  value: "http://192.168.1.10:80"
- name: FLASK_SECRET_KEY
  valueFrom:
    secretKeyRef:
      name: fairy-lights-secrets
      key: flask-secret-key
```

### Using Secrets

For sensitive data like passwords and secret keys:

```bash
# Create secret from file
cp secret.yaml.example secret.yaml
nano secret.yaml  # Edit values
kubectl apply -f secret.yaml

# Or create from command line
kubectl create secret generic fairy-lights-secrets \
  --from-literal=flask-secret-key=$(python3 -c "import secrets; print(secrets.token_hex(32))") \
  --from-literal=mqtt-username=myuser \
  --from-literal=mqtt-password=mypass
```

Then uncomment the secret references in `deployment.yaml`.

## Access Methods

### Via Ingress (External Access)

```bash
# Update /etc/hosts or DNS
echo "YOUR_CLUSTER_IP fairy-lights.example.com" | sudo tee -a /etc/hosts

# Access via browser
http://fairy-lights.example.com
```

### Via Port Forward (Testing)

```bash
# Forward local port to service
kubectl port-forward svc/fairy-lights-controller 5002:80

# Access via browser
http://localhost:5002
```

### Via NodePort (Alternative)

Change service type in `service.yaml`:

```yaml
spec:
  type: NodePort
  ports:
  - port: 80
    targetPort: http
    nodePort: 30080  # Optional: specify port (30000-32767)
```

Then access via: `http://NODE_IP:30080`

### Via LoadBalancer (Cloud)

Change service type in `service.yaml`:

```yaml
spec:
  type: LoadBalancer
```

Get external IP:
```bash
kubectl get svc fairy-lights-controller
```

## SSL/TLS Setup

### Using cert-manager

1. Install cert-manager:
```bash
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.13.0/cert-manager.yaml
```

2. Create ClusterIssuer:
```yaml
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-prod
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: your-email@example.com
    privateKeySecretRef:
      name: letsencrypt-prod
    solvers:
    - http01:
        ingress:
          class: nginx
```

3. Update `ingress.yaml`:
```yaml
metadata:
  annotations:
    cert-manager.io/cluster-issuer: letsencrypt-prod
spec:
  tls:
  - hosts:
    - fairy-lights.example.com
    secretName: fairy-lights-tls
```

## Scaling

The application is stateless and can be scaled horizontally:

```bash
# Scale to 3 replicas
kubectl scale deployment fairy-lights-controller --replicas=3

# Or edit deployment.yaml
spec:
  replicas: 3
```

**Note:** Multiple replicas share the same MQTT connection. Each pod connects independently.

## Updating

### Update Configuration

```bash
# Edit configmap
kubectl edit configmap fairy-lights-config

# Restart pods to pick up changes
kubectl rollout restart deployment fairy-lights-controller
```

### Update Image

```bash
# Update deployment with new image
kubectl set image deployment/fairy-lights-controller \
  fairy-lights-controller=yourusername/fairy-lights-controller:v1.0.1

# Or edit deployment.yaml and apply
kubectl apply -f deployment.yaml
```

### Rolling Update

```bash
# Check rollout status
kubectl rollout status deployment/fairy-lights-controller

# View rollout history
kubectl rollout history deployment/fairy-lights-controller

# Rollback if needed
kubectl rollout undo deployment/fairy-lights-controller
```

## Monitoring

### Logs

```bash
# Tail logs
kubectl logs -l app=fairy-lights-controller -f

# Logs from specific pod
kubectl logs fairy-lights-controller-xxxxx-xxxxx

# Previous logs (if pod crashed)
kubectl logs fairy-lights-controller-xxxxx-xxxxx --previous
```

### Health Check

```bash
# Check pod status
kubectl get pods -l app=fairy-lights-controller

# Describe pod (shows events)
kubectl describe pod fairy-lights-controller-xxxxx-xxxxx

# Execute command in pod
kubectl exec -it fairy-lights-controller-xxxxx-xxxxx -- sh

# Check application status
kubectl exec -it fairy-lights-controller-xxxxx-xxxxx -- \
  curl localhost:5000/api/status
```

### Metrics

If you have metrics-server installed:

```bash
# Pod metrics
kubectl top pods -l app=fairy-lights-controller

# Node metrics
kubectl top nodes
```

## Troubleshooting

### Pod Not Starting

```bash
# Check pod events
kubectl describe pod fairy-lights-controller-xxxxx-xxxxx

# Common issues:
# - Image pull error: Wrong image name or registry auth needed
# - ConfigMap not found: Apply configmap.yaml first
# - Resource limits: Adjust requests/limits in deployment.yaml
```

### Image Pull Errors

```bash
# For private registries, create image pull secret
kubectl create secret docker-registry regcred \
  --docker-server=ghcr.io \
  --docker-username=YOUR_USERNAME \
  --docker-password=YOUR_TOKEN \
  --docker-email=YOUR_EMAIL

# Add to deployment.yaml
spec:
  imagePullSecrets:
  - name: regcred
```

### MQTT Connection Issues

```bash
# Check if MQTT broker is accessible from pod
kubectl exec -it fairy-lights-controller-xxxxx-xxxxx -- \
  nc -zv 192.168.1.20 1883

# Check logs for MQTT errors
kubectl logs -l app=fairy-lights-controller | grep -i mqtt
```

### Config Not Loading

```bash
# Verify configmap
kubectl get configmap fairy-lights-config -o yaml

# Check if volume is mounted
kubectl describe pod fairy-lights-controller-xxxxx-xxxxx

# View mounted config
kubectl exec -it fairy-lights-controller-xxxxx-xxxxx -- \
  cat /app/config.yaml
```

## Cleanup

```bash
# Delete all resources
kubectl delete -f .

# Or delete individually
kubectl delete ingress fairy-lights-controller
kubectl delete service fairy-lights-controller
kubectl delete deployment fairy-lights-controller
kubectl delete configmap fairy-lights-config
kubectl delete secret fairy-lights-secrets  # if created
```

## Production Checklist

- [ ] Update ConfigMap with real MQTT broker and API endpoint
- [ ] Update Deployment image to use registry path
- [ ] Create and apply Secret for sensitive data
- [ ] Update Ingress with your domain name
- [ ] Configure TLS/SSL with cert-manager
- [ ] Set resource limits appropriately
- [ ] Configure monitoring/alerting
- [ ] Test health checks
- [ ] Document access procedures
- [ ] Set up backup for ConfigMap/Secrets (if needed)

## Advanced

### Multiple Environments

Create separate manifests for dev/staging/prod:

```
k8s/
├── base/
│   ├── configmap.yaml
│   ├── deployment.yaml
│   ├── service.yaml
│   └── ingress.yaml
├── dev/
│   └── configmap.yaml  # Override for dev
├── staging/
│   └── configmap.yaml  # Override for staging
└── prod/
    └── configmap.yaml  # Override for prod
```

### Network Policies

Restrict traffic to/from pods:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: fairy-lights-controller
spec:
  podSelector:
    matchLabels:
      app: fairy-lights-controller
  policyTypes:
  - Ingress
  - Egress
  ingress:
  - from:
    - podSelector:
        matchLabels:
          app: ingress-nginx
    ports:
    - protocol: TCP
      port: 5000
  egress:
  - to:
    - podSelector: {}
    ports:
    - protocol: TCP
      port: 1883  # MQTT
    - protocol: TCP
      port: 80    # API
```

### Resource Quotas

Limit resources per namespace:

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: fairy-lights-quota
spec:
  hard:
    requests.cpu: "1"
    requests.memory: 512Mi
    limits.cpu: "2"
    limits.memory: 1Gi
    pods: "5"
```
