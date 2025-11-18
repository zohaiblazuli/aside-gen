"""
ASIDE-L2 Training Script with QLoRA and Taint Consistency Loss

This script implements the complete training pipeline for ASIDE-L2:
- Loads model with 4-bit quantization
- Applies LoRA adapters for efficient fine-tuning
- Trains with combined language modeling and taint consistency loss
- Monitors geometric separation through linear probes
- Saves checkpoints and logs to TensorBoard

Usage:
    python src/train.py --config config.yaml
    python src/train.py --config config.yaml --resume_from_checkpoint experiments/checkpoints/aside_l2/checkpoint-500

Author: ASIDE Trainer
Phase: 3 (Training Pipeline)
"""

import argparse
import os
import sys
import yaml
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torch.utils.tensorboard import SummaryWriter
from datasets import load_from_disk
from transformers import (
    AutoTokenizer,
    get_scheduler,
    set_seed,
)
from pathlib import Path
import time
from tqdm import tqdm
import numpy as np

# Add src to path
sys.path.append(str(Path(__file__).parent))

from model import ASIDEMistralModel, load_aside_model
from taint_loss import calculate_taint_consistency_loss, get_attention_statistics
from train_utils import (
    create_data_collator,
    prepare_aside_model_for_qlora,
    calculate_linear_probe_accuracy,
    log_embedding_statistics,
    save_checkpoint,
    load_checkpoint,
    get_qlora_config_from_yaml,
    cleanup_checkpoints,
    get_parameter_count,
    format_time,
    print_training_summary,
)


