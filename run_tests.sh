#!/bin/bash
# Bash script to run tests
# Usage: ./run_tests.sh [options]
# Examples:
#   ./run_tests.sh               # Run all tests
#   ./run_tests.sh --coverage    # Run with coverage
#   ./run_tests.sh --unit        # Run unit tests only
#   ./run_tests.sh --integration # Run integration tests only

# Colors
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
GREEN='\033[0;32m'
RED='\033[0;31m'
GRAY='\033[0;90m'
NC='\033[0m' # No Color

echo -e "${CYAN}🧪 iQAP Backend Test Runner${NC}"
echo -e "${CYAN}=============================${NC}"

# Default values
COVERAGE=false
HTML=false
VERBOSE=false
TEST_PATH=""

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --coverage|-c)
            COVERAGE=true
            shift
            ;;
        --html|-h)
            HTML=true
            shift
            ;;
        --unit|-u)
            TEST_PATH="tests/unit/"
            shift
            ;;
        --integration|-i)
            TEST_PATH="tests/integration/"
            shift
            ;;
        --verbose|-v)
            VERBOSE=true
            shift
            ;;
        --file|-f)
            TEST_PATH="$2"
            shift 2
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Build pytest command
PYTEST_CMD="pytest"

if [ "$VERBOSE" = true ]; then
    PYTEST_CMD="$PYTEST_CMD -vv"
else
    PYTEST_CMD="$PYTEST_CMD -v"
fi

# Add test path
if [ -n "$TEST_PATH" ]; then
    if [[ "$TEST_PATH" == *"unit"* ]]; then
        echo -e "${YELLOW} Running Unit Tests Only${NC}"
    elif [[ "$TEST_PATH" == *"integration"* ]]; then
        echo -e "${YELLOW}Running Integration Tests Only${NC}"
    else
        echo -e "${YELLOW}Running Tests in: $TEST_PATH${NC}"
    fi
    PYTEST_CMD="$PYTEST_CMD $TEST_PATH"
else
    echo -e "${YELLOW}Running All Tests${NC}"
fi

# Add coverage
if [ "$COVERAGE" = true ]; then
    echo -e "${GREEN}Coverage Reporting Enabled${NC}"
    PYTEST_CMD="$PYTEST_CMD --cov --cov-report=term-missing"
    
    if [ "$HTML" = true ]; then
        PYTEST_CMD="$PYTEST_CMD --cov-report=html"
        echo -e "${GREEN}📈 HTML Coverage Report will be generated${NC}"
    fi
fi

echo ""
echo -e "${GRAY}Executing: $PYTEST_CMD${NC}"
echo ""

# Run the command
eval $PYTEST_CMD
EXIT_CODE=$?

# If HTML coverage was generated, offer to open it
if [ "$COVERAGE" = true ] && [ "$HTML" = true ] && [ $EXIT_CODE -eq 0 ]; then
    echo ""
    echo -e "${GREEN}Tests completed successfully!${NC}"
    echo ""
    read -p "Open HTML coverage report? (Y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]] || [[ -z $REPLY ]]; then
        if [[ "$OSTYPE" == "linux-gnu"* ]]; then
            xdg-open htmlcov/index.html
        elif [[ "$OSTYPE" == "darwin"* ]]; then
            open htmlcov/index.html
        fi
    fi
elif [ $EXIT_CODE -eq 0 ]; then
    echo ""
    echo -e "${GREEN}All tests passed!${NC}"
else
    echo ""
    echo -e "${RED}Some tests failed${NC}"
    exit $EXIT_CODE
fi
