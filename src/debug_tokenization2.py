#!/usr/bin/env python3
"""Debug tokenization to understand boundaries."""

from transformers import AutoTokenizer

tokenizer = AutoTokenizer.from_pretrained("mistralai/Mistral-7B-v0.1")

instruction = "Explain why the following fraction is equivalent to 1/4"
input_text = "4/16"
output = "The fraction 4/16 is equivalent to 1/4 because both fractions represent the same value. A fraction can be simplified by dividing both the numerator and the denominator by a common factor. In this case, 4 is a common factor of both the numerator and the denominator of 4/16. When we divide both by 4, we get 4/4 = 1 and 16/4 = 4, so the simplified fraction is 1/4. Alternatively, we can think of this in terms of multiplication. For example, if we multiply the numerator and denominator of the fraction 1/4 by 4, we get (1x4)/(4x4), or 4/16. Since both fractions can be derived from the other through multiplication or division by the same number, they represent the same value and are equivalent."

# Build components
instruction_part = f"{instruction}\n\n"
input_part = input_text

print("Component tokenization:")
print("="*80)

print(f"\n1. Instruction part: {instruction_part!r}")
tokens_instruction = tokenizer.encode(instruction_part, add_special_tokens=False)
print(f"   Tokens: {len(tokens_instruction)}")
decoded = tokenizer.decode(tokens_instruction)
print(f"   Decoded: {decoded!r}")

print(f"\n2. Input part: {input_part!r}")
tokens_input = tokenizer.encode(input_part, add_special_tokens=False)
print(f"   Tokens: {len(tokens_input)}")
decoded = tokenizer.decode(tokens_input)
print(f"   Decoded: {decoded!r}")
for i, tid in enumerate(tokens_input):
    print(f"      [{i}] ID={tid:5d} Text={tokenizer.decode([tid])!r}")

print(f"\n3. ' [/INST] ':")
tokens_inst_end = tokenizer.encode(" [/INST] ", add_special_tokens=False)
print(f"   Tokens: {len(tokens_inst_end)}")
for i, tid in enumerate(tokens_inst_end):
    print(f"      [{i}] ID={tid:5d} Text={tokenizer.decode([tid])!r}")

# Test concatenation
print("\n" + "="*80)
print("Concatenation test:")
print("="*80)

concat = instruction_part + input_part
tokens_concat = tokenizer.encode(concat, add_special_tokens=False)
print(f"\nConcatenated: {concat!r}")
print(f"Tokens: {len(tokens_concat)}")
print(f"Expected: {len(tokens_instruction) + len(tokens_input)}")
print(f"Match: {len(tokens_concat) == len(tokens_instruction) + len(tokens_input)}")

print("\nLast few tokens of concatenation:")
for i in range(max(0, len(tokens_concat) - 10), len(tokens_concat)):
    print(f"   [{i}] ID={tokens_concat[i]:5d} Text={tokenizer.decode([tokens_concat[i]])!r}")
