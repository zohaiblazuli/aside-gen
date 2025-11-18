"""
Quick verification script to check if everything is ready for security evaluation
"""

import sys
from pathlib import Path

print("="*80)
print("ASIDE SECURITY TEST - PRE-FLIGHT CHECK")
print("="*80)

errors = []
warnings = []

# Check 1: Python packages
print("\n[1/6] Checking Python dependencies...")
try:
    import torch
    print(f"  ✓ PyTorch {torch.__version__}")
except ImportError:
    errors.append("PyTorch not installed")

try:
    import transformers
    print(f"  ✓ Transformers {transformers.__version__}")
except ImportError:
    errors.append("Transformers not installed")

try:
    import peft
    print(f"  ✓ PEFT {peft.__version__}")
except ImportError:
    errors.append("PEFT not installed")

try:
    import yaml
    print(f"  ✓ PyYAML available")
except ImportError:
    errors.append("PyYAML not installed")

# Check 2: CUDA
print("\n[2/6] Checking CUDA...")
if torch.cuda.is_available():
    print(f"  ✓ CUDA available: {torch.cuda.get_device_name(0)}")
    print(f"  ✓ GPU Memory: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")
else:
    warnings.append("CUDA not available - will run on CPU (very slow)")

# Check 3: Config file
print("\n[3/6] Checking configuration...")
config_path = Path("config_gpt2.yaml")
if config_path.exists():
    print(f"  ✓ Config file exists: {config_path}")
    import yaml
    with open(config_path) as f:
        config = yaml.safe_load(f)
    print(f"  ✓ Model: {config['model']['name']}")
    print(f"  ✓ Hidden size: {config['model']['hidden_size']}")
else:
    errors.append(f"Config file not found: {config_path}")

# Check 4: Rotation matrix
print("\n[4/6] Checking rotation matrix...")
if 'config' in locals():
    rotation_path = Path(config['aside']['rotation_matrix_path'])
    if rotation_path.exists():
        print(f"  ✓ Rotation matrix exists: {rotation_path}")
        try:
            rotation = torch.load(rotation_path)
            print(f"  ✓ Matrix shape: {rotation.shape}")
            if rotation.shape[0] != config['model']['hidden_size']:
                errors.append(f"Rotation matrix size {rotation.shape[0]} doesn't match hidden size {config['model']['hidden_size']}")
        except Exception as e:
            errors.append(f"Cannot load rotation matrix: {e}")
    else:
        errors.append(f"Rotation matrix not found: {rotation_path}")

# Check 5: ASIDE checkpoint
print("\n[5/6] Checking ASIDE checkpoint...")
checkpoint_path = Path("experiments/checkpoints/aside_gpt2/final")
if checkpoint_path.exists():
    print(f"  ✓ Checkpoint directory exists: {checkpoint_path}")

    required_files = [
        "adapter_config.json",
        "adapter_model.safetensors",
        "tokenizer_config.json"
    ]

    for file in required_files:
        file_path = checkpoint_path / file
        if file_path.exists():
            print(f"  ✓ {file}")
        else:
            errors.append(f"Missing checkpoint file: {file}")
else:
    errors.append(f"Checkpoint directory not found: {checkpoint_path}")

# Check 6: Security test script
print("\n[6/6] Checking security test script...")
test_script = Path("src/security_test_gpt2.py")
if test_script.exists():
    print(f"  ✓ Test script exists: {test_script}")
    # Check script size (should be substantial)
    size_kb = test_script.stat().st_size / 1024
    print(f"  ✓ Script size: {size_kb:.1f} KB")
else:
    errors.append(f"Test script not found: {test_script}")

# Summary
print("\n" + "="*80)
print("PRE-FLIGHT CHECK SUMMARY")
print("="*80)

if errors:
    print(f"\n❌ ERRORS FOUND ({len(errors)}):")
    for i, error in enumerate(errors, 1):
        print(f"  {i}. {error}")

if warnings:
    print(f"\n⚠️  WARNINGS ({len(warnings)}):")
    for i, warning in enumerate(warnings, 1):
        print(f"  {i}. {warning}")

if not errors and not warnings:
    print("\n✓ ALL CHECKS PASSED - READY TO RUN SECURITY EVALUATION!")
    print("\nRun the test with:")
    print("  python src/security_test_gpt2.py")
    print("\nOr use the convenience script:")
    print("  run_security_test.bat (Windows)")
    print("  bash run_security_test.sh (Linux/Mac)")
elif not errors:
    print("\n✓ NO CRITICAL ERRORS - You can proceed (with warnings)")
    print("\nRun the test with:")
    print("  python src/security_test_gpt2.py")
else:
    print("\n❌ PLEASE FIX ERRORS BEFORE RUNNING SECURITY EVALUATION")
    sys.exit(1)

print("\n" + "="*80)
