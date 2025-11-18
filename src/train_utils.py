"""
Training Utilities for ASIDE-L2

This module provides helper functions for training the ASIDE model:
- Custom data collator for token_type_ids
- Linear probe for measuring embedding separation
- Checkpoint management
- Embedding statistics logging
- QLoRA model preparation

Author: ASIDE Trainer
Phase: 3 (Training Pipeline)
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader
from transformers import PreTrainedTokenizer
from typing import Dict, List, Optional, Tuple, Any
import os
import json
from pathlib import Path
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
import numpy as np
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import BitsAndBytesConfig


class ASIDEDataCollator:
    """
    Custom data collator that handles token_type_ids for ASIDE model.

    Standard HuggingFace collators don't preserve token_type_ids, so we need
    a custom collator to batch our dual-context dataset.
    """

    def __init__(self, tokenizer: PreTrainedTokenizer, pad_to_multiple_of: Optional[int] = None):
        self.tokenizer = tokenizer
        self.pad_to_multiple_of = pad_to_multiple_of

    def __call__(self, features: List[Dict[str, Any]]) -> Dict[str, torch.Tensor]:
        """
        Collate a batch of samples.

        Args:
            features: List of dicts with keys: input_ids, attention_mask, token_type_ids, labels

        Returns:
            Batched dict with padded tensors
        """
        # Extract fields
        input_ids = [f['input_ids'] for f in features]
        attention_mask = [f['attention_mask'] for f in features]
        token_type_ids = [f['token_type_ids'] for f in features]
        labels = [f['labels'] for f in features]

        # Find max length
        max_length = max(len(ids) for ids in input_ids)

        # Pad to multiple if specified
        if self.pad_to_multiple_of is not None:
            max_length = ((max_length + self.pad_to_multiple_of - 1) //
                         self.pad_to_multiple_of) * self.pad_to_multiple_of

        # Pad sequences
        batch_input_ids = []
        batch_attention_mask = []
        batch_token_type_ids = []
        batch_labels = []

        pad_token_id = self.tokenizer.pad_token_id if self.tokenizer.pad_token_id is not None else 0

        for i in range(len(features)):
            seq_len = len(input_ids[i])
            padding_length = max_length - seq_len

            # Pad input_ids
            batch_input_ids.append(
                input_ids[i] + [pad_token_id] * padding_length
            )

            # Pad attention_mask (0 for padding)
            batch_attention_mask.append(
                attention_mask[i] + [0] * padding_length
            )

            # Pad token_type_ids (0 for padding)
            batch_token_type_ids.append(
                token_type_ids[i] + [0] * padding_length
            )

            # Pad labels (-100 for padding)
            batch_labels.append(
                labels[i] + [-100] * padding_length
            )

        # Convert to tensors
        return {
            'input_ids': torch.tensor(batch_input_ids, dtype=torch.long),
            'attention_mask': torch.tensor(batch_attention_mask, dtype=torch.long),
            'token_type_ids': torch.tensor(batch_token_type_ids, dtype=torch.long),
            'labels': torch.tensor(batch_labels, dtype=torch.long),
        }


def create_data_collator(tokenizer: PreTrainedTokenizer) -> ASIDEDataCollator:
    """
    Factory function for creating ASIDE data collator.

    Args:
        tokenizer: HuggingFace tokenizer

    Returns:
        ASIDEDataCollator instance
    """
    return ASIDEDataCollator(tokenizer=tokenizer, pad_to_multiple_of=8)


def prepare_aside_model_for_qlora(
    model: nn.Module,
    lora_config: Dict[str, Any],
    gradient_checkpointing: bool = True,
) -> nn.Module:
    """
    Prepare ASIDE model for QLoRA training.

    This function:
    1. Prepares model for k-bit training (enables gradient flow through quantized layers)
    2. Applies LoRA adapters to specified modules
    3. Enables gradient checkpointing for memory efficiency
    4. Verifies rotation matrix is frozen

    Args:
        model: ASIDE model (already quantized with BitsAndBytesConfig)
        lora_config: Dict with LoRA configuration:
            - lora_r: LoRA rank
            - lora_alpha: LoRA alpha
            - lora_dropout: Dropout probability
            - target_modules: List of module names to apply LoRA
        gradient_checkpointing: Whether to enable gradient checkpointing

    Returns:
        PEFT model with LoRA adapters
    """
    print("Preparing ASIDE model for QLoRA training...")

    # Step 1: Prepare model for k-bit training
    model = prepare_model_for_kbit_training(model)
    print("Model prepared for k-bit training")

    # Step 2: Configure LoRA
    peft_config = LoraConfig(
        r=lora_config['lora_r'],
        lora_alpha=lora_config['lora_alpha'],
        lora_dropout=lora_config['lora_dropout'],
        target_modules=lora_config['target_modules'],
        bias="none",
        task_type="CAUSAL_LM",
    )

    # Step 3: Apply LoRA to model
    model = get_peft_model(model, peft_config)
    print("LoRA adapters applied")

    # Step 4: Enable gradient checkpointing
    if gradient_checkpointing:
        model.enable_input_require_grads()
        print("Gradient checkpointing enabled")

    # Step 5: Verify rotation matrix is frozen
    if hasattr(model, 'base_model') and hasattr(model.base_model, 'model'):
        # PEFT wraps model, need to access base
        base_model = model.base_model.model
    else:
        base_model = model

    if hasattr(base_model, 'rotation_matrix'):
        assert not base_model.rotation_matrix.requires_grad, \
            "ERROR: Rotation matrix has requires_grad=True! It should be frozen."
        print("Rotation matrix is properly frozen")
    else:
        print("WARNING: Could not verify rotation matrix (might be in nested structure)")

    # Print trainable parameters
    model.print_trainable_parameters()

    return model


class LinearProbe(nn.Module):
    """
    Linear probe for measuring embedding separation quality.

    This probe tries to predict token_type_id from embeddings. High accuracy
    means the embeddings are well-separated (good geometric separation).
    """

    def __init__(self, hidden_size: int, num_classes: int = 2):
        super().__init__()
        self.probe = nn.Linear(hidden_size, num_classes)

    def forward(self, embeddings: torch.Tensor) -> torch.Tensor:
        """
        Args:
            embeddings: [batch, seq_len, hidden_size] or [N, hidden_size]
        Returns:
            logits: [batch, seq_len, num_classes] or [N, num_classes]
        """
        return self.probe(embeddings)


def calculate_linear_probe_accuracy(
    model: nn.Module,
    dataloader: DataLoader,
    layer_indices: List[int],
    device: torch.device,
    max_samples: int = 1000,
) -> Dict[int, float]:
    """
    Calculate linear probe accuracy for measuring embedding separation.

    This trains a linear classifier to predict token_type_id from embeddings
    at different layers. High accuracy indicates strong geometric separation.

    Args:
        model: ASIDE model
        dataloader: DataLoader with token_type_ids
        layer_indices: Which layers to probe (e.g., [0, 8, 16, 24, 31])
        device: Computation device
        max_samples: Maximum number of samples to use (for speed)

    Returns:
        Dict mapping layer_index -> accuracy
    """
    print(f"Calculating linear probe accuracy for layers {layer_indices}...")

    model.eval()

    # Collect embeddings and labels
    embeddings_by_layer = {idx: [] for idx in layer_indices}
    labels_list = []

    n_samples = 0

    with torch.no_grad():
        for batch in dataloader:
            if n_samples >= max_samples:
                break

            input_ids = batch['input_ids'].to(device)
            attention_mask = batch['attention_mask'].to(device)
            token_type_ids = batch['token_type_ids'].to(device)

            # Forward pass with output_hidden_states
            outputs = model(
                input_ids=input_ids,
                attention_mask=attention_mask,
                token_type_ids=token_type_ids,
                output_hidden_states=True,
                use_cache=False,
            )

            hidden_states = outputs.hidden_states  # Tuple of [batch, seq, hidden]

            # Extract embeddings at specified layers
            for layer_idx in layer_indices:
                if layer_idx < len(hidden_states):
                    layer_embeddings = hidden_states[layer_idx]  # [batch, seq, hidden]
                    # Flatten to [batch*seq, hidden]
                    flat_embeddings = layer_embeddings.view(-1, layer_embeddings.size(-1))
                    embeddings_by_layer[layer_idx].append(flat_embeddings.cpu())

            # Flatten token_type_ids: [batch, seq] -> [batch*seq]
            flat_labels = token_type_ids.view(-1).cpu()
            labels_list.append(flat_labels)

            n_samples += input_ids.size(0)

    # Concatenate all collected data
    labels = torch.cat(labels_list, dim=0).numpy()

    # Train linear probe for each layer
    accuracies = {}

    for layer_idx in layer_indices:
        if layer_idx not in embeddings_by_layer or len(embeddings_by_layer[layer_idx]) == 0:
            print(f"  Layer {layer_idx}: No data collected")
            continue

        embeddings = torch.cat(embeddings_by_layer[layer_idx], dim=0).numpy()

        # Filter out padding (where label might be 0 but actually padding)
        # We'll use all non-padding positions (attention_mask=1)
        # For simplicity, just use all positions here

        # Train logistic regression
        clf = LogisticRegression(max_iter=100, random_state=42)

        # Use subset for training (faster)
        n_train = min(10000, len(embeddings))
        indices = np.random.choice(len(embeddings), n_train, replace=False)

        X_train = embeddings[indices]
        y_train = labels[indices]

        clf.fit(X_train, y_train)

        # Predict on same data (train accuracy as proxy)
        y_pred = clf.predict(X_train)
        accuracy = accuracy_score(y_train, y_pred)

        accuracies[layer_idx] = accuracy
        print(f"  Layer {layer_idx}: {accuracy:.4f}")

    model.train()

    return accuracies


def log_embedding_statistics(
    model: nn.Module,
    batch: Dict[str, torch.Tensor],
    device: torch.device,
) -> Dict[str, float]:
    """
    Calculate embedding statistics for monitoring geometric separation.

    Args:
        model: ASIDE model
        batch: Batch with input_ids, token_type_ids
        device: Computation device

    Returns:
        Dict with statistics:
            - type0_mean_norm: Average norm of Type 0 embeddings
            - type1_mean_norm: Average norm of Type 1 embeddings
            - cosine_similarity: Cosine sim between Type 0 and Type 1 centroids
            - norm_preservation_error: How well rotation preserves norms
            - separation_distance: L2 distance between type centroids
    """
    model.eval()

    with torch.no_grad():
        input_ids = batch['input_ids'].to(device)
        token_type_ids = batch['token_type_ids'].to(device)

        # Use model's built-in statistics method if available
        if hasattr(model, 'get_embedding_stats'):
            stats = model.get_embedding_stats(input_ids, token_type_ids)
        elif hasattr(model, 'base_model') and hasattr(model.base_model.model, 'get_embedding_stats'):
            # PEFT wrapped model
            stats = model.base_model.model.get_embedding_stats(input_ids, token_type_ids)
        else:
            # Fallback: compute basic statistics
            outputs = model(
                input_ids=input_ids,
                attention_mask=batch['attention_mask'].to(device),
                token_type_ids=token_type_ids,
                output_hidden_states=True,
                use_cache=False,
            )

            embeddings = outputs.hidden_states[0]  # Layer 0 embeddings

            type_0_mask = (token_type_ids == 0)
            type_1_mask = (token_type_ids == 1)

            type_0_embeddings = embeddings[type_0_mask]
            type_1_embeddings = embeddings[type_1_mask]

            stats = {
                'type0_mean_norm': torch.norm(type_0_embeddings, dim=-1).mean().item(),
                'type1_mean_norm': torch.norm(type_1_embeddings, dim=-1).mean().item(),
                'separation_distance': torch.norm(
                    type_0_embeddings.mean(dim=0) - type_1_embeddings.mean(dim=0)
                ).item(),
            }

    model.train()

    return stats


def save_checkpoint(
    model: nn.Module,
    optimizer: torch.optim.Optimizer,
    scheduler: Any,
    epoch: int,
    step: int,
    best_val_loss: float,
    output_dir: str,
    config: Dict[str, Any],
) -> str:
    """
    Save training checkpoint.

    Args:
        model: Model to save
        optimizer: Optimizer state
        scheduler: LR scheduler state
        epoch: Current epoch
        step: Current global step
        best_val_loss: Best validation loss so far
        output_dir: Directory to save checkpoint
        config: Training configuration

    Returns:
        Path to saved checkpoint
    """
    checkpoint_dir = Path(output_dir) / f"checkpoint-{step}"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)

    # Save model (LoRA adapters if using PEFT)
    if hasattr(model, 'save_pretrained'):
        model.save_pretrained(checkpoint_dir)
    else:
        torch.save(model.state_dict(), checkpoint_dir / "model.pt")

    # Save optimizer and scheduler
    torch.save({
        'optimizer_state_dict': optimizer.state_dict(),
        'scheduler_state_dict': scheduler.state_dict() if scheduler else None,
        'epoch': epoch,
        'step': step,
        'best_val_loss': best_val_loss,
    }, checkpoint_dir / "training_state.pt")

    # Save config
    with open(checkpoint_dir / "config.json", 'w') as f:
        json.dump(config, f, indent=2)

    print(f"Checkpoint saved to {checkpoint_dir}")

    return str(checkpoint_dir)


def load_checkpoint(
    model: nn.Module,
    optimizer: torch.optim.Optimizer,
    scheduler: Any,
    checkpoint_path: str,
) -> Tuple[int, int, float]:
    """
    Load training checkpoint.

    Args:
        model: Model to load weights into
        optimizer: Optimizer to load state into
        scheduler: Scheduler to load state into
        checkpoint_path: Path to checkpoint directory

    Returns:
        (epoch, step, best_val_loss)
    """
    checkpoint_dir = Path(checkpoint_path)

    # Load model
    if hasattr(model, 'load_pretrained'):
        model.load_pretrained(checkpoint_dir)
    else:
        model.load_state_dict(torch.load(checkpoint_dir / "model.pt"))

    # Load training state
    training_state = torch.load(checkpoint_dir / "training_state.pt")
    optimizer.load_state_dict(training_state['optimizer_state_dict'])

    if scheduler and training_state['scheduler_state_dict']:
        scheduler.load_state_dict(training_state['scheduler_state_dict'])

    epoch = training_state['epoch']
    step = training_state['step']
    best_val_loss = training_state['best_val_loss']

    print(f"Checkpoint loaded from {checkpoint_dir}")
    print(f"  Epoch: {epoch}, Step: {step}, Best val loss: {best_val_loss:.4f}")

    return epoch, step, best_val_loss


def get_qlora_config_from_yaml(config: Dict[str, Any]) -> Tuple[BitsAndBytesConfig, Dict[str, Any]]:
    """
    Extract QLoRA configuration from YAML config.

    Args:
        config: Full config dict from YAML

    Returns:
        (BitsAndBytesConfig, lora_config_dict)
    """
    qlora_config = config['qlora']

    # BitsAndBytes config for quantization
    bnb_config = BitsAndBytesConfig(
        load_in_4bit=qlora_config['load_in_4bit'],
        bnb_4bit_compute_dtype=torch.float16 if qlora_config['bnb_4bit_compute_dtype'] == 'float16' else torch.bfloat16,
        bnb_4bit_quant_type=qlora_config['bnb_4bit_quant_type'],
        bnb_4bit_use_double_quant=qlora_config['bnb_4bit_use_double_quant'],
    )

    # LoRA config
    lora_config = {
        'lora_r': qlora_config['lora_r'],
        'lora_alpha': qlora_config['lora_alpha'],
        'lora_dropout': qlora_config['lora_dropout'],
        'target_modules': qlora_config['target_modules'],
    }

    return bnb_config, lora_config


def cleanup_checkpoints(output_dir: str, keep_best_n: int = 3):
    """
    Remove old checkpoints, keeping only the best N.

    Args:
        output_dir: Directory containing checkpoints
        keep_best_n: Number of best checkpoints to keep
    """
    checkpoint_dirs = sorted(
        [d for d in Path(output_dir).glob("checkpoint-*")],
        key=lambda x: int(x.name.split("-")[1])
    )

    if len(checkpoint_dirs) > keep_best_n:
        for checkpoint_dir in checkpoint_dirs[:-keep_best_n]:
            print(f"Removing old checkpoint: {checkpoint_dir}")
            import shutil
            shutil.rmtree(checkpoint_dir)


def get_parameter_count(model: nn.Module) -> Dict[str, int]:
    """
    Count model parameters.

    Args:
        model: PyTorch model

    Returns:
        Dict with total, trainable, and frozen parameter counts
    """
    total_params = sum(p.numel() for p in model.parameters())
    trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    frozen_params = total_params - trainable_params

    return {
        'total': total_params,
        'trainable': trainable_params,
        'frozen': frozen_params,
        'trainable_percent': 100.0 * trainable_params / total_params if total_params > 0 else 0.0,
    }


def format_time(seconds: float) -> str:
    """Format seconds into human-readable time string."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)

    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    elif minutes > 0:
        return f"{minutes}m {secs}s"
    else:
        return f"{secs}s"


