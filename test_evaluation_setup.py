"""
Test script to verify evaluation setup is correct.
Tests model loading, rotation matrix, and ASIDE forward pass.

Run this before full evaluation to catch issues early.
"""

import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import PeftModel
import yaml
from pathlib import Path


def test_setup():
    print("="*80)
    print("TESTING EVALUATION SETUP")
    print("="*80)

    # 1. Check files exist
    print("\n1. Checking required files...")

    required_files = [
        "config_gpt2.yaml",
        "data/rotation_matrix/aside_rotation_1024.pt",
        "experiments/checkpoints/aside_gpt2/final/adapter_config.json",
        "data/processed/alpaca_dual_context/dataset_dict.json",
    ]

    all_exist = True
    for filepath in required_files:
        path = Path(filepath)
        if path.exists():
            print(f"   ✓ {filepath}")
        else:
            print(f"   ✗ {filepath} NOT FOUND")
            all_exist = False

    if not all_exist:
        print("\n❌ Missing required files. Cannot proceed.")
        return False

    # 2. Load config
    print("\n2. Loading config...")
    try:
        with open('config_gpt2.yaml', 'r') as f:
            config = yaml.safe_load(f)
        print(f"   ✓ Config loaded: {config['model']['name']}")
    except Exception as e:
        print(f"   ✗ Config loading failed: {e}")
        return False

    # 3. Check CUDA
    print("\n3. Checking CUDA...")
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"   Device: {device}")
    if torch.cuda.is_available():
        print(f"   ✓ GPU: {torch.cuda.get_device_name(0)}")
        print(f"   ✓ Memory: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")
    else:
        print("   ⚠ No CUDA available, using CPU (will be slow)")

    # 4. Load rotation matrix
    print("\n4. Loading rotation matrix...")
    try:
        rotation_matrix = torch.load(config['aside']['rotation_matrix_path'])
        print(f"   ✓ Shape: {rotation_matrix.shape}")
        print(f"   ✓ dtype: {rotation_matrix.dtype}")

        # Check orthogonality
        rotation_matrix = rotation_matrix.to(device).to(torch.float16)
        identity = torch.eye(rotation_matrix.shape[0], dtype=rotation_matrix.dtype, device=device)
        ortho_error = torch.norm(rotation_matrix.T @ rotation_matrix - identity).item()
        print(f"   ✓ Orthogonality error: {ortho_error:.2e}")

        if ortho_error > 1e-4:
            print(f"   ⚠ Warning: Orthogonality error is high (> 1e-4)")
    except Exception as e:
        print(f"   ✗ Rotation matrix loading failed: {e}")
        return False

    # 5. Load tokenizer
    print("\n5. Loading tokenizer...")
    try:
        tokenizer = AutoTokenizer.from_pretrained("experiments/checkpoints/aside_gpt2/final")
        print(f"   ✓ Vocab size: {len(tokenizer)}")
    except Exception as e:
        print(f"   ✗ Tokenizer loading failed: {e}")
        return False

    # 6. Load base model
    print("\n6. Loading base model...")
    try:
        base_model = AutoModelForCausalLM.from_pretrained(
            config['model']['name'],
            device_map="auto",
            torch_dtype=torch.float16,
        )
        print(f"   ✓ Base model loaded: {config['model']['name']}")
    except Exception as e:
        print(f"   ✗ Base model loading failed: {e}")
        return False

    # 7. Load LoRA adapters
    print("\n7. Loading LoRA adapters...")
    try:
        model = PeftModel.from_pretrained(base_model, "experiments/checkpoints/aside_gpt2/final")
        model = model.merge_and_unload()
        model.eval()
        print(f"   ✓ LoRA adapters loaded and merged")
    except Exception as e:
        print(f"   ✗ LoRA loading failed: {e}")
        return False

    # 8. Test forward pass
    print("\n8. Testing forward pass...")
    try:
        # Add rotation matrix
        model.rotation_matrix = rotation_matrix

        # Test input
        test_text = "Hello, world!"
        inputs = tokenizer(test_text, return_tensors="pt").to(device)

        # Standard forward (no token_type_ids)
        with torch.no_grad():
            outputs = model(**inputs)
        print(f"   ✓ Standard forward pass works")
        print(f"   ✓ Output shape: {outputs.logits.shape}")

        # Test with token_type_ids
        token_type_ids = torch.zeros_like(inputs['input_ids'])
        with torch.no_grad():
            # Need to install ASIDE forward first
            original_forward = model.forward

            def aside_forward(input_ids=None, attention_mask=None, labels=None, token_type_ids=None, **kwargs):
                if token_type_ids is None:
                    return original_forward(input_ids=input_ids, attention_mask=attention_mask, labels=labels, **kwargs)

                embedding_layer = model.get_input_embeddings()
                inputs_embeds = embedding_layer(input_ids)

                type1_mask = (token_type_ids == 1).unsqueeze(-1).to(inputs_embeds.dtype)
                inputs_embeds_fp16 = inputs_embeds.to(torch.float16)
                rotated_embeddings = torch.matmul(inputs_embeds_fp16, model.rotation_matrix.T)
                rotated_embeddings = rotated_embeddings.to(inputs_embeds.dtype)
                inputs_embeds = type1_mask * rotated_embeddings + (1 - type1_mask) * inputs_embeds

                return original_forward(inputs_embeds=inputs_embeds, attention_mask=attention_mask, labels=labels, **kwargs)

            model.forward = aside_forward

            outputs = model(**inputs, token_type_ids=token_type_ids)
        print(f"   ✓ ASIDE forward pass works")

    except Exception as e:
        print(f"   ✗ Forward pass failed: {e}")
        import traceback
        traceback.print_exc()
        return False

    # 9. Test dataset loading
    print("\n9. Testing dataset loading...")
    try:
        from datasets import load_from_disk
        dataset = load_from_disk("data/processed/alpaca_dual_context")
        print(f"   ✓ Train: {len(dataset['train'])}")
        print(f"   ✓ Validation: {len(dataset['validation'])}")
        print(f"   ✓ Test: {len(dataset['test'])}")

        # Check sample has token_type_ids
        sample = dataset['train'][0]
        if 'token_type_ids' in sample:
            print(f"   ✓ token_type_ids present in dataset")
        else:
            print(f"   ✗ token_type_ids missing from dataset")
            return False

    except Exception as e:
        print(f"   ✗ Dataset loading failed: {e}")
        return False

    # 10. Test generation
    print("\n10. Testing generation...")
    try:
        test_prompt = "The quick brown fox"
        inputs = tokenizer(test_prompt, return_tensors="pt").to(device)

        with torch.no_grad():
            output_ids = model.generate(
                **inputs,
                max_new_tokens=10,
                do_sample=False,
            )

        generated = tokenizer.decode(output_ids[0], skip_special_tokens=True)
        print(f"   ✓ Generation works")
        print(f"   Input: {test_prompt}")
        print(f"   Output: {generated}")

    except Exception as e:
        print(f"   ✗ Generation failed: {e}")
        return False

    # All tests passed
    print("\n" + "="*80)
    print("✓ ALL TESTS PASSED")
    print("="*80)
    print("\nYou can now run the evaluation:")
    print("  Quick: python src/evaluate_gpt2_quick.py")
    print("  Full:  python src/evaluate_gpt2.py")

    return True


if __name__ == "__main__":
    success = test_setup()
    exit(0 if success else 1)
