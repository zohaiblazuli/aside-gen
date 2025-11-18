#!/bin/bash
# ASIDE-L2 Training Launcher for Linux/Mac
# This script launches the full training pipeline with QLoRA and taint consistency loss
#
# Usage:
#   bash scripts/launch_training.sh
#   bash scripts/launch_training.sh --resume_from_checkpoint experiments/checkpoints/aside_l2/checkpoint-500
#
# Author: ASIDE Trainer
# Phase: 3 (Training Pipeline)

set -e  # Exit on error

echo "================================================================================"
echo "ASIDE-L2 TRAINING LAUNCHER"
echo "================================================================================"
echo ""

# Set environment variables for reproducibility
export PYTHONHASHSEED=42
export CUBLAS_WORKSPACE_CONFIG=:4096:8

# Check if Python is available
if ! command -v python &> /dev/null; then
    echo "ERROR: Python not found in PATH"
    echo "Please install Python or add it to your PATH"
    exit 1
fi

# Check CUDA availability
python -c "import torch; print('CUDA available:', torch.cuda.is_available())" || {
    echo "WARNING: Could not verify CUDA availability"
    echo "Training may run on CPU (very slow)"
}

echo ""
echo "Starting ASIDE-L2 training..."
echo ""
echo "Configuration:"
echo "  - Config file: config.yaml"
echo "  - Output directory: experiments/checkpoints/aside_l2"
echo "  - Logs directory: experiments/logs/aside_l2"
echo ""
echo "Training settings (from config.yaml):"
echo "  - Epochs: 3"
echo "  - Batch size: 1 (effective: 16 with gradient accumulation)"
echo "  - Learning rate: 2e-4"
echo "  - QLoRA: 4-bit quantization, rank=16"
echo "  - Taint loss weight: 0.1"
echo ""
echo "Estimated training time: 10-12 hours on RTX 3060"
echo ""
echo "================================================================================"
echo ""

# Parse command-line arguments
RESUME_ARG=""
if [ "$1" == "--resume_from_checkpoint" ] && [ -n "$2" ]; then
    RESUME_ARG="--resume_from_checkpoint $2"
    echo "Resuming from checkpoint: $2"
    echo ""
fi

# Change to project root directory
cd "$(dirname "$0")/.."

# Run training
python src/train.py \
    --config config.yaml \
    --output_dir experiments/checkpoints/aside_l2 \
    $RESUME_ARG

# Check exit code
if [ $? -eq 0 ]; then
    echo ""
    echo "================================================================================"
    echo "SUCCESS: Training completed!"
    echo "================================================================================"
    echo ""
    echo "Checkpoints saved to: experiments/checkpoints/aside_l2"
    echo "Logs saved to: experiments/logs/aside_l2"
    echo ""
    echo "Next steps:"
    echo "  1. Review training logs: tensorboard --logdir experiments/logs/aside_l2"
    echo "  2. Evaluate model: python src/evaluate.py --checkpoint experiments/checkpoints/aside_l2/checkpoint-best"
    echo "  3. Run security tests: python src/test_injection_attacks.py"
    echo ""
else
    echo ""
    echo "================================================================================"
    echo "ERROR: Training failed!"
    echo "================================================================================"
    exit 1
fi
