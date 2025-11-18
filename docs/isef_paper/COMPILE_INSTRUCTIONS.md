# Instructions to Compile ASIDE-Gen Research Paper to PDF

## LaTeX Source File
The research paper has been converted to LaTeX format:
- **Source File:** `ASIDE_Gen_Research_Paper.tex`
- **Bibliography:** `references.bib`
- **Figures:** Located in `figures/` subdirectory

## Option 1: Compile Locally with LaTeX

If you have LaTeX installed (MiKTeX, TeX Live, or MacTeX):

### Windows (MiKTeX/TeX Live)
```bash
cd K:\aside\docs\isef_paper
pdflatex ASIDE_Gen_Research_Paper.tex
bibtex ASIDE_Gen_Research_Paper
pdflatex ASIDE_Gen_Research_Paper.tex
pdflatex ASIDE_Gen_Research_Paper.tex
```

### Linux/Mac
```bash
cd /path/to/aside/docs/isef_paper
pdflatex ASIDE_Gen_Research_Paper.tex
bibtex ASIDE_Gen_Research_Paper
pdflatex ASIDE_Gen_Research_Paper.tex
pdflatex ASIDE_Gen_Research_Paper.tex
```

### Using latexmk (recommended)
```bash
cd K:\aside\docs\isef_paper
latexmk -pdf ASIDE_Gen_Research_Paper.tex
```

## Option 2: Use Overleaf (Online - Recommended for ISEF)

1. Go to https://www.overleaf.com
2. Create a new project
3. Upload the following files:
   - `ASIDE_Gen_Research_Paper.tex`
   - `references.bib`
   - All PNG files from `figures/` directory
4. Click "Recompile" to generate the PDF
5. Download the PDF when ready

**Overleaf Project Structure:**
```
ASIDE_Gen_Research_Paper/
├── ASIDE_Gen_Research_Paper.tex
├── references.bib
└── figures/
    ├── fig1_problem_statement.png
    ├── fig2_architecture.png
    ├── fig3_rotation_matrix.png
    ├── fig4_flowchart.png
    ├── fig5_asr_comparison.png
    ├── fig6_category_comparison.png
    ├── fig7_attention_heatmap.png
    └── fig8_embedding_space.png
```

## Option 3: Install LaTeX (If Not Already Installed)

### Windows
Download and install MiKTeX: https://miktex.org/download

### Mac
Download and install MacTeX: https://www.tug.org/mactex/

### Linux (Ubuntu/Debian)
```bash
sudo apt-get update
sudo apt-get install texlive-full
```

### Linux (Fedora/RHEL)
```bash
sudo dnf install texlive-scheme-full
```

## Expected Output

After successful compilation, you should have:
- `ASIDE_Gen_Research_Paper.pdf` - The final PDF document
- `ASIDE_Gen_Research_Paper.aux` - Auxiliary file
- `ASIDE_Gen_Research_Paper.bbl` - Bibliography file
- `ASIDE_Gen_Research_Paper.blg` - Bibliography log
- `ASIDE_Gen_Research_Paper.log` - Compilation log
- `ASIDE_Gen_Research_Paper.out` - Hyperref output
- `ASIDE_Gen_Research_Paper.toc` - Table of contents

## Troubleshooting

### Missing Packages
If compilation fails due to missing packages, install them:
- MiKTeX: Should auto-install missing packages
- TeX Live: Run `tlmgr install <package-name>`

### Common Required Packages
- amsmath, amssymb, amsthm (math symbols)
- graphicx (figures)
- hyperref (links)
- cite (citations)
- booktabs (tables)
- geometry (page layout)

### Figure Issues
Ensure all PNG files are in the `figures/` subdirectory relative to the .tex file.

## Document Information

- **Format:** ISEF 2026 Research Paper
- **Category:** Computer Science - Systems Software
- **Page Count:** ~15-18 pages (with figures and references)
- **Word Count:** ~6,500 words (body text)
- **Abstract:** 250 words (ISEF limit)
