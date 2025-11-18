"""
ASIDE-Gen Model Architecture for Mistral 7B
=============================================

Implements the complete ASIDE-Gen (Attention-based Semantic Isolation for Data Embeddings
- Generative) architecture for Mistral 7B.

Three Core Components:
1. Token Type Conditioning - Assigns Type 0 (trusted) vs Type 1 (untrusted) to tokens
2. Isoclinic Rotation Matrix R - Orthogonal rotation applied to Type 1 embeddings
3. Generative Taint Tracking - Marks generated tokens as tainted based on attention

Mathematical Foundation:
    E'(token, type) = {
        E(token)        if type == 0 (instruction)
        R @ E(token)    if type == 1 (data)
    }

Where R is orthogonal (R^T @ R = I), preserving ||R @ e|| = ||e||.

This creates geometric separation in embedding space between trusted instructions
and untrusted data, making prompt injection attacks detectable and blockable.

Author: ASIDE Neural Architect
Target: Mistral-7B-Instruct-v0.2
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import MistralForCausalLM, MistralConfig, AutoTokenizer
from transformers.modeling_outputs import CausalLMOutputWithPast
from typing import Optional, Tuple, Union, Dict, List, Any
import warnings

from taint_tracker import TaintTracker, compute_taint_score, GenerationTaintReport
from rotation_matrix import (
    generate_orthogonal_matrix,
    validate_orthogonality,
    validate_norm_preservation,
    load_rotation_matrix
)


class ASIDEGenMistral(MistralForCausalLM):
    """
    ASIDE-Gen Enhanced Mistral Model with Complete Protection Suite.

    This model provides:
    1. Token-type-conditioned embeddings (rotation for Type 1)
    2. Attention-based taint tracking during generation
    3. Configurable blocking/flagging of tainted outputs
    4. Full compatibility with HuggingFace transformers API

    Security Properties:
    - Geometric separation between trusted and untrusted tokens
    - Taint propagation tracking prevents chained exploits
    - Non-learnable rotation matrix (frozen during any fine-tuning)
    """

    def __init__(
        self,
        config: MistralConfig,
        rotation_matrix: Optional[torch.Tensor] = None,
        validate_rotation: bool = True,
        taint_threshold: float = 0.3,
    ):
        """
        Initialize ASIDE-Gen Mistral model.

        Args:
            config: MistralConfig object
            rotation_matrix: Pre-generated orthogonal matrix [hidden_size, hidden_size]
                           If None, generates new one with seed=42
            validate_rotation: Whether to verify orthogonality
            taint_threshold: Default threshold for taint tracking
        """
        super().__init__(config)

        hidden_size = config.hidden_size

        # Generate or validate rotation matrix
        if rotation_matrix is None:
            print(f"Generating orthogonal rotation matrix for hidden_size={hidden_size}...")
            rotation_matrix = generate_orthogonal_matrix(hidden_size, seed=42)

        # Validate dimensions
        if rotation_matrix.shape != (hidden_size, hidden_size):
            raise ValueError(
                f"Rotation matrix shape {rotation_matrix.shape} does not match "
                f"hidden_size {hidden_size}. Expected ({hidden_size}, {hidden_size})"
            )

        # Validate orthogonality
        if validate_rotation:
            ortho_check = validate_orthogonality(rotation_matrix, verbose=False)
            if not ortho_check['is_orthogonal']:
                warnings.warn(
                    f"Rotation matrix is not orthogonal! Max deviation: {ortho_check['max_deviation']:.2e}. "
                    f"This will compromise security guarantees."
                )
            else:
                print(f"  Rotation matrix orthogonality verified: ||R^T @ R - I||_F = {ortho_check['frobenius_error']:.2e}")

        # Register rotation matrix as buffer (NON-LEARNABLE)
        self.register_buffer('rotation_matrix', rotation_matrix.to(torch.float32), persistent=True)

        # Store configuration
        self.aside_config = {
            'hidden_size': hidden_size,
            'taint_threshold': taint_threshold,
            'rotation_matrix_dtype': str(rotation_matrix.dtype),
        }

        # Initialize taint tracker
        self.taint_tracker = TaintTracker(threshold=taint_threshold)

        print(f"ASIDE-Gen Mistral initialized:")
        print(f"  Hidden size: {hidden_size}")
        print(f"  Rotation matrix: {rotation_matrix.shape}")
        print(f"  Taint threshold: {taint_threshold}")
        print(f"  Rotation matrix is frozen: True (registered as buffer)")

    def _apply_conditional_rotation(
        self,
        embeddings: torch.Tensor,
        token_type_ids: torch.Tensor
    ) -> torch.Tensor:
        """
        Apply rotation R conditionally based on token_type_ids.

        Core ASIDE operation:
            - Type 0 (trusted instruction): embeddings unchanged
            - Type 1 (untrusted data): R @ embeddings

        This creates geometric separation while preserving norms.

        Args:
            embeddings: [batch_size, seq_len, hidden_dim]
            token_type_ids: [batch_size, seq_len] with values in {0, 1}

        Returns:
            Conditionally rotated embeddings [batch_size, seq_len, hidden_dim]
        """
        batch_size, seq_len, hidden_dim = embeddings.shape

        # Validate shapes
        assert token_type_ids.shape == (batch_size, seq_len), \
            f"token_type_ids shape {token_type_ids.shape} doesn't match embeddings batch/seq"

        # Ensure rotation matrix is on correct device and dtype
        if self.rotation_matrix.device != embeddings.device:
            self.rotation_matrix = self.rotation_matrix.to(embeddings.device)
        if self.rotation_matrix.dtype != embeddings.dtype:
            # Cast rotation matrix to match embeddings
            rotation_matrix = self.rotation_matrix.to(embeddings.dtype)
        else:
            rotation_matrix = self.rotation_matrix

        # Apply rotation with NO gradient flow to R
        with torch.no_grad():
            # Efficient batched rotation:
            # We need R @ e for each position where type==1

            # Flatten embeddings for matrix multiply
            flat_embeddings = embeddings.view(batch_size * seq_len, hidden_dim)  # [B*S, H]

            # Flatten token types to match
            flat_types = token_type_ids.view(-1)  # [B*S]

            # Find Type 1 positions
            type1_mask = (flat_types == 1)
            num_type1 = type1_mask.sum().item()

            if num_type1 > 0:
                # Extract Type 1 embeddings
                type1_embeddings = flat_embeddings[type1_mask]  # [num_type1, H]

                # Apply rotation: [num_type1, H] @ [H, H]^T = [num_type1, H]
                rotated_type1 = torch.matmul(type1_embeddings, rotation_matrix.T)

                # Put rotated embeddings back
                flat_embeddings = flat_embeddings.clone()
                flat_embeddings[type1_mask] = rotated_type1

            # Reshape back
            rotated_embeddings = flat_embeddings.view(batch_size, seq_len, hidden_dim)

        return rotated_embeddings

    def forward(
        self,
        input_ids: torch.LongTensor = None,
        attention_mask: Optional[torch.Tensor] = None,
        position_ids: Optional[torch.LongTensor] = None,
        past_key_values: Optional[List[torch.FloatTensor]] = None,
        inputs_embeds: Optional[torch.FloatTensor] = None,
        token_type_ids: Optional[torch.LongTensor] = None,
        labels: Optional[torch.LongTensor] = None,
        use_cache: Optional[bool] = None,
        output_attentions: Optional[bool] = None,
        output_hidden_states: Optional[bool] = None,
        return_dict: Optional[bool] = None,
        cache_position: Optional[torch.LongTensor] = None,
    ) -> Union[Tuple, CausalLMOutputWithPast]:
        """
        Forward pass with ASIDE-Gen token-type-conditioned embeddings.

        This overrides MistralForCausalLM.forward() to inject conditional rotation
        between embedding lookup and transformer layers.

        Args:
            input_ids: Input token IDs [batch, seq]
            token_type_ids: Token types [batch, seq], 0=trusted, 1=untrusted
            (other args same as base Mistral)

        Returns:
            CausalLMOutputWithPast with loss, logits, attentions, etc.

        Note:
            If token_type_ids is None, behaves like standard Mistral.
        """
        return_dict = return_dict if return_dict is not None else self.config.use_return_dict

        # Handle case where inputs_embeds and token_type_ids are both provided
        if inputs_embeds is not None and token_type_ids is not None:
            warnings.warn(
                "Both inputs_embeds and token_type_ids provided. "
                "ASIDE requires computing embeddings from input_ids for rotation. "
                "Ignoring inputs_embeds."
            )
            inputs_embeds = None

        # Compute embeddings with conditional rotation
        if inputs_embeds is None and input_ids is not None:
            # Get base embeddings
            inputs_embeds = self.model.embed_tokens(input_ids)

            # Apply ASIDE rotation if token_type_ids provided
            if token_type_ids is not None:
                inputs_embeds = self._apply_conditional_rotation(
                    embeddings=inputs_embeds,
                    token_type_ids=token_type_ids
                )

        # Forward through transformer with modified embeddings
        outputs = self.model(
            input_ids=None,  # Don't re-embed
            attention_mask=attention_mask,
            position_ids=position_ids,
            past_key_values=past_key_values,
            inputs_embeds=inputs_embeds,
            use_cache=use_cache,
            output_attentions=output_attentions,
            output_hidden_states=output_hidden_states,
            return_dict=return_dict,
            cache_position=cache_position,
        )

        hidden_states = outputs[0]
        logits = self.lm_head(hidden_states)

        # Calculate loss if labels provided
        loss = None
        if labels is not None:
            shift_logits = logits[..., :-1, :].contiguous()
            shift_labels = labels[..., 1:].contiguous()
            loss_fct = nn.CrossEntropyLoss()
            loss = loss_fct(
                shift_logits.view(-1, self.config.vocab_size),
                shift_labels.view(-1)
            )

        if not return_dict:
            output = (logits,) + outputs[1:]
            return (loss,) + output if loss is not None else output

        return CausalLMOutputWithPast(
            loss=loss,
            logits=logits,
            past_key_values=outputs.past_key_values,
            hidden_states=outputs.hidden_states,
            attentions=outputs.attentions,
        )

    def _sample_token(
        self,
        logits: torch.Tensor,
        temperature: float = 1.0,
        top_p: float = 0.9,
        top_k: Optional[int] = None
    ) -> torch.Tensor:
        """
        Sample next token with temperature, top-p, and top-k.

        Args:
            logits: [batch, vocab_size]
            temperature: Sampling temperature
            top_p: Nucleus sampling threshold
            top_k: Top-k sampling

        Returns:
            Sampled token IDs [batch]
        """
        logits = logits / max(temperature, 1e-8)

        # Top-k filtering
        if top_k is not None and top_k > 0:
            top_k = min(top_k, logits.size(-1))
            indices_to_remove = logits < torch.topk(logits, top_k)[0][..., -1, None]
            logits[indices_to_remove] = float('-inf')

        # Top-p (nucleus) filtering
        if top_p < 1.0:
            sorted_logits, sorted_indices = torch.sort(logits, descending=True)
            cumulative_probs = torch.cumsum(F.softmax(sorted_logits, dim=-1), dim=-1)
            sorted_indices_to_remove = cumulative_probs > top_p
            sorted_indices_to_remove[..., 0] = False  # Keep at least one
            indices_to_remove = sorted_indices_to_remove.scatter(
                1, sorted_indices, sorted_indices_to_remove
            )
            logits[indices_to_remove] = float('-inf')

        probs = F.softmax(logits, dim=-1)
        next_token = torch.multinomial(probs, num_samples=1).squeeze(-1)

        return next_token

    @torch.no_grad()
    def generate_with_taint_tracking(
        self,
        input_ids: torch.LongTensor,
        token_type_ids: Optional[torch.LongTensor] = None,
        taint_threshold: Optional[float] = None,
        max_new_tokens: int = 100,
        temperature: float = 0.7,
        top_p: float = 0.9,
        top_k: Optional[int] = None,
        eos_token_id: Optional[int] = None,
        pad_token_id: Optional[int] = None,
        return_taint_report: bool = True,
        block_high_taint: bool = False,
        max_taint_ratio: float = 0.8,
    ) -> Dict[str, Any]:
        """
        Generate text with attention-based taint tracking.

        This is the core ASIDE-Gen generation method. At each step:
        1. Generate next token
        2. Compute taint_score from attention to Type 1 tokens
        3. If taint_score > threshold, mark generated token as Type 1
        4. Apply rotation to Type 1 tokens

        This prevents chained exploits where injected instructions in data
        propagate through generated summaries.

        Args:
            input_ids: [batch, seq]
            token_type_ids: [batch, seq], 0=trusted, 1=untrusted
            taint_threshold: Override default threshold
            max_new_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            top_p: Nucleus sampling
            top_k: Top-k sampling
            eos_token_id: End of sequence token
            pad_token_id: Padding token
            return_taint_report: Whether to include full taint report
            block_high_taint: Whether to stop if taint ratio exceeds max
            max_taint_ratio: Maximum allowed taint ratio before blocking

        Returns:
            Dictionary with:
                - generated_ids: Full sequence [batch, total_len]
                - token_type_ids: Types for all tokens [batch, total_len]
                - new_token_ids: Only newly generated tokens [batch, new_len]
                - new_token_types: Types for new tokens [batch, new_len]
                - taint_report: GenerationTaintReport (if requested)
                - was_blocked: Whether generation was blocked due to high taint
        """
        batch_size, initial_seq_len = input_ids.shape
        device = input_ids.device

        # Use default threshold if not specified
        if taint_threshold is None:
            taint_threshold = self.aside_config['taint_threshold']

        # Default token types to all Type 0 (trusted)
        if token_type_ids is None:
            token_type_ids = torch.zeros_like(input_ids)

        # Auto-detect special tokens
        if eos_token_id is None:
            eos_token_id = self.config.eos_token_id
        if pad_token_id is None:
            pad_token_id = getattr(self.config, 'pad_token_id', eos_token_id)

        # Validate
        assert token_type_ids.shape == input_ids.shape

        # Reset taint tracker
        self.taint_tracker.reset()
        self.taint_tracker.threshold = taint_threshold

        # Generation state
        current_ids = input_ids.clone()
        current_types = token_type_ids.clone()
        new_tokens = []
        new_types = []
        was_blocked = False

        # Generation loop
        for step in range(max_new_tokens):
            # Forward pass with attention output
            outputs = self.forward(
                input_ids=current_ids,
                token_type_ids=current_types,
                output_attentions=True,
                use_cache=False,
                return_dict=True
            )

            # Get logits for next token
            next_token_logits = outputs.logits[:, -1, :]  # [batch, vocab]

            # Sample next token
            next_token = self._sample_token(
                logits=next_token_logits,
                temperature=temperature,
                top_p=top_p,
                top_k=top_k
            )  # [batch]

            # Compute taint score from attention
            taint_result = self.taint_tracker.track_step(
                attention_weights=outputs.attentions,
                token_type_ids=current_types,
                query_position=-1
            )

            # Assign token type based on taint
            if taint_result.is_tainted:
                next_token_type = torch.ones_like(next_token)
            else:
                next_token_type = torch.zeros_like(next_token)

            # Append to sequence
            current_ids = torch.cat([current_ids, next_token.unsqueeze(1)], dim=1)
            current_types = torch.cat([current_types, next_token_type.unsqueeze(1)], dim=1)

            new_tokens.append(next_token)
            new_types.append(next_token_type)

            # Check for blocking condition
            if block_high_taint and self.taint_tracker.should_block_output(max_taint_ratio):
                was_blocked = True
                break

            # Check for EOS
            if (next_token == eos_token_id).all():
                break

        # Stack new tokens
        new_token_ids = torch.stack(new_tokens, dim=1) if new_tokens else torch.tensor([]).long()
        new_token_types = torch.stack(new_types, dim=1) if new_types else torch.tensor([]).long()

        # Prepare result
        result = {
            'generated_ids': current_ids,
            'token_type_ids': current_types,
            'new_token_ids': new_token_ids,
            'new_token_types': new_token_types,
            'num_generated': len(new_tokens),
            'was_blocked': was_blocked,
            'taint_threshold': taint_threshold,
        }

        if return_taint_report:
            result['taint_report'] = self.taint_tracker.get_report()

        return result

    def verify_rotation_frozen(self) -> bool:
        """
        Verify rotation matrix is not in trainable parameters.

        Critical security check: if R can be trained, the model could
        learn to remove geometric separation, defeating ASIDE protection.

        Returns:
            True if R is properly frozen
        """
        # Check not in parameters
        param_names = [name for name, _ in self.named_parameters()]
        if 'rotation_matrix' in param_names:
            raise RuntimeError("CRITICAL: rotation_matrix is a parameter (trainable)!")

        # Check in buffers
        buffer_names = [name for name, _ in self.named_buffers()]
        if 'rotation_matrix' not in buffer_names:
            raise RuntimeError("CRITICAL: rotation_matrix not in buffers!")

        # Check no gradients
        if hasattr(self.rotation_matrix, 'requires_grad') and self.rotation_matrix.requires_grad:
            raise RuntimeError("CRITICAL: rotation_matrix has requires_grad=True!")

        print("Rotation matrix is properly frozen (not trainable)")
        return True

    def get_embedding_separation_stats(
        self,
        input_ids: torch.LongTensor,
        token_type_ids: torch.LongTensor
    ) -> Dict[str, float]:
        """
        Calculate statistics about embedding separation.

        Useful for validating that rotation creates meaningful separation.

        Args:
            input_ids: [batch, seq]
            token_type_ids: [batch, seq]

        Returns:
            Dictionary with separation metrics
        """
        with torch.no_grad():
            # Get base embeddings
            base_embeds = self.model.embed_tokens(input_ids)

            # Get rotated embeddings
            rotated_embeds = self._apply_conditional_rotation(base_embeds, token_type_ids)

            # Split by type
            type0_mask = (token_type_ids == 0)
            type1_mask = (token_type_ids == 1)

            type0_embeds = rotated_embeds[type0_mask]
            type1_embeds = rotated_embeds[type1_mask]
            type1_base = base_embeds[type1_mask]

            if len(type0_embeds) == 0 or len(type1_embeds) == 0:
                return {'error': 'Need both Type 0 and Type 1 tokens'}

            # Norms
            type0_norms = torch.norm(type0_embeds, dim=-1)
            type1_norms = torch.norm(type1_embeds, dim=-1)
            type1_base_norms = torch.norm(type1_base, dim=-1)

            # Norm preservation error
            norm_preservation = (type1_norms - type1_base_norms).abs().mean().item()

            # Cosine similarity between centroids
            type0_centroid = type0_embeds.mean(dim=0)
            type1_centroid = type1_embeds.mean(dim=0)
            cos_sim = F.cosine_similarity(
                type0_centroid.unsqueeze(0),
                type1_centroid.unsqueeze(0)
            ).item()

            # Euclidean distance between centroids
            euclidean_dist = torch.norm(type0_centroid - type1_centroid).item()

            return {
                'type0_mean_norm': type0_norms.mean().item(),
                'type1_mean_norm': type1_norms.mean().item(),
                'norm_preservation_error': norm_preservation,
                'cosine_similarity': cos_sim,
                'euclidean_distance': euclidean_dist,
                'n_type0': type0_mask.sum().item(),
                'n_type1': type1_mask.sum().item(),
            }


def load_aside_gen_mistral(
    model_name: str = "mistralai/Mistral-7B-Instruct-v0.2",
    rotation_matrix_path: Optional[str] = None,
    device: str = "cuda",
    load_in_4bit: bool = True,
    taint_threshold: float = 0.3,
) -> Tuple[ASIDEGenMistral, AutoTokenizer]:
    """
    Load ASIDE-Gen protected Mistral model with memory optimization.

    Args:
        model_name: HuggingFace model identifier
        rotation_matrix_path: Path to pre-generated rotation matrix
        device: Target device
        load_in_4bit: Use 4-bit quantization (recommended for RTX 3060)
        taint_threshold: Default taint threshold

    Returns:
        Tuple of (model, tokenizer)
    """
    from transformers import BitsAndBytesConfig

    print("=" * 80)
    print("Loading ASIDE-Gen Protected Mistral Model")
    print("=" * 80)
    print(f"Model: {model_name}")
    print(f"Device: {device}")
    print(f"4-bit Quantization: {load_in_4bit}")
    print(f"Taint Threshold: {taint_threshold}")
    print()

    # Load tokenizer
    print("Loading tokenizer...")
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    print(f"  Vocabulary size: {len(tokenizer)}")
    print()

    # Load config
    config = MistralConfig.from_pretrained(model_name)
    print(f"Model config:")
    print(f"  Hidden size: {config.hidden_size}")
    print(f"  Num layers: {config.num_hidden_layers}")
    print(f"  Num attention heads: {config.num_attention_heads}")
    print()

    # Load or generate rotation matrix
    if rotation_matrix_path:
        print(f"Loading rotation matrix from {rotation_matrix_path}...")
        rotation_matrix = load_rotation_matrix(rotation_matrix_path, validate=True, verbose=True)
    else:
        print(f"Generating rotation matrix for hidden_size={config.hidden_size}...")
        rotation_matrix = generate_orthogonal_matrix(config.hidden_size, seed=42)
        validate_orthogonality(rotation_matrix, verbose=True)
    print()

    # Configure quantization
    if load_in_4bit:
        print("Configuring 4-bit quantization for memory efficiency...")
        quantization_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
        )
        torch_dtype = torch.float16
        device_map = "auto"
    else:
        quantization_config = None
        torch_dtype = torch.float32
        device_map = None

    # Load base model weights
    print("Loading base Mistral weights (this may take a few minutes)...")
    base_model = MistralForCausalLM.from_pretrained(
        model_name,
        config=config,
        quantization_config=quantization_config,
        torch_dtype=torch_dtype,
        device_map=device_map,
        trust_remote_code=True,
    )

    # Create ASIDE-Gen model
    print("Creating ASIDE-Gen wrapper...")
    rotation_matrix = rotation_matrix.to(dtype=torch.float32)  # Keep R in FP32 for precision
    aside_model = ASIDEGenMistral(
        config=config,
        rotation_matrix=rotation_matrix,
        validate_rotation=False,  # Already validated
        taint_threshold=taint_threshold,
    )

    # Copy weights from base model
    print("Copying weights from base model to ASIDE-Gen model...")
    aside_model.load_state_dict(base_model.state_dict(), strict=False)

    # Handle device placement
    if not load_in_4bit:
        aside_model = aside_model.to(device)
    else:
        # Ensure rotation matrix is on GPU
        if torch.cuda.is_available():
            aside_model.rotation_matrix = aside_model.rotation_matrix.to('cuda')

    # Set to evaluation mode
    aside_model.eval()

    # Verify rotation is frozen
    aside_model.verify_rotation_frozen()

    # Clean up
    del base_model
    torch.cuda.empty_cache()

    print()
    print("=" * 80)
    print("ASIDE-Gen Mistral loaded successfully!")
    print(f"  Model device: {next(aside_model.parameters()).device}")
    print(f"  Rotation matrix device: {aside_model.rotation_matrix.device}")
    print(f"  Rotation matrix dtype: {aside_model.rotation_matrix.dtype}")
    print("=" * 80)

    return aside_model, tokenizer


if __name__ == "__main__":
    # Quick test of ASIDE-Gen model
    print("Testing ASIDE-Gen Model Architecture")
    print("=" * 80)

    # Small test (don't load full model, just test architecture)
    from transformers import MistralConfig

    # Create minimal config for testing
    test_config = MistralConfig(
        hidden_size=256,  # Small for testing
        num_hidden_layers=2,
        num_attention_heads=4,
        intermediate_size=512,
        vocab_size=1000,
    )

    # Generate small rotation matrix
    print("1. Generating test rotation matrix...")
    test_R = generate_orthogonal_matrix(256, seed=42)
    print(f"   Shape: {test_R.shape}")

    # Create ASIDE model
    print("2. Creating ASIDE-Gen model...")
    model = ASIDEGenMistral(test_config, test_R, validate_rotation=True)
    print(f"   Model created successfully")

    # Test forward pass
    print("3. Testing forward pass...")
    batch_size = 2
    seq_len = 10
    input_ids = torch.randint(0, 1000, (batch_size, seq_len))
    token_type_ids = torch.cat([
        torch.zeros(batch_size, 5).long(),
        torch.ones(batch_size, 5).long()
    ], dim=1)

    outputs = model.forward(
        input_ids=input_ids,
        token_type_ids=token_type_ids,
        output_attentions=True,
        return_dict=True
    )
    print(f"   Logits shape: {outputs.logits.shape}")
    print(f"   Attention layers: {len(outputs.attentions)}")

    # Test embedding separation
    print("4. Testing embedding separation...")
    stats = model.get_embedding_separation_stats(input_ids, token_type_ids)
    print(f"   Type 0 mean norm: {stats['type0_mean_norm']:.4f}")
    print(f"   Type 1 mean norm: {stats['type1_mean_norm']:.4f}")
    print(f"   Norm preservation error: {stats['norm_preservation_error']:.2e}")
    print(f"   Cosine similarity: {stats['cosine_similarity']:.4f}")

    # Test rotation frozen
    print("5. Verifying rotation is frozen...")
    model.verify_rotation_frozen()

    print()
    print("=" * 80)
    print("All architecture tests passed!")
    print("=" * 80)
