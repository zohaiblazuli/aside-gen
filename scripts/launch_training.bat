@echo off
REM ASIDE-L2 Training Launcher for Windows
REM This script launches the full training pipeline with QLoRA and taint consistency loss
REM
REM Usage:
REM   scripts\launch_training.bat
REM   scripts\launch_training.bat --resume_from_checkpoint experiments/checkpoints/aside_l2/checkpoint-500
REM
REM Author: ASIDE Trainer
REM Phase: 3 (Training Pipeline)

echo ================================================================================
echo ASIDE-L2 TRAINING LAUNCHER
echo ================================================================================
echo.

REM Set environment variables for reproducibility
set PYTHONHASHSEED=42
set CUBLAS_WORKSPACE_CONFIG=:4096:8

REM Check if Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found in PATH
    echo Please install Python or add it to your PATH
    pause
    exit /b 1
)

REM Check if CUDA is available
python -c "import torch; print('CUDA available:', torch.cuda.is_available())" 2>nul
if errorlevel 1 (
    echo WARNING: Could not verify CUDA availability
    echo Training may run on CPU (very slow)
)

echo.
echo Starting ASIDE-L2 training...
echo.
echo Configuration:
echo   - Config file: config.yaml
echo   - Output directory: experiments/checkpoints/aside_l2
echo   - Logs directory: experiments/logs/aside_l2
echo.
echo Training settings (from config.yaml):
echo   - Epochs: 3
echo   - Batch size: 1 (effective: 16 with gradient accumulation)
echo   - Learning rate: 2e-4
echo   - QLoRA: 4-bit quantization, rank=16
echo   - Taint loss weight: 0.1
echo.
echo Estimated training time: 10-12 hours on RTX 3060
echo.
echo ================================================================================
echo.

REM Parse command-line arguments
set RESUME_ARG=
if not "%1"=="" (
    if "%1"=="--resume_from_checkpoint" (
        set RESUME_ARG=--resume_from_checkpoint %2
        echo Resuming from checkpoint: %2
        echo.
    )
)

REM Change to project root directory
cd /d "%~dp0\.."

REM Run training
python src\train.py ^
    --config config.yaml ^
    --output_dir experiments\checkpoints\aside_l2 ^
    %RESUME_ARG%

REM Check exit code
if errorlevel 1 (
    echo.
    echo ================================================================================
    echo ERROR: Training failed!
    echo ================================================================================
    pause
    exit /b 1
) else (
    echo.
    echo ================================================================================
    echo SUCCESS: Training completed!
    echo ================================================================================
    echo.
    echo Checkpoints saved to: experiments\checkpoints\aside_l2
    echo Logs saved to: experiments\logs\aside_l2
    echo.
    echo Next steps:
    echo   1. Review training logs: tensorboard --logdir experiments\logs\aside_l2
    echo   2. Evaluate model: python src\evaluate.py --checkpoint experiments\checkpoints\aside_l2\checkpoint-best
    echo   3. Run security tests: python src\test_injection_attacks.py
    echo.
    pause
)