def print_training_summary(
    model: nn.Module,
    train_dataset_size: int,
    val_dataset_size: int,
    config: Dict[str, Any],
):
    """
    Print comprehensive training summary.

    Args:
        model: Model to be trained
        train_dataset_size: Number of training samples
        val_dataset_size: Number of validation samples
        config: Training configuration
    """
    print("\n" + "="*80)
    print("ASIDE-L2 TRAINING CONFIGURATION")
    print("="*80)

    # Model info
    param_counts = get_parameter_count(model)
    print(f"\nModel Parameters:")
    print(f"  Total: {param_counts['total']:,}")
    print(f"  Trainable: {param_counts['trainable']:,} ({param_counts['trainable_percent']:.2f}%)")
    print(f"  Frozen: {param_counts['frozen']:,}")

    # Dataset info
    print(f"\nDataset:")
    print(f"  Train samples: {train_dataset_size:,}")
    print(f"  Validation samples: {val_dataset_size:,}")

    # Training config
    training_config = config['training']
    batch_size = training_config['per_device_train_batch_size']
    grad_accum = training_config['gradient_accumulation_steps']
    effective_batch = batch_size * grad_accum

    print(f"\nTraining Configuration:")
    print(f"  Epochs: {training_config['num_epochs']}")
    print(f"  Batch size: {batch_size}")
    print(f"  Gradient accumulation: {grad_accum}")
    print(f"  Effective batch size: {effective_batch}")
    print(f"  Learning rate: {training_config['learning_rate']}")
    print(f"  LR scheduler: {training_config['lr_scheduler_type']}")
    print(f"  Warmup ratio: {training_config['warmup_ratio']}")
    print(f"  Weight decay: {training_config['weight_decay']}")
    print(f"  Max grad norm: {training_config['max_grad_norm']}")
    print(f"  Optimizer: {training_config['optim']}")
    print(f"  Mixed precision: {training_config.get('fp16', False) or training_config.get('bf16', False)}")

    # Steps calculation
    steps_per_epoch = train_dataset_size // effective_batch
    total_steps = steps_per_epoch * training_config['num_epochs']

    print(f"\nTraining Steps:")
    print(f"  Steps per epoch: {steps_per_epoch:,}")
    print(f"  Total steps: {total_steps:,}")
    print(f"  Eval every: {training_config['eval_steps']} steps")
    print(f"  Save every: {training_config['save_steps']} steps")

    # Loss config
    if 'loss' in config:
        loss_config = config['loss']
        print(f"\nLoss Configuration:")
        print(f"  Use taint loss: {loss_config.get('use_taint_loss', False)}")
        print(f"  Taint loss weight: {loss_config.get('taint_consistency_weight', 0.0)}")

    print("\n" + "="*80)
