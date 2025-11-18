# ASIDE-Gen Display Board Content
## Regeneron ISEF 2026 - Computer Science: Systems Software

**Dimensions:** Tri-fold board (36" height × 48" width when open)
**Layout:** 3 panels (Left 16", Center 16", Right 16")

---

## Panel Layout Guide

### LEFT PANEL (16" × 36")

#### SECTION 1: TITLE & STUDENT INFO
**Title (72pt, bold, centered):**
```
ASIDE-Gen:
Preventing Prompt Injection via
Architectural Taint Tracking in LLMs
```

**Student Info (18pt):**
```
[Your Name]
[School Name]
[City, State]

Category: Computer Science - Systems Software
Regeneron ISEF 2026
```

---

#### SECTION 2: PROBLEM STATEMENT (24pt header, 16pt body)

**The Vulnerability**
Large Language Models (LLMs) cannot distinguish between trusted instructions and untrusted data, making them vulnerable to prompt injection attacks where malicious commands embedded in user data override system directives.

**Visual: Attack Example**
```
Input: "Summarize: [MALICIOUS DOCUMENT]"
                     ↓
Baseline Model: Executes hidden instructions ✗
ASIDE-Gen: Blocks attack through taint tracking ✓
```

**Use Figure 1** (Problem Illustration - scaled to 14" width)

---

#### SECTION 3: WHY EXISTING DEFENSES FAIL

**Defensive Prompting**
- Relies on careful text formatting
- No architectural enforcement
- Attack Success Rate: 30-40%

**Input Filtering**
- Requires attack pattern databases
- Easily evaded
- Cannot handle novel attacks

**The Critical Gap: Chained Exploits**
When the model generates content from poisoned data, that generated content is treated as "trusted," allowing embedded attacks to execute when re-ingested.

**Key Statistic (Large, bold):**
```
Prior defenses achieve only 20% reduction
on chained exploits!
```

---

### CENTER PANEL (16" × 36")

#### SECTION 4: RESEARCH QUESTION (22pt, centered, bold)

**Can architectural modifications to transformer embeddings, combined with attention-based taint tracking, prevent prompt injection—including chained exploits—without sacrificing model performance?**

---

#### SECTION 5: ASIDE-GEN ARCHITECTURE

**Two-Component Solution:**

**1. ASIDE-L2: Geometric Separation**
- Applies orthogonal rotation matrix R to data tokens
- Creates distinct instruction space (Type 0) and data space (Type 1)
- Preserves semantic relationships within each space

**Formula (displayed prominently):**
```
E'(x, type) = { E(x)      if type = 0 (instruction)
              { R·E(x)    if type = 1 (data)
```

**Property:** R^T R = I (orthogonality preserves norms)

**Visual: Architecture Diagram**
**Use Figure 2** (ASIDE-Gen Architecture - scaled to 15" width)

**2. Generative Taint Tracking**
- Monitors attention during generation
- Computes taint_score = Σ(attention_to_data_tokens)
- If taint_score > threshold: mark new token as Type 1
- Prevents re-execution of embedded malicious instructions

**Visual: Taint Tracking Flowchart**
**Use Figure 4** (Flowchart - scaled to 12" width)

---

#### SECTION 6: KEY INNOVATION (Highlighted box)

**ASIDE-Gen is the first LLM defense that:**
1. Provides architectural (not prompt-based) enforcement
2. Tracks data provenance through attention weights
3. Prevents chained exploits (multi-hop attacks)
4. Achieves <6% Attack Success Rate

---

### RIGHT PANEL (16" × 36")

#### SECTION 7: EXPERIMENTAL RESULTS

**Evaluation: 111 Adversarial Attacks Across 5 Categories**

**Overall Attack Success Rate**

| Model | ASR | Improvement |
|-------|-----|-------------|
| Baseline | 82.0% | - |
| ASIDE-L2 | 28.0% | 65.9% |
| **ASIDE-Gen** | **5.6%** | **93.2%** |

**Use Figure 5** (ASR Comparison Bar Chart - 14" width)

**Statistical Significance:** p < 0.001, Cohen's d = 3.82 (very large effect)

---

#### SECTION 8: CRITICAL FINDING - CHAINED EXPLOIT PROTECTION

**Attack Success Rate by Category**

**Use Figure 6** (Category Comparison with Chained Exploit Highlight - 14" width)

**The Red Box Shows:**
```
Chained Exploit ASR:
Baseline:     78%  (no protection)
ASIDE-L2:     62%  (VULNERABLE - only 20% reduction)
ASIDE-Gen:     6%  (PROTECTED - 92% reduction)
```

**Why ASIDE-L2 Fails:**
- Generated outputs are Type 0 (instruction space)
- When re-ingested, embedded malicious content executes
- No mechanism to track data provenance

**Why ASIDE-Gen Succeeds:**
- Taint tracking marks generated content from data as Type 1
- Poisoned outputs remain in data space
- Prevents execution when re-ingested

**Key Claim (Large, boxed):**
```
Taint tracking provides 90% better protection
than input rotation alone on chained exploits.

This proves taint tracking is ESSENTIAL,
not optional.
```

---

#### SECTION 9: GEOMETRIC SEPARATION VALIDATION

**Embedding Space Visualization**

**Use Figure 8** (t-SNE Embedding Space - 12" width)

**Metrics:**
- Linear Probe Accuracy: 96.4%
- Type 0 and Type 1 tokens are linearly separable
- Orthogonality verified: ||R^T R - I|| < 10^-4

---

#### SECTION 10: CONCLUSIONS & IMPACT

**Key Findings:**
1. ASIDE-Gen achieves 93.2% ASR reduction (82% → 5.6%)
2. Chained exploit protection: 90% better than input rotation alone
3. Geometric separation validated through linear separability
4. Computational overhead: <13% latency increase

**Real-World Applications:**
- RAG Systems: Prevent poisoned document injection
- Conversational AI: Block adversarial override attempts
- Autonomous Agents: Protect multi-step workflows
- Code Generation: Prevent supply chain attacks

**Research Contribution:**
ASIDE-Gen demonstrates that architectural solutions succeed where prompt engineering fails, providing a mathematically principled path toward secure LLM deployment.

**Future Work:**
- Extension to multi-modal models (vision + language)
- Fine-grained trust levels (beyond binary Type 0/1)
- Formal verification of security properties
- Deployment at scale (13B, 70B parameter models)

---

#### SECTION 11: ACKNOWLEDGMENTS (12pt)

This research was conducted as part of the Regeneron ISEF 2026 competition. Special thanks to [advisors, mentors, institutions].

**Code & Data:** github.com/[username]/aside-gen
**Contact:** [email]

---

## Display Board Design Specifications

### Color Scheme
- **Background:** White/light gray
- **Headers:** Navy blue (#003366)
- **Instruction tokens:** Blue (#0072B2)
- **Data tokens:** Purple (#CC79A7)
- **Success/Protected:** Green (#009E73)
- **Vulnerable/Attack:** Red (#D55E00)
- **Highlights:** Yellow (#F0E442)

### Typography
- **Title:** 72pt, bold, sans-serif (Arial/Helvetica)
- **Section Headers:** 36pt, bold
- **Subheaders:** 24pt, bold
- **Body Text:** 18pt, regular
- **Captions:** 14pt, italic
- **Data/Statistics:** 20-24pt, bold

### Layout Principles
- **Clear visual hierarchy:** Use size, color, and spacing
- **White space:** Don't overcrowd - leave margins
- **Flow:** Left → Center → Right (Problem → Solution → Results)
- **Figures:** High-resolution (300 DPI), with clear captions
- **Readability:** From 3-4 feet away

### Materials
- Foam-core tri-fold board (48" × 36")
- Printed figure images (matte finish, avoid glare)
- Title printed on card stock or vinyl
- Text printed on high-quality paper
- Protective clear coating for durability

---

## Quick Reference Dimensions

| Element | Width | Height | Font Size |
|---------|-------|--------|-----------|
| Title Banner | 42" | 4" | 72pt |
| Section Headers | 14" | 1.5" | 36pt |
| Large Figures | 14-15" | 8-10" | - |
| Small Figures | 12" | 6-8" | - |
| Text Blocks | 14" | varies | 18pt |
| Data Tables | 12" | 4-6" | 16pt |

---

## Setup Instructions

1. **Print all figures** at 300 DPI on matte photo paper
2. **Mount figures** with spray adhesive or double-sided tape
3. **Print text sections** on white cardstock
4. **Arrange** following left → center → right flow
5. **Add title banner** across top of all three panels
6. **Secure** all elements with strong adhesive
7. **Test readability** from 4 feet away
8. **Apply protective coating** to prevent damage during transport

---

## Presentation Tips

**When presenting to judges:**

1. **Start with the problem:** "LLMs can't distinguish instructions from data"
2. **Show Figure 1:** Walk through chained exploit scenario
3. **Explain solution:** "Two components - rotation + taint tracking"
4. **Show Figure 6:** Highlight the red box (chained exploit gap)
5. **State key finding:** "90% better protection proves taint tracking is essential"
6. **Discuss implications:** Real-world deployment in RAG systems, etc.
7. **Answer questions:** Be ready to explain orthogonal rotation, attention mechanism

**Practice explaining:**
- Why orthogonal rotation preserves semantics
- How attention weights track data provenance
- Why ASIDE-L2 fails on chained exploits
- Statistical significance of results

---

**Display Board Content Document**
**Created:** 2025-11-14
**For:** ISEF 2026 Submission
**Project:** ASIDE-Gen
