@echo off
REM Installation script for LaTeX on Windows
REM This script helps you install MiKTeX for compiling the research paper

echo ========================================
echo ASIDE-Gen Research Paper - LaTeX Setup
echo ========================================
echo.
echo This script will help you install LaTeX (MiKTeX) to compile the research paper.
echo.
echo Option 1: Install MiKTeX (Recommended)
echo -----------------------------------------
echo 1. Download MiKTeX from: https://miktex.org/download
echo 2. Run the installer (basic-miktex-x64.exe)
echo 3. During installation, select "Install missing packages on-the-fly: Yes"
echo 4. After installation, restart this command prompt
echo 5. Run: compile_paper.bat
echo.
echo Option 2: Use Overleaf (Online - Easiest)
echo ------------------------------------------
echo 1. Go to https://www.overleaf.com
echo 2. Create a free account
echo 3. Upload ASIDE_Gen_Research_Paper.tex and references.bib
echo 4. Upload all PNG files from the figures folder
echo 5. Click "Recompile" to generate PDF
echo.
echo Option 3: Install via Chocolatey (Advanced)
echo -------------------------------------------
echo If you have Chocolatey package manager installed:
echo   choco install miktex
echo.
echo ========================================
echo.
pause

REM Check if MiKTeX is already installed
where pdflatex >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    echo MiKTeX is already installed!
    echo You can now run: compile_paper.bat
) else (
    echo MiKTeX is not installed yet.
    echo Please follow one of the options above.
)
echo.
pause
