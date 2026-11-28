#!/bin/bash
# Kubernetes deployment script for Fairy Lights Controller

set -e

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${GREEN}Deploying Fairy Lights Controller to Kubernetes${NC}"
echo ""

# Check if kubectl is available
if ! command -v kubectl &> /dev/null; then
    echo -e "${RED}Error: kubectl is not installed${NC}"
    exit 1
fi

# Check kubectl connection
if ! kubectl cluster-info &> /dev/null; then
    echo -e "${RED}Error: Cannot connect to Kubernetes cluster${NC}"
    echo "Make sure kubectl is configured and cluster is accessible"
    exit 1
fi

echo -e "${YELLOW}Current context:${NC}"
kubectl config current-context
echo ""

read -p "Continue with deployment? (y/n) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Deployment cancelled"
    exit 0
fi

echo ""
echo -e "${GREEN}Applying Kubernetes manifests...${NC}"
echo ""

# Apply ConfigMap
echo -e "${YELLOW}→ Applying ConfigMap...${NC}"
kubectl apply -f configmap.yaml

# Apply Secret (if exists)
if [ -f secret.yaml ]; then
    echo -e "${YELLOW}→ Applying Secret...${NC}"
    kubectl apply -f secret.yaml
else
    echo -e "${YELLOW}⚠ No secret.yaml found (optional)${NC}"
fi

# Apply Deployment
echo -e "${YELLOW}→ Applying Deployment...${NC}"
kubectl apply -f deployment.yaml

# Apply Service
echo -e "${YELLOW}→ Applying Service...${NC}"
kubectl apply -f service.yaml

# Apply Ingress
echo -e "${YELLOW}→ Applying Ingress...${NC}"
kubectl apply -f ingress.yaml

echo ""
echo -e "${GREEN}✓ Deployment complete!${NC}"
echo ""

# Wait for rollout
echo -e "${YELLOW}Waiting for deployment to be ready...${NC}"
kubectl rollout status deployment/fairy-lights-controller --timeout=60s

echo ""
echo -e "${GREEN}Deployment Status:${NC}"
kubectl get pods -l app=fairy-lights-controller
echo ""
kubectl get svc fairy-lights-controller
echo ""
kubectl get ingress fairy-lights-controller

echo ""
echo -e "${GREEN}Useful commands:${NC}"
echo "  View logs:       kubectl logs -l app=fairy-lights-controller -f"
echo "  Port forward:    kubectl port-forward svc/fairy-lights-controller 5002:80"
echo "  Restart:         kubectl rollout restart deployment/fairy-lights-controller"
echo "  Delete:          kubectl delete -f ."
echo ""