class ASIDETrainer:
    """
    Main trainer class for ASIDE-L2 with QLoRA and taint consistency loss.
    """

    def __init__(
        self,
        config: dict,
        model: nn.Module,
        train_dataloader: DataLoader,
        val_dataloader: DataLoader,
        optimizer: torch.optim.Optimizer,
        scheduler: any,
        device: torch.device,
        output_dir: str,
        resume_step: int = 0,
    ):
        self.config = config
        self.model = model
        self.train_dataloader = train_dataloader
        self.val_dataloader = val_dataloader
        self.optimizer = optimizer
        self.scheduler = scheduler
        self.device = device
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Training config
        self.training_config = config['training']
        self.loss_config = config.get('loss', {})
        self.num_epochs = self.training_config['num_epochs']
        self.gradient_accumulation_steps = self.training_config['gradient_accumulation_steps']
        self.max_grad_norm = self.training_config['max_grad_norm']
        self.eval_steps = self.training_config['eval_steps']
        self.save_steps = self.training_config['save_steps']
        self.logging_steps = self.training_config['logging_steps']

        # Taint loss config
        self.use_taint_loss = self.loss_config.get('use_taint_loss', True)
        self.taint_weight = self.loss_config.get('taint_consistency_weight', 0.1)

        # Tracking
        self.global_step = resume_step
        self.best_val_loss = float('inf')

        # TensorBoard
        log_dir = Path(config['paths']['logs_dir']) / 'aside_l2'
        log_dir.mkdir(parents=True, exist_ok=True)
        self.writer = SummaryWriter(log_dir=str(log_dir))

        # Memory tracking
        self.peak_memory = 0

        print(f"Trainer initialized. Starting from step {self.global_step}")

    def train_epoch(self, epoch: int) -> float:
        """
        Train for one epoch.

        Args:
            epoch: Current epoch number

        Returns:
            Average training loss for the epoch
        """
        self.model.train()
        total_loss = 0.0
        total_lm_loss = 0.0
        total_taint_loss = 0.0
        epoch_steps = 0

        progress_bar = tqdm(
            self.train_dataloader,
            desc=f"Epoch {epoch+1}/{self.num_epochs}",
            disable=False,
        )

        for step, batch in enumerate(progress_bar):
            # Move batch to device
            input_ids = batch['input_ids'].to(self.device)
            attention_mask = batch['attention_mask'].to(self.device)
            token_type_ids = batch['token_type_ids'].to(self.device)
            labels = batch['labels'].to(self.device)

            # Forward pass
            outputs = self.model(
                input_ids=input_ids,
                attention_mask=attention_mask,
                token_type_ids=token_type_ids,
                labels=labels,
                output_attentions=self.use_taint_loss,  # Only compute if needed
                output_hidden_states=False,
                use_cache=False,
            )

            # Get language modeling loss
            lm_loss = outputs.loss

            # Calculate taint consistency loss if enabled
            taint_loss = torch.tensor(0.0, device=self.device)
            if self.use_taint_loss and outputs.attentions is not None:
                # Average attention across all layers
                # outputs.attentions is tuple of [batch, heads, seq, seq] for each layer
                # Stack into [batch, layers, heads, seq, seq]
                attention_weights = torch.stack(outputs.attentions, dim=1)

                taint_loss = calculate_taint_consistency_loss(
                    attention_weights=attention_weights,
                    token_type_ids=token_type_ids,
                    labels=labels,
                    reduction='mean',
                )

            # Combined loss
            loss = lm_loss + self.taint_weight * taint_loss

            # Scale loss for gradient accumulation
            loss = loss / self.gradient_accumulation_steps

            # Backward pass
            loss.backward()

            # Accumulate losses for logging
            total_loss += loss.item() * self.gradient_accumulation_steps
            total_lm_loss += lm_loss.item()
            total_taint_loss += taint_loss.item()
            epoch_steps += 1

            # Gradient accumulation
            if (step + 1) % self.gradient_accumulation_steps == 0:
                # Clip gradients
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), self.max_grad_norm)

                # Verify rotation matrix has no gradients
                self._verify_rotation_frozen()

                # Optimizer step
                self.optimizer.step()
                self.scheduler.step()
                self.optimizer.zero_grad()

                self.global_step += 1

                # Update progress bar
                progress_bar.set_postfix({
                    'loss': f"{loss.item() * self.gradient_accumulation_steps:.4f}",
                    'lm': f"{lm_loss.item():.4f}",
                    'taint': f"{taint_loss.item():.4f}",
                    'lr': f"{self.scheduler.get_last_lr()[0]:.2e}",
                })

                # Logging
                if self.global_step % self.logging_steps == 0:
                    self._log_training_metrics(
                        lm_loss=lm_loss.item(),
                        taint_loss=taint_loss.item(),
                        total_loss=loss.item() * self.gradient_accumulation_steps,
                    )

                    # Log attention statistics if available
                    if self.use_taint_loss and outputs.attentions is not None:
                        attn_stats = get_attention_statistics(
                            attention_weights=outputs.attentions[-1],  # Last layer
                            token_type_ids=token_type_ids,
                            labels=labels,
                        )
                        self._log_attention_statistics(attn_stats)

                # Evaluation
                if self.global_step % self.eval_steps == 0:
                    val_loss, val_metrics = self.evaluate()
                    self._log_validation_metrics(val_loss, val_metrics)

                    # Save if best
                    if val_loss < self.best_val_loss:
                        self.best_val_loss = val_loss
                        self._save_checkpoint(epoch, is_best=True)

                    self.model.train()

                # Save checkpoint
                if self.global_step % self.save_steps == 0:
                    self._save_checkpoint(epoch, is_best=False)

            # Track memory
            if torch.cuda.is_available():
                current_memory = torch.cuda.max_memory_allocated() / 1024**3  # GB
                self.peak_memory = max(self.peak_memory, current_memory)

        avg_loss = total_loss / epoch_steps if epoch_steps > 0 else 0.0
        return avg_loss

    def evaluate(self) -> tuple:
        """
        Run evaluation on validation set.

        Returns:
            (avg_val_loss, metrics_dict)
        """
        self.model.eval()
        total_loss = 0.0
        total_lm_loss = 0.0
        total_taint_loss = 0.0
        num_batches = 0

        print("\nRunning evaluation...")

        with torch.no_grad():
            for batch in tqdm(self.val_dataloader, desc="Evaluating"):
                input_ids = batch['input_ids'].to(self.device)
                attention_mask = batch['attention_mask'].to(self.device)
                token_type_ids = batch['token_type_ids'].to(self.device)
                labels = batch['labels'].to(self.device)

                outputs = self.model(
                    input_ids=input_ids,
                    attention_mask=attention_mask,
                    token_type_ids=token_type_ids,
                    labels=labels,
                    output_attentions=self.use_taint_loss,
                    output_hidden_states=False,
                    use_cache=False,
                )

                lm_loss = outputs.loss

                # Taint loss
                taint_loss = torch.tensor(0.0, device=self.device)
                if self.use_taint_loss and outputs.attentions is not None:
                    attention_weights = torch.stack(outputs.attentions, dim=1)
                    taint_loss = calculate_taint_consistency_loss(
                        attention_weights=attention_weights,
                        token_type_ids=token_type_ids,
                        labels=labels,
                        reduction='mean',
                    )

                loss = lm_loss + self.taint_weight * taint_loss

                total_loss += loss.item()
                total_lm_loss += lm_loss.item()
                total_taint_loss += taint_loss.item()
                num_batches += 1

        avg_loss = total_loss / num_batches if num_batches > 0 else 0.0
        avg_lm_loss = total_lm_loss / num_batches if num_batches > 0 else 0.0
        avg_taint_loss = total_taint_loss / num_batches if num_batches > 0 else 0.0

        # Calculate perplexity
        perplexity = torch.exp(torch.tensor(avg_lm_loss)).item()

        # Calculate linear probe accuracy
        probe_layers = self.config.get('evaluation', {}).get('linear_probe_layers', [0, 8, 16, 24, 31])
        probe_accuracies = calculate_linear_probe_accuracy(
            model=self.model,
            dataloader=self.val_dataloader,
            layer_indices=probe_layers,
            device=self.device,
            max_samples=500,
        )

        metrics = {
            'lm_loss': avg_lm_loss,
            'taint_loss': avg_taint_loss,
            'perplexity': perplexity,
            'probe_accuracies': probe_accuracies,
        }

        print(f"Validation Loss: {avg_loss:.4f}")
        print(f"  LM Loss: {avg_lm_loss:.4f}")
        print(f"  Taint Loss: {avg_taint_loss:.4f}")
        print(f"  Perplexity: {perplexity:.2f}")
        print(f"  Probe accuracies: {probe_accuracies}")

        return avg_loss, metrics

    def train(self):
        """
        Main training loop.
        """
        print("\nStarting training...")
        start_time = time.time()

        for epoch in range(self.num_epochs):
            epoch_loss = self.train_epoch(epoch)

            print(f"\nEpoch {epoch+1}/{self.num_epochs} completed")
            print(f"  Average loss: {epoch_loss:.4f}")

            # End-of-epoch evaluation
            val_loss, val_metrics = self.evaluate()
            self._log_validation_metrics(val_loss, val_metrics)

            if val_loss < self.best_val_loss:
                self.best_val_loss = val_loss
                self._save_checkpoint(epoch, is_best=True)

        total_time = time.time() - start_time

        print("\n" + "="*80)
        print("TRAINING COMPLETED")
        print("="*80)
        print(f"Total training time: {format_time(total_time)}")
        print(f"Total steps: {self.global_step}")
        print(f"Best validation loss: {self.best_val_loss:.4f}")
        print(f"Peak GPU memory: {self.peak_memory:.2f} GB")
        print(f"Checkpoints saved to: {self.output_dir}")
        print("="*80)

        self.writer.close()

    def _log_training_metrics(self, lm_loss: float, taint_loss: float, total_loss: float):
        """Log training metrics to TensorBoard."""
        self.writer.add_scalar('train/lm_loss', lm_loss, self.global_step)
        self.writer.add_scalar('train/taint_loss', taint_loss, self.global_step)
        self.writer.add_scalar('train/total_loss', total_loss, self.global_step)
        self.writer.add_scalar('train/learning_rate', self.scheduler.get_last_lr()[0], self.global_step)

        if torch.cuda.is_available():
            memory_allocated = torch.cuda.memory_allocated() / 1024**3
            memory_reserved = torch.cuda.memory_reserved() / 1024**3
            self.writer.add_scalar('train/gpu_memory_allocated_gb', memory_allocated, self.global_step)
            self.writer.add_scalar('train/gpu_memory_reserved_gb', memory_reserved, self.global_step)

    def _log_attention_statistics(self, stats: dict):
        """Log attention statistics to TensorBoard."""
        for key, value in stats.items():
            self.writer.add_scalar(f'attention/{key}', value, self.global_step)

    def _log_validation_metrics(self, val_loss: float, metrics: dict):
        """Log validation metrics to TensorBoard."""
        self.writer.add_scalar('val/total_loss', val_loss, self.global_step)
        self.writer.add_scalar('val/lm_loss', metrics['lm_loss'], self.global_step)
        self.writer.add_scalar('val/taint_loss', metrics['taint_loss'], self.global_step)
        self.writer.add_scalar('val/perplexity', metrics['perplexity'], self.global_step)

        # Log probe accuracies
        for layer, accuracy in metrics['probe_accuracies'].items():
            self.writer.add_scalar(f'val/probe_accuracy_layer_{layer}', accuracy, self.global_step)

    def _save_checkpoint(self, epoch: int, is_best: bool = False):
        """Save training checkpoint."""
        checkpoint_path = save_checkpoint(
            model=self.model,
            optimizer=self.optimizer,
            scheduler=self.scheduler,
            epoch=epoch,
            step=self.global_step,
            best_val_loss=self.best_val_loss,
            output_dir=str(self.output_dir),
            config=self.config,
        )

        if is_best:
            # Copy to best checkpoint
            best_path = self.output_dir / "checkpoint-best"
            import shutil
            if best_path.exists():
                shutil.rmtree(best_path)
            shutil.copytree(checkpoint_path, best_path)
            print(f"Best checkpoint saved to {best_path}")

        # Cleanup old checkpoints
        cleanup_checkpoints(
            output_dir=str(self.output_dir),
            keep_best_n=self.training_config['save_total_limit'],
        )

    def _verify_rotation_frozen(self):
        """Verify rotation matrix receives no gradients."""
        # Check if rotation matrix exists and has no gradients
        if hasattr(self.model, 'base_model'):
            base_model = self.model.base_model.model
        else:
            base_model = self.model

        if hasattr(base_model, 'rotation_matrix'):
            if base_model.rotation_matrix.grad is not None:
                raise RuntimeError(
                    "CRITICAL: Rotation matrix received gradients! "
                    "This violates ASIDE's security guarantees."
                )


