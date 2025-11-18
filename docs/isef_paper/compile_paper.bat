@echo off
REM Batch script to compile ASIDE-Gen research paper to PDF

echo ========================================
echo Compiling ASIDE-Gen Research Paper
echo ========================================
echo.

REM Check if pdflatex is available
where pdflatex >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: pdflatex not found!
    echo Please install MiKTeX first by running: install_latex.bat
    pause
    exit /b 1
)

echo Step 1: First pdflatex pass...
pdflatex -interaction=nonstopmode ASIDE_Gen_Research_Paper.tex
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: First pdflatex pass failed. Check ASIDE_Gen_Research_Paper.log for details.
    pause
    exit /b 1
)

echo.
echo Step 2: Running bibtex for references...
bibtex ASIDE_Gen_Research_Paper
if %ERRORLEVEL% NEQ 0 (
    echo WARNING: bibtex encountered issues. Continuing anyway...
)

echo.
echo Step 3: Second pdflatex pass...
pdflatex -interaction=nonstopmode ASIDE_Gen_Research_Paper.tex

echo.
echo Step 4: Final pdflatex pass...
pdflatex -interaction=nonstopmode ASIDE_Gen_Research_Paper.tex

echo.
echo ========================================
echo Compilation Complete!
echo ========================================
echo.
echo Output PDF: ASIDE_Gen_Research_Paper.pdf
echo.

REM Check if PDF was created
if exist ASIDE_Gen_Research_Paper.pdf (
    echo SUCCESS: PDF generated successfully!
    echo Opening PDF...
    start ASIDE_Gen_Research_Paper.pdf
) else (
    echo ERROR: PDF was not generated. Check ASIDE_Gen_Research_Paper.log for errors.
)

echo.
pause
