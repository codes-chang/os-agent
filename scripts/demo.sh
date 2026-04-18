#!/bin/bash
# Demo script for OS Agent
#
# This script demonstrates the capabilities of the Operating System
# Intelligent Agent for Linux server management.
#
# Usage: ./demo.sh [--scenario <name>] [--list] [--help]
#
# Options:
#   --scenario <name>  Run a specific demo scenario
#   --list             List all available scenarios
#   --help             Show this help message

set -e

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SCENARIOS_FILE="$SCRIPT_DIR/demo_scenarios.yaml"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Default values
SCENARIO=""

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --scenario)
            SCENARIO="$2"
            shift 2
            ;;
        --list)
            echo -e "${CYAN}Available demo scenarios:${NC}"
            grep -E "^  [a-z_]+:" "$SCENARIOS_FILE" | sed 's/:$//' | sed 's/^/  - /'
            exit 0
            ;;
        --help)
            echo "Demo script for OS Agent"
            echo ""
            echo "Usage: $0 [--scenario <name>] [--list] [--help]"
            echo ""
            echo "Options:"
            echo "  --scenario <name>  Run a specific demo scenario"
            echo "  --list             List all available scenarios"
            echo "  --help             Show this help message"
            echo ""
            echo "Examples:"
            echo "  $0 --scenario disk_monitor"
            echo "  $0 --scenario safety_critical"
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Check if Python is available
if ! command -v python &> /dev/null; then
    echo -e "${RED}Error: Python is not installed or not in PATH${NC}"
    exit 1
fi

# Check if we're in a virtual environment
if [[ -z "$VIRTUAL_ENV" ]]; then
    echo -e "${YELLOW}Warning: Not in a virtual environment${NC}"
    echo -e "${CYAN}Consider creating a virtual environment first:${NC}"
    echo "  python -m venv venv"
    echo "  source venv/bin/activate"
    echo ""
    read -p "Continue anyway? [y/N] " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

# Print header
print_header() {
    echo ""
    echo -e "${CYAN}╔══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${CYAN}║${NC}        ${GREEN}OS Agent - Linux System Management Demo${NC}         ${CYAN}║${NC}"
    echo -e "${CYAN}╚══════════════════════════════════════════════════════════════╝${NC}"
    echo ""
}

# Print section
print_section() {
    echo ""
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}  $1${NC}"
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
}

# Print info
print_info() {
    echo -e "${CYAN}ℹ${NC} $1"
}

# Print success
print_success() {
    echo -e "${GREEN}✓${NC} $1"
}

# Print warning
print_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

# Print error
print_error() {
    echo -e "${RED}✗${NC} $1"
}

# Check environment
check_environment() {
    print_section "Checking Environment"

    # Check Python version
    python_version=$(python --version 2>&1 | awk '{print $2}')
    print_info "Python version: $python_version"

    # Check if required packages are installed
    if python -c "import langgraph" 2>/dev/null; then
        print_success "LangGraph is installed"
    else
        print_warning "LangGraph is not installed"
        print_info "Install with: pip install -r requirements.txt"
    fi

    if python -c "import langchain_openai" 2>/dev/null; then
        print_success "LangChain OpenAI is installed"
    else
        print_warning "LangChain OpenAI is not installed"
    fi

    # Check for .env file
    if [[ -f "$PROJECT_ROOT/.env" ]]; then
        print_success ".env file found"
    else
        print_warning ".env file not found"
        print_info "Copy .env.example to .env and configure your API keys"
    fi
}

# Run a demo scenario
run_scenario() {
    local scenario_name=$1

    print_section "Running Scenario: $scenario_name"

    # Extract scenario from YAML
    local scenario_data=$(sed -n "/^  $scenario_name:/,/^  [a-z_]*:$/p" "$SCENARIOS_FILE" | head -n -1)

    if [[ -z "$scenario_data" ]]; then
        print_error "Scenario '$scenario_name' not found"
        print_info "Use --list to see available scenarios"
        exit 1
    fi

    # Parse and display scenario description
    local description=$(echo "$scenario_data" | grep "description:" | sed 's/.*description: //' | sed 's/"//g')
    echo -e "${CYAN}Description:${NC} $description"
    echo ""

    # Parse and run steps
    local in_steps=0
    while IFS= read -r line; do
        if [[ "$line" =~ ^[[:space:]]*steps: ]]; then
            in_steps=1
            continue
        fi

        if [[ $in_steps -eq 1 ]]; then
            if [[ "$line" =~ ^[[:space:]]*- ]]; then
                local step=$(echo "$line" | sed 's/^[[:space:]]*- //' | sed 's/"//g')
                print_info "Step: $step"
                echo ""
            fi
        fi
    done <<< "$scenario_data"

    print_info "To run this scenario interactively, start the agent:"
    echo "  python -m src.cli.main"
}

# Run interactive demo
run_interactive_demo() {
    print_section "Interactive Demo"

    print_info "Starting the OS Agent CLI..."
    echo ""

    cd "$PROJECT_ROOT"
    python -m src.cli.main --demo-mode
}

# Main execution
main() {
    print_header

    check_environment

    if [[ -n "$SCENARIO" ]]; then
        run_scenario "$SCENARIO"
    else
        print_section "Default Demo Flow"

        print_info "This demo will showcase the following capabilities:"
        echo ""
        echo "  1. Natural language intent parsing"
        echo "  2. Safety risk classification"
        echo "  3. Interactive confirmation for risky operations"
        echo "  4. Tool execution via SSH"
        echo "  5. Audit logging"
        echo "  6. Natural language response formatting"
        echo ""

        print_info "Start the agent to try these features:"
        echo "  ${GREEN}python -m src.cli.main${NC}"
        echo ""
        print_info "Or start the web interface:"
        echo "  ${GREEN}python -m src.api.main${NC}"
        echo ""
        print_info "Available demo scenarios:"
        echo "  ${GREEN}$0 --list${NC}"
    fi

    echo ""
    print_success "Demo setup complete"
}

# Run main
main
