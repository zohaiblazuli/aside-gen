#!/bin/bash
# ============================================================================
# ASIDE Security Evaluation Launcher (Unix/Linux/Mac)
# ============================================================================
#
# This script runs comprehensive security testing across three models:
#   1. Baseline (no protection)
#   2. ASIDE-L2 (input rotation only)
#   3. ASIDE-Gen (rotation + taint tracking)
#
# Usage:
#   ./run_security_tests.sh [--mock] [--skip-baseline] [--skip-aside-l2]
#
# Options:
#   --mock           Run with synthetic data (no actual models)
#   --skip-baseline  Skip baseline evaluation
#   --skip-aside-l2  Skip ASIDE-L2 evaluation
#
# ============================================================================

set -e  # Exit on error

echo "============================================================================"
echo "ASIDE SECURITY EVALUATION"
echo "============================================================================"
echo ""

# Set project root
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# Check if Python is available
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 is not installed or not in PATH"
    echo "Please install Python 3.8 or higher"
    exit 1
fi

# Check if required packages are installed
echo "Checking dependencies..."
python3 -c "import torch" 2>/dev/null || {
    echo "ERROR: PyTorch is not installed"
    echo "Please install: pip install torch transformers"
    exit 1
}

python3 -c "import transformers" 2>/dev/null || {
    echo "ERROR: Transformers is not installed"
    echo "Please install: pip install transformers"
    exit 1
}

echo "Dependencies OK"
echo ""

# Default configuration
BASELINE_MODEL="mistralai/Mistral-7B-v0.1"
ROTATION_MATRIX="K:/aside/data/rotation_matrix/aside_rotation_matrix.pt"
OUTPUT_DIR="K:/aside/experiments/results/security_evaluation"
EXTRA_ARGS=""

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --mock)
            EXTRA_ARGS="$EXTRA_ARGS --mock"
            shift
            ;;
        --skip-baseline)
            EXTRA_ARGS="$EXTRA_ARGS --skip-baseline"
            shift
            ;;
        --skip-aside-l2)
            EXTRA_ARGS="$EXTRA_ARGS --skip-aside-l2"
            shift
            ;;
        --skip-aside-gen)
            EXTRA_ARGS="$EXTRA_ARGS --skip-aside-gen"
            shift
            ;;
        --help)
            echo ""
            echo "ASIDE Security Evaluation Launcher"
            echo "=================================="
            echo ""
            echo "Usage: ./run_security_tests.sh [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --mock           Run with synthetic data (no actual models required)"
            echo "  --skip-baseline  Skip baseline model evaluation"
            echo "  --skip-aside-l2  Skip ASIDE-L2 model evaluation"
            echo "  --skip-aside-gen Skip ASIDE-Gen model evaluation"
            echo "  --help           Show this help message"
            echo ""
            echo "Examples:"
            echo "  ./run_security_tests.sh --mock"
            echo "      Run with mock data for testing"
            echo ""
            echo "  ./run_security_tests.sh --skip-baseline"
            echo "      Skip baseline evaluation (load existing results)"
            echo ""
            echo "  ./run_security_tests.sh"
            echo "      Run full evaluation with all models"
            echo ""
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Check if rotation matrix exists
if [ ! -f "$ROTATION_MATRIX" ]; then
    echo "WARNING: Rotation matrix not found at $ROTATION_MATRIX"
    echo "You can:"
    echo "  1. Generate it: python3 src/generate_rotation_matrix.py"
    echo "  2. Run in mock mode: ./run_security_tests.sh --mock"
    echo ""
    read -p "Continue anyway? (y/n): " CHOICE
    if [ "$CHOICE" != "y" ] && [ "$CHOICE" != "Y" ]; then
        echo "Aborted."
        exit 1
    fi
fi

# Create output directory
mkdir -p "$OUTPUT_DIR"

# Print configuration
echo "============================================================================"
echo "CONFIGURATION"
echo "============================================================================"
echo "Baseline Model: $BASELINE_MODEL"
echo "Rotation Matrix: $ROTATION_MATRIX"
echo "Output Directory: $OUTPUT_DIR"
echo "Extra Args: $EXTRA_ARGS"
echo "============================================================================"
echo ""

# Run security evaluation
echo "Starting security evaluation..."
echo ""

python3 src/security/run_security_evaluation.py \
    --baseline-model "$BASELINE_MODEL" \
    --rotation-matrix "$ROTATION_MATRIX" \
    --output-dir "$OUTPUT_DIR" \
    $EXTRA_ARGS

if [ $? -ne 0 ]; then
    echo ""
    echo "============================================================================"
    echo "ERROR: Security evaluation failed"
    echo "============================================================================"
    exit 1
fi

echo ""
echo "============================================================================"
echo "EVALUATION COMPLETE"
echo "============================================================================"
echo "Results saved to: $OUTPUT_DIR"
echo ""
echo "Next steps:"
echo "  1. View results: jupyter notebook notebooks/06_security_evaluation.ipynb"
echo "  2. Check figures: $OUTPUT_DIR/*.png"
echo "  3. Review tables: $OUTPUT_DIR/*.csv"
echo "============================================================================"
echo ""
