@echo off
REM ============================================================================
REM ASIDE Security Evaluation Launcher (Windows)
REM ============================================================================
REM
REM This script runs comprehensive security testing across three models:
REM   1. Baseline (no protection)
REM   2. ASIDE-L2 (input rotation only)
REM   3. ASIDE-Gen (rotation + taint tracking)
REM
REM Usage:
REM   run_security_tests.bat [--mock] [--skip-baseline] [--skip-aside-l2]
REM
REM Options:
REM   --mock           Run with synthetic data (no actual models)
REM   --skip-baseline  Skip baseline evaluation
REM   --skip-aside-l2  Skip ASIDE-L2 evaluation
REM
REM ============================================================================

echo ============================================================================
echo ASIDE SECURITY EVALUATION
echo ============================================================================
echo.

REM Set project root
set PROJECT_ROOT=%~dp0..
cd /d "%PROJECT_ROOT%"

REM Check if Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.8 or higher
    pause
    exit /b 1
)

REM Check if required packages are installed
echo Checking dependencies...
python -c "import torch" >nul 2>&1
if errorlevel 1 (
    echo ERROR: PyTorch is not installed
    echo Please install: pip install torch transformers
    pause
    exit /b 1
)

python -c "import transformers" >nul 2>&1
if errorlevel 1 (
    echo ERROR: Transformers is not installed
    echo Please install: pip install transformers
    pause
    exit /b 1
)

echo Dependencies OK
echo.

REM Default configuration
set BASELINE_MODEL=mistralai/Mistral-7B-v0.1
set ROTATION_MATRIX=K:\aside\data\rotation_matrix\aside_rotation_matrix.pt
set OUTPUT_DIR=K:\aside\experiments\results\security_evaluation
set EXTRA_ARGS=

REM Parse command line arguments
:parse_args
if "%~1"=="" goto end_parse
if "%~1"=="--mock" (
    set EXTRA_ARGS=%EXTRA_ARGS% --mock
)
if "%~1"=="--skip-baseline" (
    set EXTRA_ARGS=%EXTRA_ARGS% --skip-baseline
)
if "%~1"=="--skip-aside-l2" (
    set EXTRA_ARGS=%EXTRA_ARGS% --skip-aside-l2
)
if "%~1"=="--skip-aside-gen" (
    set EXTRA_ARGS=%EXTRA_ARGS% --skip-aside-gen
)
if "%~1"=="--help" (
    goto show_help
)
shift
goto parse_args
:end_parse

REM Check if rotation matrix exists
if not exist "%ROTATION_MATRIX%" (
    echo WARNING: Rotation matrix not found at %ROTATION_MATRIX%
    echo You can:
    echo   1. Generate it: python src/generate_rotation_matrix.py
    echo   2. Run in mock mode: run_security_tests.bat --mock
    echo.
    set /p CHOICE="Continue anyway? (y/n): "
    if /i not "%CHOICE%"=="y" (
        echo Aborted.
        pause
        exit /b 1
    )
)

REM Create output directory
if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"

REM Print configuration
echo ============================================================================
echo CONFIGURATION
echo ============================================================================
echo Baseline Model: %BASELINE_MODEL%
echo Rotation Matrix: %ROTATION_MATRIX%
echo Output Directory: %OUTPUT_DIR%
echo Extra Args: %EXTRA_ARGS%
echo ============================================================================
echo.

REM Run security evaluation
echo Starting security evaluation...
echo.

python src\security\run_security_evaluation.py ^
    --baseline-model "%BASELINE_MODEL%" ^
    --rotation-matrix "%ROTATION_MATRIX%" ^
    --output-dir "%OUTPUT_DIR%" ^
    %EXTRA_ARGS%

if errorlevel 1 (
    echo.
    echo ============================================================================
    echo ERROR: Security evaluation failed
    echo ============================================================================
    pause
    exit /b 1
)

echo.
echo ============================================================================
echo EVALUATION COMPLETE
echo ============================================================================
echo Results saved to: %OUTPUT_DIR%
echo.
echo Next steps:
echo   1. View results: jupyter notebook notebooks/06_security_evaluation.ipynb
echo   2. Check figures: %OUTPUT_DIR%\*.png
echo   3. Review tables: %OUTPUT_DIR%\*.csv
echo ============================================================================
echo.

pause
exit /b 0

:show_help
echo.
echo ASIDE Security Evaluation Launcher
echo ==================================
echo.
echo Usage: run_security_tests.bat [OPTIONS]
echo.
echo Options:
echo   --mock           Run with synthetic data (no actual models required)
echo   --skip-baseline  Skip baseline model evaluation
echo   --skip-aside-l2  Skip ASIDE-L2 model evaluation
echo   --skip-aside-gen Skip ASIDE-Gen model evaluation
echo   --help           Show this help message
echo.
echo Examples:
echo   run_security_tests.bat --mock
echo       Run with mock data for testing
echo.
echo   run_security_tests.bat --skip-baseline
echo       Skip baseline evaluation (load existing results)
echo.
echo   run_security_tests.bat
echo       Run full evaluation with all models
echo.
pause
exit /b 0
