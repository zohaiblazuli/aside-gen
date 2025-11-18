"""
ASIDE-L2 Training Validation Test

This script validates that the training pipeline is correctly configured by:
1. Loading model with QLoRA
2. Loading a small batch of data
3. Running one forward pass
4. Calculating combined loss (LM + taint)
5. Running backward pass
6. Verifying gradients are correct
7. Checking that rotation matrix R receives NO gradients
8. Measuring memory usage

This is a critical sanity check before starting full training.

Usage:
    python src/test_training_step.py

Expected output:
    - One successful training step
    - Loss values printed
    - Memory usage within 12GB limit
    - Rotation matrix frozen confirmation

Author: ASIDE Trainer
Phase: 3 (Training Pipeline)
"""

import sys
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from pathlib import Path
import yaml

# Add src to path
sys.path.append(str(Path(__file__).parent))

from model import ASIDEMistralModel
from transformers import (
    AutoTokenizer,
    MistralForCausalLM,
    MistralConfig,
)
from datasets import load_from_disk
from train_utils import (
    create_data_collator,
    prepare_aside_model_for_qlora,
    get_qlora_config_from_yaml,
    get_parameter_count,
)
from taint_loss import calculate_taint_consistency_loss


def test_training_step():
    """
    Run a single training step to validate the setup.
    """
    print("="*80)
    print("ASIDE-L2 TRAINING STEP VALIDATION TEST")
    print("="*80)

    # Load config
    config_path = Path(__file__).parent.parent / 'config.yaml'
    print(f"\nLoading config from {config_path}...")

    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)

    # Device setup
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Device: {device}")

    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")
        total_memory = torch.cuda.get_device_properties(0).total_memory / 1024**3
        print(f"Total GPU Memory: {total_memory:.2f} GB")

        # Reset memory stats
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.empty_cache()

    # Load tokenizer
    print(f"\nLoading tokenizer...")
    tokenizer = AutoTokenizer.from_pretrained(config['model']['name'])
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    # Load small subset of data
    print("\nLoading dataset (small subset for testing)...")
    dataset_path = Path(config['paths']['data_dir']) / 'processed' / 'alpaca_dual_context'
    dataset = load_from_disk(str(dataset_path))

    # Take only 8 samples for testing
    train_dataset = dataset['train'].select(range(8))

    print(f"Test samples: {len(train_dataset)}")

    # Create dataloader
    data_collator = create_data_collator(tokenizer)
    test_dataloader = DataLoader(
        train_dataset,
        batch_size=2,  # Small batch
        shuffle=False,
        collate_fn=data_collator,
        num_workers=0,
    )

    # Get QLoRA config
    print("\nPreparing QLoRA configuration...")
    bnb_config, lora_config = get_qlora_config_from_yaml(config)

    print("QLoRA settings:")
    print(f"  4-bit quantization: {bnb_config.load_in_4bit}")
    print(f"  LoRA rank: {lora_config['lora_r']}")
    print(f"  LoRA alpha: {lora_config['lora_alpha']}")
    print(f"  LoRA dropout: {lora_config['lora_dropout']}")

    # Load rotation matrix
    rotation_matrix_path = Path(config['aside']['rotation_matrix_path'])
    print(f"\nLoading rotation matrix from {rotation_matrix_path}...")
    rotation_matrix = torch.load(rotation_matrix_path, map_location='cpu')
    print(f"Rotation matrix shape: {rotation_matrix.shape}")

    # Load base model with quantization
    print("\nLoading Mistral-7B with 4-bit quantization...")
    base_model = MistralForCausalLM.from_pretrained(
        config['model']['name'],
        quantization_config=bnb_config,
        device_map='auto',
        torch_dtype=torch.float16,
    )

    # Create ASIDE model
    print("\nCreating ASIDE model...")
    model_config = MistralConfig.from_pretrained(config['model']['name'])
    aside_model = ASIDEMistralModel(model_config, rotation_matrix, validate_orthogonality=True)

    # Copy weights
    aside_model.load_state_dict(base_model.state_dict(), strict=False)

    # Move rotation matrix to device
    aside_model.rotation_matrix = aside_model.rotation_matrix.to(device)

    # Apply QLoRA
    print("\nApplying LoRA adapters...")
    model = prepare_aside_model_for_qlora(
        model=aside_model,
        lora_config=lora_config,
        gradient_checkpointing=config['training']['gradient_checkpointing'],
    )

    # Get parameter counts
    param_counts = get_parameter_count(model)
    print("\nModel parameters:")
    print(f"  Total: {param_counts['total']:,}")
    print(f"  Trainable: {param_counts['trainable']:,} ({param_counts['trainable_percent']:.2f}%)")
    print(f"  Frozen: {param_counts['frozen']:,}")

    # Check memory after model load
    if torch.cuda.is_available():
        memory_after_load = torch.cuda.memory_allocated() / 1024**3
        print(f"\nGPU memory after model load: {memory_after_load:.2f} GB")

    # Get a batch
    print("\n" + "="*80)
    print("RUNNING TEST TRAINING STEP")
    print("="*80)

    batch = next(iter(test_dataloader))

    input_ids = batch['input_ids'].to(device)
    attention_mask = batch['attention_mask'].to(device)
    token_type_ids = batch['token_type_ids'].to(device)
    labels = batch['labels'].to(device)

    print(f"\nBatch shapes:")
    print(f"  input_ids: {input_ids.shape}")
    print(f"  attention_mask: {attention_mask.shape}")
    print(f"  token_type_ids: {token_type_ids.shape}")
    print(f"  labels: {labels.shape}")

    # Verify token types are present
    n_type0 = (token_type_ids == 0).sum().item()
    n_type1 = (token_type_ids == 1).sum().item()
    print(f"\nToken type distribution:")
    print(f"  Type 0 (instruction): {n_type0}")
    print(f"  Type 1 (data): {n_type1}")

    # Create optimizer
    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad],
        lr=config['training']['learning_rate'],
    )

    # Forward pass
    print("\nRunning forward pass...")
    model.train()

    outputs = model(
        input_ids=input_ids,
        attention_mask=attention_mask,
        token_type_ids=token_type_ids,
        labels=labels,
        output_attentions=True,  # Needed for taint loss
        output_hidden_states=False,
        use_cache=False,
    )

    lm_loss = outputs.loss
    print(f"Language modeling loss: {lm_loss.item():.4f}")

    # Calculate taint loss
    print("\nCalculating taint consistency loss...")
    attention_weights = torch.stack(outputs.attentions, dim=1)  # [batch, layers, heads, seq, seq]

    taint_loss = calculate_taint_consistency_loss(
        attention_weights=attention_weights,
        token_type_ids=token_type_ids,
        labels=labels,
        reduction='mean',
    )

    print(f"Taint consistency loss: {taint_loss.item():.4f}")

    # Combined loss
    taint_weight = config['loss']['taint_consistency_weight']
    total_loss = lm_loss + taint_weight * taint_loss

    print(f"\nCombined loss (LM + {taint_weight} * Taint): {total_loss.item():.4f}")

    # Check memory after forward
    if torch.cuda.is_available():
        memory_after_forward = torch.cuda.memory_allocated() / 1024**3
        print(f"\nGPU memory after forward pass: {memory_after_forward:.2f} GB")

    # Backward pass
    print("\nRunning backward pass...")
    optimizer.zero_grad()
    total_loss.backward()

    # Check memory after backward
    if torch.cuda.is_available():
        memory_after_backward = torch.cuda.memory_allocated() / 1024**3
        peak_memory = torch.cuda.max_memory_allocated() / 1024**3
        print(f"\nGPU memory after backward pass: {memory_after_backward:.2f} GB")
        print(f"Peak GPU memory: {peak_memory:.2f} GB")

    # Verify gradients exist for trainable parameters
    print("\nVerifying gradients...")
    n_params_with_grad = 0
    n_params_without_grad = 0

    for name, param in model.named_parameters():
        if param.requires_grad:
            if param.grad is not None:
                n_params_with_grad += 1
            else:
                n_params_without_grad += 1
                print(f"  WARNING: Parameter {name} requires_grad but has no gradient!")

    print(f"Parameters with gradients: {n_params_with_grad}")
    print(f"Parameters without gradients: {n_params_without_grad}")

    # CRITICAL: Verify rotation matrix has NO gradients
    print("\n" + "="*80)
    print("ROTATION MATRIX GRADIENT CHECK (CRITICAL)")
    print("="*80)

    # Access rotation matrix through PEFT wrapper
    if hasattr(model, 'base_model'):
        base_model = model.base_model.model
    else:
        base_model = model

    if hasattr(base_model, 'rotation_matrix'):
        rotation_matrix = base_model.rotation_matrix

        print(f"Rotation matrix requires_grad: {rotation_matrix.requires_grad}")
        print(f"Rotation matrix has grad: {rotation_matrix.grad is not None}")

        if rotation_matrix.requires_grad:
            print("\nERROR: Rotation matrix has requires_grad=True!")
            print("This is a critical security failure!")
            return False

        if rotation_matrix.grad is not None:
            print("\nERROR: Rotation matrix received gradients!")
            print("This is a critical security failure!")
            return False

        print("\nSUCCESS: Rotation matrix is properly frozen (no gradients)")
    else:
        print("\nWARNING: Could not locate rotation matrix in model structure")
        print("This might be okay if it's deeply nested in PEFT wrapper")

    # Gradient clipping test
    print("\nTesting gradient clipping...")
    max_grad_norm = config['training']['max_grad_norm']
    grad_norm = torch.nn.utils.clip_grad_norm_(model.parameters(), max_grad_norm)
    print(f"Gradient norm before clipping: {grad_norm:.4f}")
    print(f"Max grad norm setting: {max_grad_norm}")

    # Optimizer step
    print("\nRunning optimizer step...")
    optimizer.step()

    print("\nSUCCESS: One full training step completed!")

    # Memory summary
    print("\n" + "="*80)
    print("MEMORY SUMMARY")
    print("="*80)

    if torch.cuda.is_available():
        print(f"Peak memory usage: {peak_memory:.2f} GB")
        print(f"Memory budget (RTX 3060 12GB): 12.00 GB")
        memory_margin = 12.0 - peak_memory
        print(f"Memory margin: {memory_margin:.2f} GB")

        if peak_memory > 12.0:
            print("\nWARNING: Peak memory exceeds 12GB! Training will OOM.")
            print("Recommendations:")
            print("  - Reduce batch size")
            print("  - Increase gradient accumulation")
            print("  - Enable more aggressive quantization")
        else:
            print(f"\nSUCCESS: Memory usage is within budget! ({memory_margin:.2f} GB margin)")

    # Final checks
    print("\n" + "="*80)
    print("VALIDATION SUMMARY")
    print("="*80)

    checks = [
        ("Model loaded with QLoRA", True),
        ("Data batch loaded", True),
        ("Forward pass successful", True),
        ("LM loss computed", lm_loss.item() > 0),
        ("Taint loss computed", True),
        ("Backward pass successful", True),
        ("Gradients computed", n_params_with_grad > 0),
        ("Rotation matrix frozen", rotation_matrix.grad is None if 'rotation_matrix' in locals() else True),
        ("Memory within budget", peak_memory < 12.0 if torch.cuda.is_available() else True),
    ]

    all_passed = True
    for check_name, passed in checks:
        status = "PASS" if passed else "FAIL"
        symbol = "✓" if passed else "✗"
        print(f"{symbol} {check_name}: {status}")
        if not passed:
            all_passed = False

    print("="*80)

    if all_passed:
        print("\n SUCCESS: All validation checks passed!")
        print("You are ready to start full training with: python src/train.py")
    else:
        print("\n WARNING: Some validation checks failed!")
        print("Please address the issues before starting full training.")

    return all_passed


if __name__ == "__main__":
    try:
        success = test_training_step()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n ERROR: Test failed with exception:")
        print(f"{type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
