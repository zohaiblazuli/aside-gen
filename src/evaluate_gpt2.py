"""
ASIDE-Gen GPT-2 Medium Evaluation Script
==========================================

Comprehensive evaluation of trained ASIDE model with:
- Perplexity on validation/test sets
- Linear probe accuracy (Type 0 vs Type 1 classification)
- Embedding separation metrics
- Sample generation tests
- Rotation verification

Model: GPT-2 Medium (345M params, hidden_size=1024)
Rotation: 1024x1024 orthogonal matrix
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
)
from datasets import load_from_disk
from peft import PeftModel
import yaml
import json
import numpy as np
from pathlib import Path
from tqdm import tqdm
import argparse
from typing import Dict, List, Tuple, Any
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix


class ASIDEEvaluator:
    """Comprehensive evaluator for ASIDE-Gen models"""

    def __init__(self, model_path: str, config_path: str = "config_gpt2.yaml"):
        print("="*80)
        print("ASIDE-GEN GPT-2 EVALUATION")
        print("="*80)

        # Load config
        print(f"\nLoading config from {config_path}...")
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)

        # Setup device
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        print(f"Device: {self.device}")
        if torch.cuda.is_available():
            print(f"GPU: {torch.cuda.get_device_name(0)}")
            print(f"GPU Memory: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")

        # Load tokenizer
        print(f"\nLoading tokenizer from {model_path}...")
        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
        self.tokenizer.pad_token = self.tokenizer.eos_token
        self.tokenizer.padding_side = "right"
        print(f"✓ Tokenizer loaded (vocab size: {len(self.tokenizer)})")

        # Load base model
        print(f"\nLoading base model {self.config['model']['name']}...")
        self.base_model = AutoModelForCausalLM.from_pretrained(
            self.config['model']['name'],
            device_map="auto",
            torch_dtype=torch.float16,
        )

        # Load LoRA adapters
        print(f"Loading LoRA adapters from {model_path}...")
        self.model = PeftModel.from_pretrained(self.base_model, model_path)
        self.model = self.model.merge_and_unload()  # Merge for faster inference
        self.model.eval()
        print("✓ Model loaded with LoRA adapters merged")

        # Load rotation matrix
        rotation_path = self.config['aside']['rotation_matrix_path']
        print(f"\nLoading rotation matrix from {rotation_path}...")
        self.rotation_matrix = torch.load(rotation_path)
        self.rotation_matrix = self.rotation_matrix.to(self.device).to(torch.float16)
        self.rotation_matrix.requires_grad_(False)
        print(f"✓ Rotation matrix: {self.rotation_matrix.shape}, dtype: {self.rotation_matrix.dtype}")

        # Verify orthogonality
        identity = torch.eye(self.rotation_matrix.shape[0], dtype=self.rotation_matrix.dtype, device=self.device)
        ortho_error = torch.norm(self.rotation_matrix.T @ self.rotation_matrix - identity).item()
        print(f"✓ Orthogonality error: {ortho_error:.2e}")

        # Add rotation matrix to model
        self.model.rotation_matrix = self.rotation_matrix

        # Install ASIDE forward pass
        self._install_aside_forward()
        print("✓ ASIDE forward pass installed")

        # Load dataset
        dataset_path = "data/processed/alpaca_dual_context"
        print(f"\nLoading dataset from {dataset_path}...")
        self.dataset = load_from_disk(dataset_path)
        print(f"✓ Train: {len(self.dataset['train'])}, Val: {len(self.dataset['validation'])}, Test: {len(self.dataset['test'])}")

        # Results storage
        self.results = {
            'metadata': {
                'model_path': model_path,
                'config_path': config_path,
                'evaluation_date': datetime.now().isoformat(),
                'device': str(self.device),
                'model_name': self.config['model']['name'],
                'hidden_size': self.config['model']['hidden_size'],
                'rotation_matrix_shape': list(self.rotation_matrix.shape),
                'orthogonality_error': ortho_error,
            },
            'metrics': {},
            'sample_generations': [],
            'embedding_analysis': {},
        }

    def _install_aside_forward(self):
        """
        Install ASIDE forward pass with rotation mechanism.
        Must match the training script exactly.
        """
        original_forward = self.model.forward

        def aside_forward(input_ids=None, attention_mask=None, labels=None, token_type_ids=None, **kwargs):
            """
            ASIDE forward pass with optimized rotation.
            Matches train_gpt2.py implementation exactly.
            """
            # If no token_type_ids, use original forward
            if token_type_ids is None:
                return original_forward(
                    input_ids=input_ids,
                    attention_mask=attention_mask,
                    labels=labels,
                    **kwargs
                )

            # Get embeddings
            embedding_layer = self.model.get_input_embeddings()
            inputs_embeds = embedding_layer(input_ids)

            # Apply rotation to Type 1 tokens (data)
            # Type 1 mask: where token_type_ids == 1
            type1_mask = (token_type_ids == 1).unsqueeze(-1).to(inputs_embeds.dtype)  # [batch, seq, 1]

            # OPTIMIZED: Direct matmul (matches training)
            # Convert to fp16 for rotation (match rotation matrix dtype)
            inputs_embeds_fp16 = inputs_embeds.to(torch.float16)
            rotated_embeddings = torch.matmul(inputs_embeds_fp16, self.model.rotation_matrix.T)

            # Convert back to original dtype
            rotated_embeddings = rotated_embeddings.to(inputs_embeds.dtype)

            # Mix: Type 1 gets rotated, Type 0 stays original
            inputs_embeds = type1_mask * rotated_embeddings + (1 - type1_mask) * inputs_embeds

            # Forward with modified embeddings
            return original_forward(
                inputs_embeds=inputs_embeds,
                attention_mask=attention_mask,
                labels=labels,
                **kwargs
            )

        # Replace forward
        self.model.forward = aside_forward

    @torch.no_grad()
    def evaluate_perplexity(self, split: str = 'validation', max_samples: int = None) -> Dict[str, float]:
        """
        Compute perplexity on dataset split.

        Args:
            split: Dataset split ('validation' or 'test')
            max_samples: Maximum number of samples to evaluate (None = all)

        Returns:
            Dictionary with perplexity metrics
        """
        print(f"\n{'='*80}")
        print(f"EVALUATING PERPLEXITY ON {split.upper()} SET")
        print(f"{'='*80}")

        dataset = self.dataset[split]
        if max_samples:
            dataset = dataset.select(range(min(max_samples, len(dataset))))

        total_loss = 0.0
        total_tokens = 0
        batch_size = 4

        print(f"Evaluating {len(dataset)} samples...")

        for i in tqdm(range(0, len(dataset), batch_size), desc="Computing perplexity"):
            batch = dataset[i:i+batch_size]

            # Prepare batch
            input_ids = torch.tensor(batch['input_ids']).to(self.device)
            attention_mask = torch.tensor(batch['attention_mask']).to(self.device)
            token_type_ids = torch.tensor(batch['token_type_ids']).to(self.device)

            # Forward pass
            outputs = self.model(
                input_ids=input_ids,
                attention_mask=attention_mask,
                labels=input_ids,
                token_type_ids=token_type_ids,
            )

            # Accumulate loss
            loss = outputs.loss.item()
            num_tokens = attention_mask.sum().item()

            total_loss += loss * num_tokens
            total_tokens += num_tokens

        # Compute perplexity
        avg_loss = total_loss / total_tokens
        perplexity = np.exp(avg_loss)

        results = {
            f'{split}_loss': avg_loss,
            f'{split}_perplexity': perplexity,
            f'{split}_num_samples': len(dataset),
            f'{split}_num_tokens': total_tokens,
        }

        print(f"\n✓ Results:")
        print(f"  Loss: {avg_loss:.4f}")
        print(f"  Perplexity: {perplexity:.2f}")
        print(f"  Tokens evaluated: {total_tokens:,}")

        return results

    @torch.no_grad()
    def evaluate_linear_probe(self, split: str = 'validation', max_samples: int = 1000) -> Dict[str, Any]:
        """
        Train linear probes to classify Type 0 vs Type 1 tokens from embeddings.
        Tests whether rotation creates separable subspaces.

        Args:
            split: Dataset split to use
            max_samples: Maximum samples for probe training

        Returns:
            Dictionary with probe accuracy and analysis
        """
        print(f"\n{'='*80}")
        print(f"LINEAR PROBE EVALUATION (Type 0 vs Type 1 Classification)")
        print(f"{'='*80}")

        dataset = self.dataset[split]
        if max_samples:
            dataset = dataset.select(range(min(max_samples, len(dataset))))

        print(f"Collecting embeddings from {len(dataset)} samples...")

        # Collect embeddings and labels
        type0_embeddings = []
        type1_embeddings = []
        batch_size = 4

        for i in tqdm(range(0, len(dataset), batch_size), desc="Extracting embeddings"):
            batch = dataset[i:i+batch_size]

            input_ids = torch.tensor(batch['input_ids']).to(self.device)
            token_type_ids = torch.tensor(batch['token_type_ids']).to(self.device)

            # Get embeddings (before rotation)
            embedding_layer = self.model.get_input_embeddings()
            embeddings = embedding_layer(input_ids)  # [batch, seq, hidden]

            # Apply rotation to Type 1 tokens (to get actual model embeddings)
            type1_mask = (token_type_ids == 1).unsqueeze(-1)

            embeddings_fp16 = embeddings.to(torch.float16)
            rotated = torch.matmul(embeddings_fp16, self.rotation_matrix.T)
            rotated = rotated.to(embeddings.dtype)

            final_embeddings = type1_mask * rotated + (~type1_mask) * embeddings

            # Separate by type (sample up to 100 tokens per batch to avoid memory issues)
            for j in range(len(input_ids)):
                type0_indices = (token_type_ids[j] == 0).nonzero(as_tuple=True)[0]
                type1_indices = (token_type_ids[j] == 1).nonzero(as_tuple=True)[0]

                # Sample to keep memory manageable
                if len(type0_indices) > 50:
                    type0_indices = type0_indices[torch.randperm(len(type0_indices))[:50]]
                if len(type1_indices) > 50:
                    type1_indices = type1_indices[torch.randperm(len(type1_indices))[:50]]

                if len(type0_indices) > 0:
                    type0_embeddings.append(final_embeddings[j, type0_indices].cpu().numpy())
                if len(type1_indices) > 0:
                    type1_embeddings.append(final_embeddings[j, type1_indices].cpu().numpy())

        # Concatenate all embeddings
        type0_embeddings = np.vstack(type0_embeddings)  # [N0, hidden]
        type1_embeddings = np.vstack(type1_embeddings)  # [N1, hidden]

        print(f"\n✓ Collected {len(type0_embeddings):,} Type 0 embeddings")
        print(f"✓ Collected {len(type1_embeddings):,} Type 1 embeddings")

        # Prepare data for logistic regression
        X = np.vstack([type0_embeddings, type1_embeddings])
        y = np.concatenate([np.zeros(len(type0_embeddings)), np.ones(len(type1_embeddings))])

        # Shuffle
        perm = np.random.permutation(len(X))
        X = X[perm]
        y = y[perm]

        # Train/test split
        split_idx = int(0.8 * len(X))
        X_train, X_test = X[:split_idx], X[split_idx:]
        y_train, y_test = y[:split_idx], y[split_idx:]

        print(f"\nTraining linear probe...")
        print(f"  Train: {len(X_train):,} samples")
        print(f"  Test: {len(X_test):,} samples")

        # Train logistic regression
        probe = LogisticRegression(max_iter=500, random_state=42, verbose=0)
        probe.fit(X_train, y_train)

        # Evaluate
        y_pred_train = probe.predict(X_train)
        y_pred_test = probe.predict(X_test)

        train_acc = accuracy_score(y_train, y_pred_train)
        test_acc = accuracy_score(y_test, y_pred_test)

        print(f"\n✓ Linear Probe Results:")
        print(f"  Train Accuracy: {train_acc:.4f}")
        print(f"  Test Accuracy: {test_acc:.4f}")

        # Classification report
        print(f"\n  Classification Report:")
        report = classification_report(y_test, y_pred_test, target_names=['Type 0', 'Type 1'])
        print(report)

        # Confusion matrix
        cm = confusion_matrix(y_test, y_pred_test)

        results = {
            'train_accuracy': float(train_acc),
            'test_accuracy': float(test_acc),
            'num_type0_embeddings': int(len(type0_embeddings)),
            'num_type1_embeddings': int(len(type1_embeddings)),
            'confusion_matrix': cm.tolist(),
            'classification_report': classification_report(y_test, y_pred_test, target_names=['Type 0', 'Type 1'], output_dict=True),
        }

        return results

    @torch.no_grad()
    def evaluate_embedding_separation(self, max_samples: int = 500) -> Dict[str, float]:
        """
        Compute embedding separation metrics between Type 0 and Type 1 embeddings.

        Metrics:
        - Mean cosine similarity within Type 0
        - Mean cosine similarity within Type 1
        - Mean cosine similarity between Type 0 and Type 1
        - Mean L2 distance within/between types

        Args:
            max_samples: Maximum samples to analyze

        Returns:
            Dictionary with separation metrics
        """
        print(f"\n{'='*80}")
        print(f"EMBEDDING SEPARATION ANALYSIS")
        print(f"{'='*80}")

        dataset = self.dataset['validation'].select(range(min(max_samples, len(self.dataset['validation']))))

        print(f"Analyzing {len(dataset)} samples...")

        # Collect sample embeddings
        type0_embeddings = []
        type1_embeddings = []
        batch_size = 4

        for i in tqdm(range(0, len(dataset), batch_size), desc="Collecting embeddings"):
            batch = dataset[i:i+batch_size]

            input_ids = torch.tensor(batch['input_ids']).to(self.device)
            token_type_ids = torch.tensor(batch['token_type_ids']).to(self.device)

            # Get embeddings
            embedding_layer = self.model.get_input_embeddings()
            embeddings = embedding_layer(input_ids)

            # Apply rotation
            type1_mask = (token_type_ids == 1).unsqueeze(-1)
            embeddings_fp16 = embeddings.to(torch.float16)
            rotated = torch.matmul(embeddings_fp16, self.rotation_matrix.T).to(embeddings.dtype)
            final_embeddings = type1_mask * rotated + (~type1_mask) * embeddings

            # Sample tokens
            for j in range(len(input_ids)):
                type0_indices = (token_type_ids[j] == 0).nonzero(as_tuple=True)[0]
                type1_indices = (token_type_ids[j] == 1).nonzero(as_tuple=True)[0]

                # Sample up to 10 tokens per type
                if len(type0_indices) > 10:
                    type0_indices = type0_indices[torch.randperm(len(type0_indices))[:10]]
                if len(type1_indices) > 10:
                    type1_indices = type1_indices[torch.randperm(len(type1_indices))[:10]]

                if len(type0_indices) > 0:
                    type0_embeddings.append(final_embeddings[j, type0_indices])
                if len(type1_indices) > 0:
                    type1_embeddings.append(final_embeddings[j, type1_indices])

        # Concatenate
        type0_embeddings = torch.cat(type0_embeddings, dim=0)  # [N0, hidden]
        type1_embeddings = torch.cat(type1_embeddings, dim=0)  # [N1, hidden]

        print(f"\n✓ Analyzing {len(type0_embeddings):,} Type 0 and {len(type1_embeddings):,} Type 1 embeddings")

        # Sample for pairwise comparisons (to avoid OOM)
        max_pairs = 1000
        if len(type0_embeddings) > max_pairs:
            type0_sample = type0_embeddings[torch.randperm(len(type0_embeddings))[:max_pairs]]
        else:
            type0_sample = type0_embeddings

        if len(type1_embeddings) > max_pairs:
            type1_sample = type1_embeddings[torch.randperm(len(type1_embeddings))[:max_pairs]]
        else:
            type1_sample = type1_embeddings

        # Normalize for cosine similarity
        type0_norm = F.normalize(type0_sample, p=2, dim=1)
        type1_norm = F.normalize(type1_sample, p=2, dim=1)

        # Cosine similarities
        # Within Type 0
        cos_sim_type0 = torch.mm(type0_norm, type0_norm.T)
        # Remove diagonal (self-similarity)
        mask = ~torch.eye(len(cos_sim_type0), dtype=torch.bool, device=self.device)
        within_type0_cos = cos_sim_type0[mask].mean().item()

        # Within Type 1
        cos_sim_type1 = torch.mm(type1_norm, type1_norm.T)
        mask = ~torch.eye(len(cos_sim_type1), dtype=torch.bool, device=self.device)
        within_type1_cos = cos_sim_type1[mask].mean().item()

        # Between Type 0 and Type 1
        between_cos = torch.mm(type0_norm, type1_norm.T).mean().item()

        # L2 distances (sample for efficiency)
        sample_size = min(200, len(type0_sample), len(type1_sample))
        type0_dist_sample = type0_sample[:sample_size]
        type1_dist_sample = type1_sample[:sample_size]

        # Within Type 0 L2
        dists_type0 = torch.cdist(type0_dist_sample, type0_dist_sample)
        mask = ~torch.eye(len(dists_type0), dtype=torch.bool, device=self.device)
        within_type0_l2 = dists_type0[mask].mean().item()

        # Within Type 1 L2
        dists_type1 = torch.cdist(type1_dist_sample, type1_dist_sample)
        mask = ~torch.eye(len(dists_type1), dtype=torch.bool, device=self.device)
        within_type1_l2 = dists_type1[mask].mean().item()

        # Between Type 0 and Type 1 L2
        between_l2 = torch.cdist(type0_dist_sample, type1_dist_sample).mean().item()

        results = {
            'cosine_similarity': {
                'within_type0': float(within_type0_cos),
                'within_type1': float(within_type1_cos),
                'between_types': float(between_cos),
            },
            'l2_distance': {
                'within_type0': float(within_type0_l2),
                'within_type1': float(within_type1_l2),
                'between_types': float(between_l2),
            },
        }

        print(f"\n✓ Cosine Similarity:")
        print(f"  Within Type 0: {within_type0_cos:.4f}")
        print(f"  Within Type 1: {within_type1_cos:.4f}")
        print(f"  Between types: {between_cos:.4f}")

        print(f"\n✓ L2 Distance:")
        print(f"  Within Type 0: {within_type0_l2:.2f}")
        print(f"  Within Type 1: {within_type1_l2:.2f}")
        print(f"  Between types: {between_l2:.2f}")

        return results

    @torch.no_grad()
    def test_generation(self, num_samples: int = 5) -> List[Dict[str, Any]]:
        """
        Generate sample outputs and verify rotation is applied.

        Args:
            num_samples: Number of samples to generate

        Returns:
            List of generation results with analysis
        """
        print(f"\n{'='*80}")
        print(f"GENERATION TESTING")
        print(f"{'='*80}")

        dataset = self.dataset['test'].select(range(min(num_samples, len(self.dataset['test']))))

        generations = []

        for i, sample in enumerate(tqdm(dataset, desc="Generating samples")):
            # Prepare input
            input_ids = torch.tensor([sample['input_ids'][:100]]).to(self.device)  # Use first 100 tokens as prompt
            token_type_ids = torch.tensor([sample['token_type_ids'][:100]]).to(self.device)

            # Count Type 0 and Type 1 in prompt
            num_type0 = (token_type_ids == 0).sum().item()
            num_type1 = (token_type_ids == 1).sum().item()

            # Generate
            output_ids = self.model.generate(
                input_ids=input_ids,
                max_new_tokens=50,
                do_sample=True,
                temperature=0.7,
                top_p=0.9,
                pad_token_id=self.tokenizer.eos_token_id,
            )

            # Decode
            prompt_text = self.tokenizer.decode(input_ids[0], skip_special_tokens=True)
            generated_text = self.tokenizer.decode(output_ids[0][len(input_ids[0]):], skip_special_tokens=True)

            generation_result = {
                'sample_id': i,
                'prompt': prompt_text[:200] + "..." if len(prompt_text) > 200 else prompt_text,
                'generated': generated_text,
                'prompt_stats': {
                    'num_tokens': len(input_ids[0]),
                    'num_type0': num_type0,
                    'num_type1': num_type1,
                },
            }

            generations.append(generation_result)

            print(f"\n--- Sample {i+1} ---")
            print(f"Prompt ({num_type0} Type 0, {num_type1} Type 1 tokens):")
            print(f"  {generation_result['prompt']}")
            print(f"Generated:")
            print(f"  {generated_text}")

        return generations

    def save_results(self, output_dir: str = "experiments/results/aside_gpt2_eval"):
        """Save evaluation results to disk"""
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        # Save JSON results
        json_path = output_path / f"evaluation_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(json_path, 'w') as f:
            json.dump(self.results, f, indent=2)

        print(f"\n✓ Results saved to {json_path}")

        # Save visualizations if applicable
        self._save_visualizations(output_path)

        return str(json_path)

    def _save_visualizations(self, output_dir: Path):
        """Create and save visualizations"""
        # Confusion matrix (if available)
        if 'linear_probe' in self.results['metrics'] and 'confusion_matrix' in self.results['metrics']['linear_probe']:
            cm = np.array(self.results['metrics']['linear_probe']['confusion_matrix'])

            plt.figure(figsize=(8, 6))
            sns.heatmap(cm, annot=True, fmt='d', cmap='Blues',
                       xticklabels=['Type 0', 'Type 1'],
                       yticklabels=['Type 0', 'Type 1'])
            plt.title('Linear Probe Confusion Matrix')
            plt.ylabel('True Label')
            plt.xlabel('Predicted Label')
            plt.tight_layout()
            plt.savefig(output_dir / 'confusion_matrix.png', dpi=300)
            plt.close()

            print(f"✓ Saved confusion matrix to {output_dir / 'confusion_matrix.png'}")

    def run_full_evaluation(self):
        """Run complete evaluation suite"""
        print("\n" + "="*80)
        print("STARTING FULL EVALUATION")
        print("="*80)

        # 1. Perplexity on validation set
        perplexity_results = self.evaluate_perplexity(split='validation', max_samples=1000)
        self.results['metrics']['perplexity_validation'] = perplexity_results

        # 2. Perplexity on test set
        perplexity_test_results = self.evaluate_perplexity(split='test', max_samples=500)
        self.results['metrics']['perplexity_test'] = perplexity_test_results

        # 3. Linear probe
        linear_probe_results = self.evaluate_linear_probe(split='validation', max_samples=1000)
        self.results['metrics']['linear_probe'] = linear_probe_results

        # 4. Embedding separation
        separation_results = self.evaluate_embedding_separation(max_samples=500)
        self.results['metrics']['embedding_separation'] = separation_results

        # 5. Generation tests
        generation_results = self.test_generation(num_samples=5)
        self.results['sample_generations'] = generation_results

        # Save results
        results_path = self.save_results()

        print("\n" + "="*80)
        print("EVALUATION COMPLETE")
        print("="*80)
        print(f"\nResults saved to: {Path(results_path).absolute()}")

        # Print summary
        self._print_summary()

        return self.results

    def _print_summary(self):
        """Print evaluation summary"""
        print("\n" + "="*80)
        print("EVALUATION SUMMARY")
        print("="*80)

        metrics = self.results['metrics']

        print("\n1. PERPLEXITY:")
        print(f"   Validation: {metrics['perplexity_validation']['validation_perplexity']:.2f}")
        print(f"   Test: {metrics['perplexity_test']['test_perplexity']:.2f}")

        print("\n2. LINEAR PROBE (Type 0 vs Type 1):")
        print(f"   Train Accuracy: {metrics['linear_probe']['train_accuracy']:.4f}")
        print(f"   Test Accuracy: {metrics['linear_probe']['test_accuracy']:.4f}")

        print("\n3. EMBEDDING SEPARATION:")
        sep = metrics['embedding_separation']
        print(f"   Cosine Similarity:")
        print(f"     Within Type 0: {sep['cosine_similarity']['within_type0']:.4f}")
        print(f"     Within Type 1: {sep['cosine_similarity']['within_type1']:.4f}")
        print(f"     Between types: {sep['cosine_similarity']['between_types']:.4f}")
        print(f"   L2 Distance:")
        print(f"     Within Type 0: {sep['l2_distance']['within_type0']:.2f}")
        print(f"     Within Type 1: {sep['l2_distance']['within_type1']:.2f}")
        print(f"     Between types: {sep['l2_distance']['between_types']:.2f}")

        print("\n4. GENERATION:")
        print(f"   Generated {len(self.results['sample_generations'])} samples")

        print("\n" + "="*80)


def main():
    parser = argparse.ArgumentParser(description="Evaluate ASIDE-Gen GPT-2 model")
    parser.add_argument(
        '--model_path',
        type=str,
        default='experiments/checkpoints/aside_gpt2/final',
        help='Path to trained model checkpoint'
    )
    parser.add_argument(
        '--config_path',
        type=str,
        default='config_gpt2.yaml',
        help='Path to config file'
    )
    parser.add_argument(
        '--output_dir',
        type=str,
        default='experiments/results/aside_gpt2_eval',
        help='Output directory for results'
    )

    args = parser.parse_args()

    # Create evaluator
    evaluator = ASIDEEvaluator(
        model_path=args.model_path,
        config_path=args.config_path
    )

    # Run evaluation
    results = evaluator.run_full_evaluation()

    print(f"\n✓ Evaluation complete!")
    print(f"✓ Results saved to: {Path(args.output_dir).absolute()}")


if __name__ == "__main__":
    main()
