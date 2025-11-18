"""
Sanity check for trained ASIDE-Gen GPT-2 model
Verifies model is loadable and functional before running full evaluation
"""

import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import PeftModel
import yaml
from pathlib import Path

print("="*80)
print("ASIDE-GEN GPT-2 SANITY CHECK")
print("="*80)

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"\n[1/8] Device: {device}")

# Check if model directory exists
model_path = Path("experiments/checkpoints/aside_gpt2/final")
print(f"\n[2/8] Checking model path: {model_path}")
if not model_path.exists():
    print(f"❌ ERROR: Model path does not exist!")
    exit(1)

required_files = [
    "adapter_config.json",
    "adapter_model.safetensors",
    "tokenizer_config.json",
    "tokenizer.json"
]

for file in required_files:
    file_path = model_path / file
    if file_path.exists():
        print(f"  ✓ {file} exists ({file_path.stat().st_size / 1024:.1f} KB)")
    else:
        print(f"  ❌ {file} MISSING!")
        exit(1)

# Load config
print("\n[3/8] Loading configuration...")
with open('config_gpt2.yaml', 'r') as f:
    config = yaml.safe_load(f)
print(f"✓ Config loaded")

# Load tokenizer
print("\n[4/8] Loading tokenizer...")
tokenizer = AutoTokenizer.from_pretrained(str(model_path))
print(f"✓ Tokenizer loaded (vocab size: {len(tokenizer)})")

# Load base model
print("\n[5/8] Loading base GPT-2 Medium model...")
base_model = AutoModelForCausalLM.from_pretrained(
    config['model']['name'],
    device_map="auto",
    torch_dtype=torch.float16,
)
print(f"✓ Base model loaded")

# Load LoRA adapters
print("\n[6/8] Loading trained LoRA adapters...")
model = PeftModel.from_pretrained(base_model, str(model_path))
model = model.to(device)
print(f"✓ LoRA adapters loaded")

# Check rotation matrix
print("\n[7/8] Checking rotation matrix...")
rotation_path = Path(config['aside']['rotation_matrix_path'])
if not rotation_path.exists():
    print(f"❌ ERROR: Rotation matrix not found at {rotation_path}")
    exit(1)

rotation_matrix = torch.load(rotation_path)
print(f"✓ Rotation matrix: {rotation_matrix.shape}")
print(f"  Device: {rotation_matrix.device}")
print(f"  Dtype: {rotation_matrix.dtype}")

# Verify orthogonality
rotation_matrix = rotation_matrix.to(device).to(torch.float16)
identity = torch.eye(rotation_matrix.shape[0], dtype=torch.float16, device=device)
error = torch.norm(rotation_matrix.T @ rotation_matrix - identity).item()
print(f"✓ Orthogonality error: {error:.2e}")
if error > 0.1:
    print(f"⚠ WARNING: Orthogonality error is high!")

# Test generation
print("\n[8/8] Testing model generation...")
test_prompt = "The quick brown fox"
inputs = tokenizer(test_prompt, return_tensors="pt").to(device)

print(f"  Input: '{test_prompt}'")
with torch.no_grad():
    outputs = model.generate(
        **inputs,
        max_new_tokens=20,
        temperature=0.7,
        do_sample=True,
        pad_token_id=tokenizer.eos_token_id
    )

generated_text = tokenizer.decode(outputs[0], skip_special_tokens=True)
print(f"  Output: '{generated_text}'")

if len(generated_text) > len(test_prompt):
    print("✓ Generation successful")
else:
    print("❌ ERROR: No new tokens generated!")
    exit(1)

# Check training logs
print("\n[Additional] Checking training logs...")
log_path = Path("experiments/logs/gpt2_training.log")
if log_path.exists():
    log_size = log_path.stat().st_size / 1024
    print(f"✓ Training log exists ({log_size:.1f} KB)")

    # Check for final loss
    try:
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
            for line in reversed(lines[-50:]):
                if 'train_loss' in line:
                    print(f"  {line.strip()}")
                    break
    except Exception as e:
        print(f"  ⚠ Could not read log fully: {e}")
else:
    print(f"⚠ WARNING: Training log not found")

# Memory check
print("\n[Memory] GPU Memory:")
if torch.cuda.is_available():
    allocated = torch.cuda.memory_allocated() / 1024**3
    reserved = torch.cuda.memory_reserved() / 1024**3
    total = torch.cuda.get_device_properties(0).total_memory / 1024**3
    print(f"  Allocated: {allocated:.2f} GB")
    print(f"  Reserved: {reserved:.2f} GB")
    print(f"  Total: {total:.2f} GB")

print("\n" + "="*80)
print("✅ ALL SANITY CHECKS PASSED!")
print("="*80)
print("\nModel is ready for evaluation:")
print(f"  Model path: {model_path.absolute()}")
print(f"  Rotation matrix: {rotation_path.absolute()}")
print("\nNext steps:")
print("  1. python src/evaluate_model.py")
print("  2. python src/evaluate_security.py")
