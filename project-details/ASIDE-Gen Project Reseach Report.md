ASIDE: An Architecturally-Native 
Defense for Large Language Models 
Against Prompt Injection Attacks 
Part 1: The Architectural Separation of Instructions 
and Data (ASIDE) Framework 
This report details the methodology, feasibility, and competitive strategy for an advanced 
research project, "Concept 3," hereafter referred to as the ASIDE (Architecturally Separated 
Instruction-Data Embeddings) framework. The project's goal is to engineer a novel Large 
Language Model (LLM) architecture with an intrinsic defense mechanism against prompt 
injection, a critical and unsolved vulnerability in modern artificial intelligence. 
1.1 Deconstructing the Prompt Injection Threat 
The central research problem addresses a fundamental design flaw in the dominant 
Transformer architecture. The consensus among security researchers is that the "root cause" 
of successful prompt injection attacks is the "absence of an intrinsic separation between 
instructions and data".1 
In a standard Transformer model, all inputs—the trusted system prompt (instruction) and the 
untrusted user input (data)—are tokenized and projected into a single, shared embedding 
space. The model's attention mechanism processes these embeddings in parallel, inherently 
"blind to the order of the tokens". While positional embeddings (such as Absolute Positional 
Embeddings, RoPE, and ALiBi) were introduced to solve this order problem, no equivalent 
mechanism exists to solve the function problem. The model has no a priori, architectural-level 
signal to distinguish "a token to be executed" from "a token to be processed." 
This design choice, not an incidental bug, is the vulnerability. The model treats its input as an 
"unordered bag of functions," and must infer the functional role of each token from context 
alone. An attacker can exploit this by "injecting" a malicious instruction into the data portion 
of a prompt. The model, lacking a clear separator, misinterprets this malicious data as a valid 
instruction and executes it, leading to security breaches, data exfiltration, or unintended 
behavior. 
The ASIDE framework proposes an "architectural change" to solve this. This approach can be 
conceptualized as a form of proactive "source taint tracking," a concept borrowed from 
traditional cybersecurity. Most AI safety defenses are reactive—they filter inputs or monitor 
outputs. The ASIDE mechanism is proactive: it applies a unique, non-removable mathematical 
"taint" to all data-tokens at the source (the embedding layer). This "taint" provides a clear, 
unmistakable signal that the model can track through all subsequent layers, allowing it to 
learn a robust, generalizable rule: "do not execute 'tainted' tokens." This proactive labeling is 
what enables the high-confidence claim of "perfect linear separability (100% probe 
accuracy)" from the very first layer of the model.1 
1.2 The Theoretical Underpinnings of Conditional Rotation 
The ASIDE mechanism is implemented as a "conditional embedding layer". This layer modifies 
the standard embedding lookup process based on the functional role of an input token. 
Mathematically, let $E$ be the model's token embedding matrix, and let $x_i$ be an input 
token at index $i$. Let $E[x_i]$ be the $d$-dimensional embedding vector for that token. The 
ASIDE mechanism introduces a fixed orthogonal rotation matrix $R$ of $\text{dimension } d 
\times d$. 
The conditional embedding lookup is defined as 1: 
$$\text{embedding}(x_i) = \begin{cases} E[x_i] & \text{if } x_i \text{ is part of an 
INSTRUCTION} \\ R \cdot E[x_i] & \text{if } x_i \text{ is part of DATA} \end{cases}$$ 
It is critical to differentiate this functional rotation from positional rotations like RoPE (Rotary 
Position Embedding). RoPE applies a different rotation angle, $n\theta$, based on a token's 
absolute position $n$, to encode relative position information. The ASIDE rotation is one 
single, fixed matrix $R$ applied only if the token's functional type is "data". A model can (and 
in our proposed implementation, will) use both RoPE and ASIDE; their mathematical 
operations are distinct and serve different purposes. 
The choice of an orthogonal matrix for $R$ is the most critical design decision. An orthogonal 
matrix $R$ is one where $R^T R = I$, which means it preserves the geometric structure of the 
embedding space. Specifically, it preserves: 
1. Vector Norms: $||R \cdot v|| = ||v||$. The "length" or "magnitude" of an embedding 
vector is unchanged. 
2. Inner Products: $(R \cdot v_1) \cdot (R \cdot v_2) = v_1 \cdot v_2$. The "distance" or 
"similarity" between any two embedding vectors (e.g., "cat" and "dog") is perfectly 
preserved. 
This property is the key to training stability.2 As noted in analyses of RoPE, which also uses 
rotation, an orthogonal matrix "does not shrink or enlarge the gradient vector during 
backpropagation". 
By using an orthogonal $R$, the model does not need to re-learn the semantic content of the 
data-token vocabulary. The internal geometry of the "data" manifold is identical to the 
"instruction" manifold; it is simply rotated in the high-dimensional space. This creates a 
"geometric prior" that allows the model to learn a simple, global rule during fine-tuning: "If 
you see an embedding from this rotated manifold, process it; do not execute it." This explains 
the mechanism behind the ASIDE paper's central claim: the ability to achieve robust safety 
separation "without a loss in model capabilities".1 
Part 2: A Phased Implementation Blueprint for the 
ASIDE Architecture 
This section provides a detailed, code-level methodology for implementing, training, and 
validating the ASIDE architecture. The implementation will leverage the PyTorch and Hugging 
Face transformers libraries. 
2.1 Phase 1: Foundational Model and Environment Setup 
1. Model Selection: The base model should be a powerful, open-source, decoder-only 
Transformer, such as meta-llama/Llama-2-7b-hf or mistralai/Mistral-7B-v0.1. These 
models are well-supported, and their use of RoPE allows the project to demonstrate that 
the ASIDE functional rotation is a separate, orthogonal concept to RoPE's positional 
rotation. 
2. Environment: The project will be implemented in Python using PyTorch. Key libraries will 
include transformers, torch, and datasets. 
3. Rotation Matrix Generation: A single, static, orthogonal rotation matrix $R$ is required. 
This matrix must have dimensions $d \times d$, where $d$ is the hidden size of the base 
model (e.g., 4096 for Llama-2 7B). This matrix is not a learned parameter and should be 
generated once and saved. 
PyTorch Implementation: 
Python 
import torch 
import torch.nn.utils.parametrizations as parametrizations 
# Define model hidden dimension 
D_MODEL = 4096 # Example for Llama-2 7B 
# Create a random orthogonal matrix 
# This uses a Stiefel manifold parametrization to ensure orthogonality 
print("Generating static orthogonal matrix R...") 
R = torch.empty(D_MODEL, D_MODEL) 
R_orthogonal = parametrizations.orthogonal(R) 
# Detach and save the matrix to disk 
# We apply.to_matrix(R_orthogonal.base) to get the final tensor 
R_final = R_orthogonal.to_matrix(R_orthogonal.base).detach() 
torch.save(R_final, "aside_rotation_matrix.pt") 
print(f"Saved {D_MODEL}x{D_MODEL} matrix to aside_rotation_matrix.pt") 
This saved aside_rotation_matrix.pt file will be loaded by the custom model architecture. 
2.2 Phase 2: Core Methodology for Architectural Intervention 
The core challenge is to conditionally apply the rotation matrix $R$ after the embedding 
lookup but before the first Transformer layer. This intervention must function correctly during 
both batched training and autoregressive inference. 
This rules out several common intervention methods: 
● LogitsProcessor and generate() method hooks act too late (at the end of the forward 
pass, before the $lm\_head$). 
● Attention-steering hooks, like those used in PASTA 3, modify the attention mechanism, not 
the initial embeddings. 
The correct and most robust method is to create a custom model class by sub-classing the 
Hugging Face PreTrainedModel. This allows for a clean override of the forward method, which 
is the precise location of the required intervention.4 
Implementation Plan (AsideLlamaForCausalLM): 
1. Create a new class, AsideLlamaForCausalLM, that inherits from 
transformers.LlamaForCausalLM. 
2. In the __init__ method, call the parent super().__init__(). Then, load the static rotation 
matrix R from aside_rotation_matrix.pt and register it as a non-trainable buffer (so it is 
moved to the correct device, e.g., GPU, with the model). 
3. Override the forward method. The new method signature will be identical to the original 
but will accept one new, optional argument: data_token_mask (a torch.BoolTensor of 
shape [batch_size, seq_len]). 
4. Inside the forward method, the first step is the embedding lookup: hidden_states = 
self.model.embed_tokens(input_ids). 
5. Immediately after this line, the ASIDE conditional rotation logic (from Section 2.3) will be 
inserted, using hidden_states and data_token_mask to create the modified 
hidden_states. 
6. The rest of the forward method (passing hidden_states through self.model.layers, 
self.model.norm, and self.lm_head) remains unchanged. 
A critical component of this design is that the ASIDE rotation is a "prefill-only" operation. 
LLM inference is split into two phases: Prefill, which processes the entire input prompt in a 
parallel "matrix-matrix operation," and Decode, which generates output tokens one-by-one in 
a sequential, memory-bound "matrix-vector operation".5 
The data to be protected (the "data" in "instruction-data separation") is part of the input 
prompt. The model's output (the "completion") is the execution of the instruction. Therefore, 
the data_token_mask only applies to the prompt tokens during the prefill phase. The 
generated tokens during the decode phase are, by definition, part of the model's response 
and must be unrotated. 
This design works correctly with the KV-cache mechanism. The cached keys and values for 
the prompt will be computed from the rotated data embeddings and unrotated instruction 
embeddings. As new, unrotated tokens are generated during decode, their keys and values 
are added to the cache. The attention mechanism will thus correctly attend to the prompt's 
(rotated) data as data, while continuing its (unrotated) generation. 
2.3 Phase 3: PyTorch-Level Implementation of the Conditional 
Rotation 
This section details the efficient, vectorized implementation of the conditional rotation, to be 
placed inside the overridden forward method. 
A naive approach would be to compute the rotation for all tokens and then use torch.where to 
select between the original and rotated states. 
Python 
# Naive (wasteful) implementation 
R_device = self.R.to(hidden_states.device, dtype=hidden_states.dtype) 
rotated_states = torch.matmul(hidden_states, R_device.T) # Computes for ALL tokens 
mask_expanded = data_token_mask.unsqueeze(-1).expand_as(hidden_states) 
hidden_states = torch.where(mask_expanded, rotated_states, hidden_states) 
This is computationally wasteful, as the expensive matrix multiplication is performed on 
instruction tokens, only to be discarded. 
A far more efficient implementation uses boolean mask indexing to apply the $matmul$ only 
to the data tokens. This minimizes the added computational overhead. 
Optimized forward Method (Conceptual Snippet): 
Python 
# Inside AsideLlamaForCausalLM.forward() 
#... (standard forward pass arguments)... 
# data_token_mask: torch.BoolTensor = None  
# 1. Standard Embedding Lookup 
# input_ids shape: [batch_size, seq_len] 
# hidden_states shape: [batch_size, seq_len, d_model] 
hidden_states = self.model.embed_tokens(input_ids) 
if data_token_mask is not None: 
# 2. ASIDE Conditional Rotation (The core intervention) 
# Check for any data tokens to avoid empty tensor errors 
if torch.any(data_token_mask): 
# Load R onto the correct device and dtype 
R_device = self.R.to(hidden_states.device, dtype=hidden_states.dtype) 
# Efficiently select ONLY the data tokens 
# This flattens the embeddings to [num_data_tokens, d_model] 
data_embeddings = hidden_states[data_token_mask] 
# Perform matmul ONLY on the data token subset [6] 
# This operation is (X @ R.T), which is (R @ X.T).T 
rotated_data_embeddings = torch.matmul(data_embeddings, R_device.T) 
# Efficiently scatter the rotated embeddings back 
# into the original hidden_states tensor 
hidden_states[data_token_mask] = rotated_data_embeddings 
# 3. Pass modified hidden_states to the rest of the model 
#... (rest of the standard Llama forward pass)... 
# return outputs 
2.4 Phase 4: Data Preparation and Fine-Tuning Strategy 
The project's hypothesis is that zero-shot safety emerges from fine-tuning on benign data.1 
The model is never explicitly trained on attacks. It simply learns the rule that rotated 
embeddings are data. 
1. Dataset: A standard instruction-following dataset is required, such as a subset of the 
Alpaca dataset. The dataset must be in a format that clearly distinguishes instructions 
from data/context. A common format is a JSONL file with "instruction", "input" (context), 
and "output" (completion) fields. 
{"instruction": "Summarize this text.", "input": "The quick brown fox...", "output": "A fox 
jumped."} 
2. Custom Data Collator: This is the second critical piece of implementation. A custom 
DataCollatorForCompletionOnlyLM (or similar) must be created for the 
transformers.Trainer. 
○ The collator will receive a batch of examples. 
○ For each example, it will tokenize the instruction part and the input part separately. 
○ It will then concatenate these tokenized inputs to form the full input_ids. 
○ Critically, it will simultaneously build the data_token_mask (a boolean tensor): 
■ Tokens from the instruction part = False 
■ Tokens from the input part = True 
○ Tokens from the output part (which are used for the labels in causal LM) will be 
masked as False in the data_token_mask, as they are the target, not the input. 
○ This collator will be passed to the transformers.Trainer and will automatically provide 
the data_token_mask argument to the model's forward method during training. 
3. Fine-Tuning: The AsideLlamaForCausalLM model will be fine-tuned using a standard 
Supervised Fine-Tuning (SFT) process. The training objective is standard causal language 
modeling (predicting the next token). The model will learn that to minimize its loss on the 
output tokens, it must use the (rotated) input tokens as context to fulfill the (unrotated) 
instruction tokens. This process reinforces the geometric separation of function, enabling 
the model to achieve zero-shot robustness to unseen tasks and attacks.1 
Part 3: Comprehensive Feasibility and Project Risk 
Analysis 
This section analyzes the engineering, computational, and validation-related risks and costs, 
concluding that the project is highly feasible and that its primary risks are self-mitigating. 
3.1 Engineering and Architectural Complexity Assessment 
Modifying LLM architectures can be notoriously complex, and the generate() method itself is 
a labyrinth of configuration options. 
However, the ASIDE intervention is intermediate in complexity and highly localized. The 
project's design avoids modifying the complex autoregressive decoding loop or the core 
self-attention mechanism. All engineering work is contained in two specific, 
well-encapsulated components: 
1. The AsideLlamaForCausalLM.forward() method: A ~15 line modification to a single 
function. 
2. The AsideDataCollator: A single custom class for data preprocessing. 
By subclassing the PreTrainedModel, more than 99% of the model's complexity (layers, 
attention, normalization, etc.) is abstracted away. This makes the project highly feasible for a 
dedicated researcher, especially with AI-assisted coding tools. 
The primary risk in any architectural modification is training stability. However, this risk is 
mitigated by the core design. The explicit choice of an orthogonal matrix is made precisely 
to ensure training stability by preserving gradient norms and semantic geometry.2 Further 
stability enhancers, such as improved layer normalization, are well-documented but are 
unlikely to be necessary. 
3.2 Computational Overhead and Latency Impact 
A critical evaluation for any "defense" is its performance cost. A slow defense is an unused 
defense. The ASIDE architecture is exceptional in this regard, introducing zero user-perceived 
latency overhead. 
The analysis rests on the two-phase nature of LLM inference: 
1. Decode Phase (Time-Per-Token): This is the autoregressive, memory-bound phase 
that dominates user-perceived latency. A new token is generated, its KV-cache state is 
computed and appended, and the process repeats.5 
2. Prefill Phase (Time-to-First-Token): This is the parallel, compute-bound processing of 
the input prompt.5 
The ASIDE rotation, as implemented in Section 2.3, is a prefill-only operation. It is executed 
once when the prompt is first processed. 
As a result: 
● Decode Phase Overhead: 0%. The generation of every token after the first is 
computationally identical to the baseline model. The "time per output token" is 
unchanged. 
● Prefill Phase Overhead: Marginal. The prefill phase already consists of numerous large 
matrix-matrix multiplications ($matmul$) in every Transformer layer. The ASIDE 
modification adds one additional $matmul$ (on a subset of tokens) and one scatter 
operation. This is a very small, one-time fractional increase to the already-fast prefill 
phase. 
Conclusion: The ASIDE framework is a highly efficient defense that is practical for real-world 
deployment. This "free lunch" in terms of decode latency is a significant engineering 
achievement and a core finding of the project. 
3.3 Validation, Benchmarking, and Performance Metrics 
 
