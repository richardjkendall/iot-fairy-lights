#!/bin/bash
# Fairy Lights Web Controller - Start Script

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${GREEN}Starting Fairy Lights Web Controller...${NC}"

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo -e "${RED}Error: Virtual environment not found!${NC}"
    echo "Please run: python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
    exit 1
fi

# Check if config exists
if [ ! -f "config.yaml" ]; then
    echo -e "${RED}Error: config.yaml not found!${NC}"
    echo "Please create config.yaml before starting the application"
    exit 1
fi

# Activate virtual environment and run
echo -e "${YELLOW}Activating virtual environment...${NC}"
source venv/bin/activate

echo -e "${GREEN}Starting Flask application...${NC}"
python app.py
