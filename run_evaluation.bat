@echo off
REM ASIDE-Gen Evaluation Runner for Windows
REM Usage: run_evaluation.bat [quick|full|test]

echo ================================================================================
echo ASIDE-Gen GPT-2 Evaluation Runner
echo ================================================================================
echo.

if "%1"=="test" (
    echo Running setup test...
    python test_evaluation_setup.py
    goto :end
)

if "%1"=="quick" (
    echo Running QUICK evaluation (5-10 minutes)...
    echo.
    python src/evaluate_gpt2_quick.py
    goto :end
)

if "%1"=="full" (
    echo Running FULL evaluation (20-30 minutes)...
    echo.
    python src/evaluate_gpt2.py
    goto :end
)

REM Default: show menu
echo Choose evaluation type:
echo   1. Test setup (verify everything works)
echo   2. Quick evaluation (5-10 minutes)
echo   3. Full evaluation (20-30 minutes)
echo.
set /p choice="Enter choice (1-3): "

if "%choice%"=="1" (
    python test_evaluation_setup.py
) else if "%choice%"=="2" (
    python src/evaluate_gpt2_quick.py
) else if "%choice%"=="3" (
    python src/evaluate_gpt2.py
) else (
    echo Invalid choice. Exiting.
    goto :end
)

:end
echo.
echo ================================================================================
echo Evaluation complete!
echo ================================================================================
pause
