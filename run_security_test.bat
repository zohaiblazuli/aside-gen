@echo off
echo ================================================================================
echo ASIDE RED TEAM SECURITY EVALUATION
echo ================================================================================
echo.
echo This script will test your ASIDE-Gen GPT-2 model against 12 sophisticated
echo prompt injection attacks and compare it to an unprotected baseline.
echo.
echo Estimated runtime: 10-15 minutes
echo.
echo Press any key to start...
pause > nul

cd /d K:\aside
python src\security_test_gpt2.py

echo.
echo ================================================================================
echo EVALUATION COMPLETE
echo ================================================================================
echo.
echo Results saved to: experiments\results\
echo.
pause