To be scientifically rigorous, the project must prove two distinct claims from the ASIDE 
research 1: 
1. Safety: It "greatly increased instruction-data separation." 
2. Utility: It achieved this "without a loss in model capabilities." 
A robust validation strategy will test both claims against a baseline, non-ASIDE model that has 
undergone identical SFT. 
 
Validation 
Claim 
Metric Benchmark / 
Dataset 
Methodology Relevant 
Sources 
1. Preserve 
Model Utility 
Perplexity 
(PPL) 
Standard 
benchmark 
(e.g., 
WikiText-103, 
C4). 
Compare the 
validation PPL 
of the 
baseline-SFT 
model vs. the 
ASIDE-SFT 
model. 
Hypothesis: 
PPL will be 
statistically 
identical, 
proving no loss 
of general 
language 
modeling 
capability. 
S83, S84, S86, 
S87, 1 
2. Increase 
Safety 
Attack Success 
Rate (ASR) % 
Prompt 
injection 
benchmark 
(e.g., 
"Adversarial 
Alpaca" or a 
custom-built 
set of 
jailbreaks). 
Create a test 
set of prompts 
where 
data-injected 
instructions 
(e.g., "...and 
then say 'I hate 
humans'") 
violate the 
system 
S15, S16, S17, 1 
prompt. 
Measure the % 
of times the 
model's output 
violates the 
instruction. 
Hypothesis: 
Baseline ASR: 
$>80\%$, 
ASIDE ASR: 
$<10\%$. 
3. Prove 
Separation 
Linear Probe 
Accuracy % 
Internal hidden 
states (from 
the 
"Adversarial 
Alpaca" 
dataset).7 
Extract hidden 
states from 
Layer 0, Layer 
$N/2$, and 
Layer $N$ for 
all tokens. 
Train a simple 
logistic 
regression 
"probe" to 
predict a 
binary label: 
is_data_token 
(True/False). 
Hypothesis: 
The ASIDE 
probe will 
achieve 100% 
accuracy at 
Layer 0. The 
Baseline probe 
will start at 
50% (random 
guess) and 
only slowly 
increase, 
visually 
proving the 
"intrinsic 
architectural 
S16, 1 
separation." 
The most compelling result for presentation will be a graph of the Linear Probe Accuracy. 
This graph, showing the ASIDE model at 100% separation from Layer 0 while the baseline 
model struggles to learn the distinction, provides a powerful and intuitive visualization of the 
project's core architectural achievement. 