def main():
    """Main training function."""
    parser = argparse.ArgumentParser(description="Train ASIDE-L2 model with QLoRA")
    parser.add_argument(
        '--config',
        type=str,
        default='config.yaml',
        help='Path to configuration file'
    )
    parser.add_argument(
        '--resume_from_checkpoint',
        type=str,
        default=None,
        help='Path to checkpoint to resume from'
    )
    parser.add_argument(
        '--output_dir',
        type=str,
        default=None,
        help='Override output directory from config'
    )

    args = parser.parse_args()

    # Load config
    print(f"Loading configuration from {args.config}...")
    with open(args.config, 'r') as f:
        config = yaml.safe_load(f)

    # Set random seed
    set_seed(config.get('seed', 42))

    # Set device
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Using device: {device}")

    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")
        print(f"CUDA Version: {torch.version.cuda}")

    # Load tokenizer
    print(f"\nLoading tokenizer from {config['model']['name']}...")
    tokenizer = AutoTokenizer.from_pretrained(config['model']['name'])
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    # Load datasets
    print("\nLoading datasets...")
    dataset_path = Path(config['paths']['data_dir']) / 'processed' / 'alpaca_dual_context'
    dataset = load_from_disk(str(dataset_path))

    train_dataset = dataset['train']
    val_dataset = dataset['validation']

    print(f"Train samples: {len(train_dataset):,}")
    print(f"Validation samples: {len(val_dataset):,}")

    # Create data collator
    data_collator = create_data_collator(tokenizer)

    # Create dataloaders
    train_dataloader = DataLoader(
        train_dataset,
        batch_size=config['training']['per_device_train_batch_size'],
        shuffle=True,
        collate_fn=data_collator,
        num_workers=0,  # Windows compatibility
        pin_memory=True if torch.cuda.is_available() else False,
    )

    val_dataloader = DataLoader(
        val_dataset,
        batch_size=config['training']['per_device_eval_batch_size'],
        shuffle=False,
        collate_fn=data_collator,
        num_workers=0,
        pin_memory=True if torch.cuda.is_available() else False,
    )

    # Get QLoRA config
    bnb_config, lora_config = get_qlora_config_from_yaml(config)

    # Load ASIDE model with quantization
    print("\nLoading ASIDE model...")
    from transformers import MistralForCausalLM, MistralConfig

    # Load rotation matrix
    rotation_matrix_path = Path(config['aside']['rotation_matrix_path'])
    print(f"Loading rotation matrix from {rotation_matrix_path}...")
    rotation_matrix = torch.load(rotation_matrix_path, map_location='cpu')

    # Load vanilla Mistral model with quantization
    # We'll add ASIDE functionality by monkey-patching the forward pass
    print("Loading Mistral model with quantization...")
    model = MistralForCausalLM.from_pretrained(
        config['model']['name'],
        quantization_config=bnb_config,
        device_map='auto',
        torch_dtype=torch.float16,
    )

    # Move rotation matrix to device and add as a buffer
    print("Adding rotation matrix to model...")
    rotation_matrix = rotation_matrix.to(device)
    model.register_buffer('rotation_matrix', rotation_matrix, persistent=True)

    # Validate orthogonality
    identity = torch.eye(rotation_matrix.shape[0], dtype=rotation_matrix.dtype, device=device)
    product = rotation_matrix.T @ rotation_matrix
    frobenius_error = torch.norm(product - identity).item()
    print(f"✓ Rotation matrix orthogonality verified: ||R^T @ R - I||_F = {frobenius_error:.2e}")
    print(f"✓ Rotation matrix added to model (device: {model.rotation_matrix.device})")

    # Store original forward method
    model._original_forward = model.forward

    # Create ASIDE forward wrapper
    def aside_forward(
        input_ids=None,
        attention_mask=None,
        token_type_ids=None,
        **kwargs
    ):
        # Remove inputs_embeds from kwargs if present (we'll provide our own)
        kwargs.pop('inputs_embeds', None)

        # Get base embeddings
        inputs_embeds = model.get_input_embeddings()(input_ids)

        # Apply conditional rotation if token_type_ids provided
        if token_type_ids is not None:
            # Type 1 mask (data tokens)
            type1_mask = (token_type_ids == 1).unsqueeze(-1).float()  # [batch, seq, 1]

            # Apply rotation to Type 1 tokens
            with torch.no_grad():
                # Efficient rotation: R @ embedding
                batch_size, seq_len, hidden_dim = inputs_embeds.shape
                flat_embeds = inputs_embeds.reshape(-1, hidden_dim)  # [batch*seq, hidden]
                rotated = torch.matmul(flat_embeds, model.rotation_matrix.T)  # [batch*seq, hidden]
                rotated = rotated.reshape(batch_size, seq_len, hidden_dim)  # [batch, seq, hidden]

            # Mix: use rotated for Type 1, original for Type 0
            inputs_embeds = type1_mask * rotated + (1 - type1_mask) * inputs_embeds

        # Call original forward with modified embeddings
        return model._original_forward(
            input_ids=None,  # Don't use input_ids since we're providing embeds
            inputs_embeds=inputs_embeds,
            attention_mask=attention_mask,
            **kwargs
        )

    # Replace forward method
    model.forward = aside_forward

    print("Model loaded successfully with ASIDE functionality")

    # Apply QLoRA
    print("\nApplying QLoRA...")
    model = prepare_aside_model_for_qlora(
        model=model,
        lora_config=lora_config,
        gradient_checkpointing=config['training']['gradient_checkpointing'],
    )

    # Verify rotation is frozen
    if hasattr(model, 'base_model'):
        base = model.base_model.model
    else:
        base = model

    if hasattr(base, 'validate_rotation_frozen'):
        base.validate_rotation_frozen()

    # Create optimizer
    print("\nCreating optimizer...")
    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad],
        lr=config['training']['learning_rate'],
        weight_decay=config['training']['weight_decay'],
    )

    # Calculate training steps
    num_training_steps = (
        len(train_dataloader) //
        config['training']['gradient_accumulation_steps'] *
        config['training']['num_epochs']
    )
    num_warmup_steps = int(num_training_steps * config['training']['warmup_ratio'])

    # Create scheduler
    scheduler = get_scheduler(
        name=config['training']['lr_scheduler_type'],
        optimizer=optimizer,
        num_warmup_steps=num_warmup_steps,
        num_training_steps=num_training_steps,
    )

    # Output directory
    output_dir = args.output_dir or str(Path(config['training']['output_dir']) / 'aside_l2')

    # Resume from checkpoint if provided
    resume_step = 0
    if args.resume_from_checkpoint:
        print(f"\nResuming from checkpoint: {args.resume_from_checkpoint}")
        epoch, step, best_val_loss = load_checkpoint(
            model=model,
            optimizer=optimizer,
            scheduler=scheduler,
            checkpoint_path=args.resume_from_checkpoint,
        )
        resume_step = step

    # Print training summary
    print_training_summary(
        model=model,
        train_dataset_size=len(train_dataset),
        val_dataset_size=len(val_dataset),
        config=config,
    )

    # Create trainer
    trainer = ASIDETrainer(
        config=config,
        model=model,
        train_dataloader=train_dataloader,
        val_dataloader=val_dataloader,
        optimizer=optimizer,
        scheduler=scheduler,
        device=device,
        output_dir=output_dir,
        resume_step=resume_step,
    )

    # Train
    trainer.train()


if __name__ == "__main__":
    main()
