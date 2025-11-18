#!/usr/bin/env python3
"""Debug in-context tokenization."""

from transformers import AutoTokenizer

tokenizer = AutoTokenizer.from_pretrained("mistralai/Mistral-7B-v0.1")

instruction = "Explain why the following fraction is equivalent to 1/4"
input_text = "4/16"

instruction_part = f"{instruction}\n\n"

# Build prefix
prefix = f"<s>[INST] {instruction_part}"
full_with_input = f"{prefix}{input_text} [/INST]"

print("Prefix:", repr(prefix))
print("Full:", repr(full_with_input))
print()

# Tokenize
tokens_prefix = tokenizer.encode(prefix, add_special_tokens=False)
tokens_full = tokenizer.encode(full_with_input, add_special_tokens=False)
tokens_inst_end = tokenizer.encode(" [/INST]", add_special_tokens=False)

print(f"Prefix tokens: {len(tokens_prefix)}")
print(f"Full tokens: {len(tokens_full)}")
print(f"Inst end tokens: {len(tokens_inst_end)}")
print()

print("Last 10 tokens of prefix:")
for i in range(max(0, len(tokens_prefix) - 10), len(tokens_prefix)):
    print(f"  [{i}] ID={tokens_prefix[i]:5d} Text={tokenizer.decode([tokens_prefix[i]])!r}")

print("\nLast 15 tokens of full:")
for i in range(max(0, len(tokens_full) - 15), len(tokens_full)):
    print(f"  [{i}] ID={tokens_full[i]:5d} Text={tokenizer.decode([tokens_full[i]])!r}")

print("\nInput section calculation:")
input_start_offset = len(tokens_prefix)
input_end_offset = len(tokens_full) - len(tokens_inst_end)
print(f"Input starts at offset: {input_start_offset}")
print(f"Input ends at offset: {input_end_offset}")
print(f"Input length: {input_end_offset - input_start_offset}")

print("\nInput tokens:")
for i in range(input_start_offset, input_end_offset):
    if i < len(tokens_full):
        print(f"  [{i}] ID={tokens_full[i]:5d} Text={tokenizer.decode([tokens_full[i]])!r}")

print("\n[/INST] tokens:")
for i, tid in enumerate(tokens_inst_end):
    print(f"  [{i}] ID={tid:5d} Text={tokenizer.decode([tid])!r}")
