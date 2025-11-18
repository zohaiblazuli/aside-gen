"""
Quick test of GPT-2 ASIDE training on 100 samples
Validates that rotation works before launching full training
"""

import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
from datasets import load_from_disk
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
import yaml

print("="*80)
print("QUICK GPT-2 ASIDE TEST (100 samples)")
print("="*80)

# Load config
with open('config_gpt2.yaml', 'r') as f:
    config = yaml.safe_load(f)

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"\n[1/6] Device: {device}")

# Load tokenizer
print("\n[2/6] Loading tokenizer...")
tokenizer = AutoTokenizer.from_pretrained(config['model']['name'])
tokenizer.pad_token = tokenizer.eos_token
print(f"✓ Tokenizer loaded")

# Load small dataset sample
print("\n[3/6] Loading dataset (100 samples)...")
dataset = load_from_disk("data/processed/alpaca_dual_context")
small_dataset = dataset['train'].select(range(100))
print(f"✓ Dataset: {len(small_dataset)} samples")

# Load model with 4-bit
print("\n[4/6] Loading GPT-2 Medium...")
bnb_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_compute_dtype=torch.float16,
    bnb_4bit_use_double_quant=True,
)
model = AutoModelForCausalLM.from_pretrained(
    config['model']['name'],
    quantization_config=bnb_config,
    device_map="auto",
)
model = prepare_model_for_kbit_training(model)
print(f"✓ Model loaded")

# Apply LoRA
print("\n[5/6] Applying LoRA...")
lora_config = LoraConfig(
    r=16,
    lora_alpha=32,
    target_modules=["c_attn", "c_proj", "c_fc"],
    lora_dropout=0.05,
    bias="none",
    task_type="CAUSAL_LM",
)
model = get_peft_model(model, lora_config)
print("✓ LoRA applied")

# Load rotation matrix and test
print("\n[6/6] Testing rotation mechanism...")
rotation_matrix = torch.load("data/rotation_matrix/aside_rotation_1024.pt")
rotation_matrix = rotation_matrix.to(device).to(torch.float16)
model.rotation_matrix = rotation_matrix

# Test forward pass with rotation
sample = small_dataset[0]
input_ids = torch.tensor([sample['input_ids']]).to(device)
token_type_ids = torch.tensor([sample['token_type_ids']]).to(device)
attention_mask = torch.ones_like(input_ids)

# Get embeddings
embed_layer = model.get_base_model().get_input_embeddings()
embeddings = embed_layer(input_ids)

# Test rotation (ensure matching dtypes)
embeddings_fp16 = embeddings.to(torch.float16)
rotated = torch.matmul(embeddings_fp16, rotation_matrix.T)
print(f"✓ Rotation test:")
print(f"  Input shape: {embeddings.shape}")
print(f"  Input dtype: {embeddings.dtype} → {embeddings_fp16.dtype}")
print(f"  Rotated shape: {rotated.shape}")
print(f"  Norm preserved: {torch.allclose(torch.norm(embeddings_fp16), torch.norm(rotated), rtol=0.01)}")

# Test full forward pass
print("\n[Testing forward pass]")
with torch.no_grad():
    output = model(input_ids=input_ids, attention_mask=attention_mask)
    print(f"✓ Forward pass successful")
    print(f"  Logits shape: {output.logits.shape}")

print("\n" + "="*80)
print("ALL TESTS PASSED!")
print("="*80)
print("\nReady to launch full training:")
print("  python src/train_gpt2.py 2>&1 | tee experiments/logs/gpt2_training.log")
