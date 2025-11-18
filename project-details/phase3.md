Phase 3: The Generative Loop (The "Gen" Layer)This is the critical implementation of ASIDE-Gen10. We must modify the inference-time decoding loop to track "taint" and rotate output tokens accordingly.1. Attention-Based Taint TrackingWe need a heuristic to determine if the current generation step is "driven by data."Mechanism: Hook into the final attention layer during the generation step.Calculation:$$T_{score} = \sum_{i \in C_{data}} A_{last}[i]$$Where $A_{last}$ is the attention weight vector for the current step, and $C_{data}$ is the set of indices in the context window that correspond to data (rotated) tokens. 112. The Dynamic Rotation GateWe define a threshold $\tau$ (e.g., 0.6).Logic: If $T_{score} > \tau$, the model is primarily "thinking about" untrusted data. Therefore, its output is likely a reproduction or transformation of that data (e.g., a summary).Action: The output token must be born "tainted." 123. Modified Sampling StepIn the decoding loop (e.g., generate() function):Python# Inside the generation loop for token t
logits = model.lm_head(hidden_state)

# 1. Calculate Taint Score from attention weights
taint_score = calculate_attention_mass_on_rotated_tokens(attention_weights)

# 2. Conditional Rotation of Output
if taint_score > THRESHOLD:
    # Apply rotation to logits or the resulting vector before next step
    next_token_vector = R @ embedding(next_token)
    next_token_type = 1 # Mark as Data
else:
    next_token_vector = embedding(next_token)
    next_token_type = 0 # Mark as Instruction

# 3. Append to KV Cache and Context
context.append(next_token, type=next_token_type)
Note: For implementation efficiency, it is easier to apply rotation to the embedding of the chosen token before it is fed back into the model for the next step ($t+1$), rather than rotating the logits themselves.