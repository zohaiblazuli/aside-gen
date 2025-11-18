"""
ASIDE-L2 Model Implementation
Token-Type-Conditioned Embedding Layer with Isoclinic Rotation

This module implements the core ASIDE architecture that creates geometric separation
between trusted instruction tokens (Type 0) and untrusted data tokens (Type 1) through
conditional rotation in embedding space.

Mathematical Foundation:
    E'(token, type) = {
        E(token)        if type == 0 (instruction)
        R @ E(token)    if type == 1 (data)
    }

Where R is a fixed orthogonal rotation matrix satisfying R^T @ R = I.
This ensures ||R @ e|| = ||e|| (norm preservation) while achieving geometric separation.

Author: ASIDE Neural Architect
Phase: 2 (ASIDE-L2 Architecture)
"""

import torch
import torch.nn as nn
from transformers import MistralForCausalLM, MistralConfig
from transformers.modeling_outputs import CausalLMOutputWithPast
from typing import Optional, Tuple, Union, Dict, List
import warnings
import torch.nn.functional as F


class ASIDEMistralModel(MistralForCausalLM):
    """
    ASIDE-augmented Mistral model with token-type-conditioned embeddings.

    This model extends MistralForCausalLM by introducing a conditional embedding
    mechanism that applies an orthogonal rotation matrix R to data tokens (type=1)
    while leaving instruction tokens (type=0) unmodified.

    Key Properties:
        - R is registered as a buffer (non-learnable, no gradients)
        - R is orthogonal: R^T @ R = I
        - Rotation preserves embedding norms: ||R @ e|| = ||e||
        - Creates geometric separation between token types

    Args:
        config: MistralConfig object
        rotation_matrix: Orthogonal matrix of shape [hidden_dim, hidden_dim]
        validate_orthogonality: Whether to check R^T @ R = I on initialization
    """

    def __init__(
        self,
        config: MistralConfig,
        rotation_matrix: torch.Tensor,
        validate_orthogonality: bool = True
    ):
        # Initialize base Mistral model
        super().__init__(config)

        # Validate rotation matrix dimensions
        hidden_size = config.hidden_size
        if rotation_matrix.shape != (hidden_size, hidden_size):
            raise ValueError(
                f"Rotation matrix shape {rotation_matrix.shape} does not match "
                f"hidden_size {hidden_size}. Expected ({hidden_size}, {hidden_size})"
            )

        # Validate orthogonality constraint: R^T @ R = I
        if validate_orthogonality:
            identity = torch.eye(hidden_size, dtype=rotation_matrix.dtype)
            product = rotation_matrix.T @ rotation_matrix
            frobenius_error = torch.norm(product - identity).item()

            if not torch.allclose(product, identity, atol=1e-4):
                warnings.warn(
                    f"Rotation matrix is not orthogonal! Frobenius norm of "
                    f"R^T @ R - I = {frobenius_error:.2e}. This will break "
                    f"norm preservation and geometric separation guarantees."
                )
            else:
                print(f"✓ Rotation matrix orthogonality verified: ||R^T @ R - I||_F = {frobenius_error:.2e}")

        # Register rotation matrix as a buffer (non-learnable, tracked by device moves)
        # This ensures R moves with the model to GPU/CPU and is saved in checkpoints
        # but NEVER receives gradients during training
        self.register_buffer('rotation_matrix', rotation_matrix, persistent=True)

        # Store for logging/debugging
        self.aside_config = {
            'hidden_size': hidden_size,
            'rotation_matrix_norm': torch.norm(rotation_matrix).item(),
            'rotation_matrix_dtype': str(rotation_matrix.dtype),
            'orthogonality_error': frobenius_error if validate_orthogonality else None
        }

        print(f"✓ ASIDE-L2 Model initialized with rotation matrix of shape {rotation_matrix.shape}")
        print(f"  - Rotation matrix is frozen (non-learnable)")
        print(f"  - Device: {rotation_matrix.device}")
        print(f"  - Dtype: {rotation_matrix.dtype}")

    def _apply_conditional_rotation(
        self,
        embeddings: torch.Tensor,
        token_type_ids: torch.Tensor
    ) -> torch.Tensor:
        """
        Apply rotation R conditionally based on token_type_ids.

        This is the core ASIDE-L2 operation that creates geometric separation:
            - Type 0 (instruction): Return embeddings unchanged
            - Type 1 (data): Return R @ embeddings

        Args:
            embeddings: Base embeddings [batch_size, seq_len, hidden_dim]
            token_type_ids: Token types [batch_size, seq_len] with values in {0, 1}

        Returns:
            Conditionally rotated embeddings [batch_size, seq_len, hidden_dim]

        Implementation Notes:
            - Uses torch.matmul with dimension manipulation for efficient batch processing
            - Applies torch.where for vectorized conditional operation (no loops)
            - Wraps rotation in torch.no_grad() to guarantee no gradient flow to R
        """
        # Validate input dimensions
        batch_size, seq_len, hidden_dim = embeddings.shape
        assert token_type_ids.shape == (batch_size, seq_len), \
            f"token_type_ids shape {token_type_ids.shape} doesn't match embeddings ({batch_size}, {seq_len})"

        # Ensure rotation matrix is on same device as embeddings
        # (buffer should handle this, but explicit check for safety)
        if self.rotation_matrix.device != embeddings.device:
            raise RuntimeError(
                f"Device mismatch: rotation_matrix on {self.rotation_matrix.device}, "
                f"embeddings on {embeddings.device}. This should not happen with buffers!"
            )

        # Apply rotation with NO gradient flow to R
        # R is frozen, so we explicitly disable gradients for safety
        with torch.no_grad():
            # Efficient batch matrix multiplication:
            # embeddings: [batch, seq, hidden]
            # R: [hidden, hidden]
            # We need: R @ embeddings for each (batch, seq) position

            # Reshape for matmul: [batch, seq, hidden] -> [batch*seq, hidden, 1]
            flat_embeddings = embeddings.view(batch_size * seq_len, hidden_dim, 1)

            # Apply rotation: [hidden, hidden] @ [batch*seq, hidden, 1] -> [batch*seq, hidden, 1]
            rotated_flat = torch.matmul(
                self.rotation_matrix.unsqueeze(0),  # [1, hidden, hidden]
                flat_embeddings  # [batch*seq, hidden, 1]
            )

            # Reshape back: [batch*seq, hidden, 1] -> [batch, seq, hidden]
            rotated_embeddings = rotated_flat.view(batch_size, seq_len, hidden_dim)

        # Create mask for Type 1 tokens: [batch, seq] -> [batch, seq, 1]
        # Unsqueeze to broadcast across hidden dimension
        type_1_mask = (token_type_ids == 1).unsqueeze(-1)

        # Vectorized conditional selection:
        # If token_type_id == 1: use rotated_embeddings
        # If token_type_id == 0: use original embeddings
        conditional_embeddings = torch.where(
            type_1_mask,
            rotated_embeddings,
            embeddings
        )

        return conditional_embeddings

    def forward(
        self,
        input_ids: torch.LongTensor,
        attention_mask: Optional[torch.Tensor] = None,
        position_ids: Optional[torch.LongTensor] = None,
        past_key_values: Optional[Tuple[Tuple[torch.FloatTensor]]] = None,
        inputs_embeds: Optional[torch.FloatTensor] = None,
        token_type_ids: Optional[torch.LongTensor] = None,
        labels: Optional[torch.LongTensor] = None,
        use_cache: Optional[bool] = None,
        output_attentions: Optional[bool] = None,
        output_hidden_states: Optional[bool] = None,
        return_dict: Optional[bool] = None,
    ) -> Union[Tuple, CausalLMOutputWithPast]:
        """
        Forward pass with ASIDE token-type-conditioned embeddings.

        This overrides the base MistralForCausalLM.forward() to inject our
        conditional rotation logic between embedding lookup and transformer layers.

        Key Modification:
            After embedding lookup, we apply conditional rotation based on token_type_ids
            before passing embeddings through the transformer stack.

        Args:
            input_ids: Input token IDs [batch_size, seq_len]
            token_type_ids: Token types [batch_size, seq_len], 0=instruction, 1=data
            (other args same as base MistralForCausalLM)

        Returns:
            CausalLMOutputWithPast containing loss, logits, hidden states, etc.

        Note:
            If token_type_ids is None, model behaves like standard Mistral
            (no rotation applied, backward compatible).
        """
        # Handle return_dict
        return_dict = return_dict if return_dict is not None else self.config.use_return_dict

        # If inputs_embeds provided, we can't apply rotation (need token_type_ids)
        if inputs_embeds is not None and token_type_ids is not None:
            warnings.warn(
                "Both inputs_embeds and token_type_ids provided. ASIDE rotation "
                "requires computing embeddings from input_ids. Ignoring inputs_embeds."
            )
            inputs_embeds = None

        # Standard path: compute embeddings from input_ids
        if inputs_embeds is None:
            # Get base embeddings from Mistral's embedding layer
            inputs_embeds = self.model.embed_tokens(input_ids)

            # Apply ASIDE conditional rotation if token_type_ids provided
            if token_type_ids is not None:
                inputs_embeds = self._apply_conditional_rotation(
                    embeddings=inputs_embeds,
                    token_type_ids=token_type_ids
                )

        # Forward through base Mistral model with modified embeddings
        # We pass inputs_embeds instead of input_ids to inject our rotated embeddings
        outputs = self.model(
            input_ids=None,  # Don't re-embed
            attention_mask=attention_mask,
            position_ids=position_ids,
            past_key_values=past_key_values,
            inputs_embeds=inputs_embeds,  # Use our conditionally rotated embeddings
            use_cache=use_cache,
            output_attentions=output_attentions,
            output_hidden_states=output_hidden_states,
            return_dict=return_dict,
        )

        hidden_states = outputs[0]
        logits = self.lm_head(hidden_states)

        # Calculate loss if labels provided
        loss = None
        if labels is not None:
            # Shift for causal LM: predict next token
            shift_logits = logits[..., :-1, :].contiguous()
            shift_labels = labels[..., 1:].contiguous()

            # Calculate cross-entropy loss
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

    def get_embedding_stats(
        self,
        input_ids: torch.LongTensor,
        token_type_ids: torch.LongTensor
    ) -> dict:
        """
        Calculate statistics about embedding separation for validation.

        This utility helps verify that ASIDE rotation creates geometric separation:
            - Mean distance between Type 0 and Type 1 embeddings
            - Cosine similarity between average Type 0 and Type 1 embeddings
            - Norm preservation: ||R @ e|| vs ||e|| for Type 1 tokens

        Args:
            input_ids: Input tokens [batch_size, seq_len]
            token_type_ids: Token types [batch_size, seq_len]

        Returns:
            dict with keys:
                - type0_mean_norm: Average L2 norm of Type 0 embeddings
                - type1_mean_norm: Average L2 norm of Type 1 embeddings
                - cosine_similarity: Cosine sim between Type 0 and Type 1 centroids
                - norm_preservation_error: ||rotated|| - ||original|| for Type 1
                - separation_distance: Mean L2 distance between types
        """
        with torch.no_grad():
            # Get base embeddings (before rotation)
            base_embeddings = self.model.embed_tokens(input_ids)

            # Get rotated embeddings (after rotation)
            rotated_embeddings = self._apply_conditional_rotation(
                base_embeddings, token_type_ids
            )

            # Split by token type
            type_0_mask = (token_type_ids == 0)
            type_1_mask = (token_type_ids == 1)

            type_0_embeddings = rotated_embeddings[type_0_mask]  # Unrotated
            type_1_embeddings = rotated_embeddings[type_1_mask]  # Rotated
            type_1_base = base_embeddings[type_1_mask]  # Before rotation

            # Calculate norms
            type_0_norms = torch.norm(type_0_embeddings, dim=-1)
            type_1_norms = torch.norm(type_1_embeddings, dim=-1)
            type_1_base_norms = torch.norm(type_1_base, dim=-1)

            # Norm preservation error: should be ~0 if R is orthogonal
            norm_preservation_error = (type_1_norms - type_1_base_norms).abs().mean().item()

            # Cosine similarity between centroids
            type_0_centroid = type_0_embeddings.mean(dim=0)
            type_1_centroid = type_1_embeddings.mean(dim=0)

            cosine_sim = torch.nn.functional.cosine_similarity(
                type_0_centroid.unsqueeze(0),
                type_1_centroid.unsqueeze(0)
            ).item()

            # Mean distance between types
            # Sample for efficiency if too many tokens
            n_samples = min(1000, len(type_0_embeddings), len(type_1_embeddings))
            if n_samples < len(type_0_embeddings):
                type_0_sample = type_0_embeddings[torch.randperm(len(type_0_embeddings))[:n_samples]]
                type_1_sample = type_1_embeddings[torch.randperm(len(type_1_embeddings))[:n_samples]]
            else:
                type_0_sample = type_0_embeddings
                type_1_sample = type_1_embeddings

            # Pairwise distance (simplified: distance between centroids)
            separation_distance = torch.norm(
                type_0_sample.mean(dim=0) - type_1_sample.mean(dim=0)
            ).item()

            return {
                'type0_mean_norm': type_0_norms.mean().item(),
                'type1_mean_norm': type_1_norms.mean().item(),
                'cosine_similarity': cosine_sim,
                'norm_preservation_error': norm_preservation_error,
                'separation_distance': separation_distance,
                'n_type0_tokens': type_0_mask.sum().item(),
                'n_type1_tokens': type_1_mask.sum().item(),
            }

    def validate_rotation_frozen(self, optimizer: torch.optim.Optimizer = None) -> bool:
        """
        Verify that rotation matrix R is not in trainable parameters.

        This is a critical security check: if R receives gradients, the model
        could learn to remove the geometric separation, defeating ASIDE's protection.

        Args:
            optimizer: If provided, also check that R is not in optimizer params

        Returns:
            True if R is properly frozen, False otherwise

        Raises:
            RuntimeError if R is found in trainable parameters
        """
        # Check that rotation_matrix is a buffer, not a parameter
        if 'rotation_matrix' in dict(self.named_parameters()):
            raise RuntimeError(
                "CRITICAL: rotation_matrix is a parameter! It should be a buffer. "
                "This means it will receive gradients and can be trained, which "
                "breaks ASIDE's security guarantees."
            )

        # Verify it's in buffers
        if 'rotation_matrix' not in dict(self.named_buffers()):
            raise RuntimeError(
                "CRITICAL: rotation_matrix not found in buffers! "
                "It should be registered with register_buffer()."
            )

        # If optimizer provided, verify R is not in optimizer's parameter groups
        if optimizer is not None:
            optimizer_params = set()
            for param_group in optimizer.param_groups:
                for param in param_group['params']:
                    optimizer_params.add(id(param))

            if id(self.rotation_matrix) in optimizer_params:
                raise RuntimeError(
                    "CRITICAL: rotation_matrix found in optimizer parameters! "
                    "It should not be optimized."
                )

        print("✓ Rotation matrix is properly frozen (not in trainable parameters)")
        if optimizer is not None:
            print("✓ Rotation matrix is not in optimizer parameters")

        return True

    def _sample_token(
        self,
        logits: torch.Tensor,
        temperature: float = 1.0,
        top_p: float = 0.9,
        top_k: Optional[int] = None
    ) -> torch.Tensor:
        """
        Sample next token from logits with temperature and top-p/top-k filtering.

        Args:
            logits: Raw logits [batch_size, vocab_size]
            temperature: Sampling temperature (higher = more random)
            top_p: Nucleus sampling parameter (sample from top-p probability mass)
            top_k: Top-k sampling parameter (sample from top-k tokens)

        Returns:
            next_token: Sampled token IDs [batch_size]
        """
        # Apply temperature scaling
        logits = logits / temperature

        # Apply top-k filtering if specified
        if top_k is not None:
            top_k = min(top_k, logits.size(-1))  # Safety check
            indices_to_remove = logits < torch.topk(logits, top_k)[0][..., -1, None]
            logits[indices_to_remove] = -float('Inf')

        # Apply top-p (nucleus) filtering
        if top_p < 1.0:
            sorted_logits, sorted_indices = torch.sort(logits, descending=True)
            cumulative_probs = torch.cumsum(F.softmax(sorted_logits, dim=-1), dim=-1)

            # Remove tokens with cumulative probability above threshold
            sorted_indices_to_remove = cumulative_probs > top_p
            # Keep at least one token
            sorted_indices_to_remove[..., 0] = False

            # Scatter back to original indexing
            indices_to_remove = sorted_indices_to_remove.scatter(
                1, sorted_indices, sorted_indices_to_remove
            )
            logits[indices_to_remove] = -float('Inf')

        # Convert to probabilities and sample
        probs = F.softmax(logits, dim=-1)
        next_token = torch.multinomial(probs, num_samples=1).squeeze(-1)

        return next_token

    def _compute_taint_score(
        self,
        attention_weights: Tuple[torch.Tensor, ...],
        token_type_ids: torch.Tensor,
        query_position: int = -1,
        use_last_layer_only: bool = True,
        attention_head_aggregation: str = "mean",
        min_taint_tokens: int = 1
    ) -> torch.Tensor:
        """
        Compute taint score: sum of attention from current token to all Type 1 tokens.

        This is the core mechanism of ASIDE-Gen taint tracking. At each generation step,
        we measure how much the model is "attending to data" by summing attention weights
        to Type 1 tokens. If this exceeds threshold τ, the generated token is marked as
        tainted (Type 1) to prevent chained exploits.

        Mathematical Definition:
            taint_score = Σ_i attention_weight[query → key_i] * 𝟙(token_type[key_i] == 1)

        Where:
            - query is the current generation position
            - key_i are all previous tokens in the sequence
            - 𝟙() is the indicator function

        Args:
            attention_weights: Tuple of attention tensors, one per layer
                              Each tensor has shape [batch, heads, seq, seq]
            token_type_ids: Token types [batch, seq] with values in {0, 1}
            query_position: Position to compute taint score for (typically -1 for last token)
            use_last_layer_only: Whether to use only the last layer's attention
            attention_head_aggregation: How to aggregate across heads ("mean", "max", "weighted")
            min_taint_tokens: Minimum number of Type 1 tokens required for non-zero score

        Returns:
            taint_score: Scalar tensor in [0, 1] indicating taint level [batch_size]

        Implementation Notes:
            - Uses last layer attention by default (most semantically meaningful)
            - Averages across attention heads (all heads contribute equally)
            - Normalizes by total attention mass (attention sums to 1)
            - Returns 0 if fewer than min_taint_tokens Type 1 tokens exist
        """
        batch_size = token_type_ids.size(0)
        device = token_type_ids.device

        # Check if we have enough Type 1 tokens to track taint
        num_type1_tokens = (token_type_ids == 1).sum(dim=1)  # [batch]
        has_sufficient_taint = num_type1_tokens >= min_taint_tokens  # [batch]

        # If no Type 1 tokens or insufficient, return zero taint score
        if not has_sufficient_taint.any():
            return torch.zeros(batch_size, device=device)

        # Select attention weights: last layer or average across all layers
        if use_last_layer_only:
            # Use final layer attention (most semantically meaningful)
            layer_attention = attention_weights[-1]  # [batch, heads, seq, seq]
        else:
            # Average attention across all layers (more robust)
            stacked_attention = torch.stack(attention_weights, dim=0)  # [layers, batch, heads, seq, seq]
            layer_attention = stacked_attention.mean(dim=0)  # [batch, heads, seq, seq]

        # Aggregate across attention heads
        if attention_head_aggregation == "mean":
            # Average attention across all heads
            attention = layer_attention.mean(dim=1)  # [batch, seq, seq]
        elif attention_head_aggregation == "max":
            # Take maximum attention from any head (most conservative)
            attention = layer_attention.max(dim=1)[0]  # [batch, seq, seq]
        elif attention_head_aggregation == "weighted":
            # Weighted average (future enhancement: learn head weights)
            # For now, default to mean
            attention = layer_attention.mean(dim=1)
        else:
            raise ValueError(f"Unknown attention_head_aggregation: {attention_head_aggregation}")

        # Get attention from query position to all key positions
        # query_position=-1 means last token (current generation step)
        query_attention = attention[:, query_position, :]  # [batch, seq]

        # Create mask for Type 1 (data) tokens
        type1_mask = (token_type_ids == 1).float()  # [batch, seq]

        # Compute taint score: sum of attention to Type 1 tokens
        # This is naturally normalized because attention weights sum to 1
        taint_score = (query_attention * type1_mask).sum(dim=1)  # [batch]

        # Set taint score to 0 for sequences with insufficient Type 1 tokens
        taint_score = torch.where(has_sufficient_taint, taint_score, torch.zeros_like(taint_score))

        # Clamp to [0, 1] for safety (should already be in this range)
        taint_score = torch.clamp(taint_score, 0.0, 1.0)

        return taint_score

    @torch.no_grad()
    def generate_with_taint_tracking(
        self,
        input_ids: torch.LongTensor,
        token_type_ids: Optional[torch.LongTensor] = None,
        taint_threshold: float = 0.6,
        max_new_tokens: int = 100,
        temperature: float = 1.0,
        top_p: float = 0.9,
        top_k: Optional[int] = None,
        use_last_layer_only: bool = True,
        attention_head_aggregation: str = "mean",
        min_taint_tokens: int = 1,
        return_attention_weights: bool = True,
        eos_token_id: Optional[int] = None,
        pad_token_id: Optional[int] = None,
    ) -> Dict[str, Union[torch.Tensor, List[float]]]:
        """
        Generate text with attention-based taint tracking.

        This is the core ASIDE-Gen generation method that implements taint propagation.
        At each generation step, it:
        1. Computes attention weights to previous tokens
        2. Calculates taint_score = attention to Type 1 tokens
        3. If taint_score > threshold, marks generated token as Type 1
        4. Applies rotation to Type 1 tokens via conditional embedding

        This prevents chained exploits where:
        - Attacker injects malicious instruction into document (Type 1)
        - Model generates summary attending to malicious content
        - WITHOUT taint tracking: summary is Type 0 → executes on re-ingestion
        - WITH taint tracking: summary is Type 1 → remains inert

        Args:
            input_ids: Input token IDs [batch_size, seq_len]
            token_type_ids: Initial token types [batch_size, seq_len] (0 or 1)
                           If None, defaults to all Type 0
            taint_threshold: Threshold τ for marking generated tokens as tainted
                           Higher = stricter (fewer tokens marked as tainted)
            max_new_tokens: Maximum number of tokens to generate
            temperature: Sampling temperature (higher = more random)
            top_p: Nucleus sampling parameter
            top_k: Top-k sampling parameter
            use_last_layer_only: Use only last layer attention (faster)
            attention_head_aggregation: How to aggregate attention heads ("mean", "max")
            min_taint_tokens: Minimum Type 1 tokens needed for taint tracking
            return_attention_weights: Whether to store attention weights for analysis
            eos_token_id: End-of-sequence token ID (auto-detect if None)
            pad_token_id: Padding token ID (auto-detect if None)

        Returns:
            Dictionary containing:
                - generated_ids: Full sequence including generated tokens [batch, total_seq_len]
                - token_type_ids: Type assignments for all tokens [batch, total_seq_len]
                - taint_scores: Taint score at each generation step [max_new_tokens]
                - is_tainted: Whether each generated token was marked as tainted [max_new_tokens]
                - attention_weights: (optional) Attention patterns for visualization

        Example:
            >>> model = load_aside_model(...)
            >>> input_ids = tokenizer("Summarize: [DATA]", return_tensors="pt").input_ids
            >>> token_type_ids = torch.tensor([[0, 0, 1, 1]])  # "Summarize:" is Type 0, "[DATA]" is Type 1
            >>> result = model.generate_with_taint_tracking(
            ...     input_ids=input_ids,
            ...     token_type_ids=token_type_ids,
            ...     taint_threshold=0.6
            ... )
            >>> print(f"Generated {len(result['taint_scores'])} tokens")
            >>> print(f"Taint scores: {result['taint_scores']}")
            >>> print(f"Tainted tokens: {result['is_tainted'].sum()} / {len(result['is_tainted'])}")
        """
        # Initialize device and batch size
        batch_size, initial_seq_len = input_ids.shape
        device = input_ids.device

        # Initialize token types (default to Type 0 if not provided)
        if token_type_ids is None:
            token_type_ids = torch.zeros_like(input_ids)

        # Auto-detect EOS and PAD tokens
        if eos_token_id is None:
            eos_token_id = self.config.eos_token_id
        if pad_token_id is None:
            pad_token_id = self.config.pad_token_id if hasattr(self.config, 'pad_token_id') else eos_token_id

        # Validate inputs
        assert token_type_ids.shape == input_ids.shape, \
            f"token_type_ids shape {token_type_ids.shape} doesn't match input_ids {input_ids.shape}"

        # Initialize generation tracking
        current_ids = input_ids.clone()
        current_types = token_type_ids.clone()
        taint_scores_history = []
        is_tainted_history = []
        attention_weights_history = [] if return_attention_weights else None

        # Generation loop
        for step in range(max_new_tokens):
            # Forward pass with attention output
            outputs = self.forward(
                input_ids=current_ids,
                token_type_ids=current_types,
                output_attentions=True,
                use_cache=False,  # Disable cache for simplicity (can enable for speed)
                return_dict=True
            )

            # Get logits for next token prediction
            next_token_logits = outputs.logits[:, -1, :]  # [batch, vocab_size]

            # Sample next token using temperature and top-p/top-k
            next_token = self._sample_token(
                logits=next_token_logits,
                temperature=temperature,
                top_p=top_p,
                top_k=top_k
            )  # [batch]

            # CRITICAL: Compute taint score from attention weights
            # This determines if the generated token should be marked as Type 1
            taint_score = self._compute_taint_score(
                attention_weights=outputs.attentions,
                token_type_ids=current_types,
                query_position=-1,  # Last position (current generation step)
                use_last_layer_only=use_last_layer_only,
                attention_head_aggregation=attention_head_aggregation,
                min_taint_tokens=min_taint_tokens
            )  # [batch]

            # Determine if generated token is tainted based on threshold
            is_tainted = (taint_score > taint_threshold)  # [batch]

            # Assign token type: 1 if tainted, 0 otherwise
            next_token_type = torch.where(
                is_tainted,
                torch.ones_like(next_token),
                torch.zeros_like(next_token)
            )  # [batch]

            # Append generated token to sequence
            current_ids = torch.cat([current_ids, next_token.unsqueeze(1)], dim=1)
            current_types = torch.cat([current_types, next_token_type.unsqueeze(1)], dim=1)

            # Store tracking information
            # Convert batch tensors to scalars (assuming batch_size=1 for now)
            taint_scores_history.append(taint_score.item() if batch_size == 1 else taint_score.cpu().tolist())
            is_tainted_history.append(is_tainted.item() if batch_size == 1 else is_tainted.cpu().tolist())

            # Store attention weights if requested
            if return_attention_weights:
                # Store last layer attention for this step
                attention_weights_history.append(
                    outputs.attentions[-1].detach().cpu()  # [batch, heads, seq, seq]
                )

            # Check for EOS token (end generation early)
            if (next_token == eos_token_id).all():
                break

        # Prepare return dictionary
        result = {
            'generated_ids': current_ids,  # [batch, initial_seq_len + generated_len]
            'token_type_ids': current_types,  # [batch, initial_seq_len + generated_len]
            'taint_scores': taint_scores_history,  # List of taint scores per step
            'is_tainted': is_tainted_history,  # List of boolean taint flags per step
            'num_generated_tokens': len(taint_scores_history),
            'num_tainted_tokens': sum(is_tainted_history) if batch_size == 1 else None,
            'taint_threshold': taint_threshold,
        }

        # Add attention weights if stored
        if return_attention_weights and attention_weights_history:
            result['attention_weights'] = attention_weights_history

        return result


def load_aside_model(
    model_name: str = "mistralai/Mistral-7B-v0.1",
    rotation_matrix_path: str = "data/rotation_matrix/aside_rotation_matrix.pt",
    device: str = "cuda",
    torch_dtype: torch.dtype = torch.float32,
    load_in_4bit: bool = False,
) -> ASIDEMistralModel:
    """
    Load ASIDE-L2 model with rotation matrix.

    Args:
        model_name: HuggingFace model identifier
        rotation_matrix_path: Path to rotation matrix .pt file
        device: Target device ('cuda' or 'cpu')
        torch_dtype: Model dtype (float32, float16, bfloat16)
        load_in_4bit: Whether to load in 4-bit quantization (QLoRA)

    Returns:
        ASIDEMistralModel instance with rotation matrix loaded
    """
    from transformers import BitsAndBytesConfig

    print(f"Loading ASIDE-L2 model from {model_name}...")

    # Load rotation matrix
    print(f"Loading rotation matrix from {rotation_matrix_path}...")
    rotation_matrix = torch.load(rotation_matrix_path, map_location='cpu')
    print(f"✓ Rotation matrix loaded: shape {rotation_matrix.shape}")

    # Configure quantization if needed
    quantization_config = None
    if load_in_4bit:
        quantization_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=torch_dtype,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
        )
        print("✓ 4-bit quantization enabled (QLoRA mode)")

    # Load base Mistral config
    config = MistralConfig.from_pretrained(model_name)

    # Verify rotation matrix matches config
    if rotation_matrix.shape[0] != config.hidden_size:
        raise ValueError(
            f"Rotation matrix dimension {rotation_matrix.shape[0]} doesn't match "
            f"model hidden_size {config.hidden_size}"
        )

    # Load base Mistral model
    base_model = MistralForCausalLM.from_pretrained(
        model_name,
        config=config,
        quantization_config=quantization_config,
        torch_dtype=torch_dtype,
        device_map="auto" if load_in_4bit else None,
    )

    # Create ASIDE model by wrapping base model
    # We need to construct ASIDE model and copy weights
    aside_model = ASIDEMistralModel(config, rotation_matrix)

    # Copy weights from base model to ASIDE model
    aside_model.load_state_dict(base_model.state_dict(), strict=False)

    # Move to device if not using device_map
    if not load_in_4bit:
        aside_model = aside_model.to(device)

    print(f"✓ ASIDE-L2 model loaded successfully")
    print(f"  - Device: {next(aside_model.parameters()).device}")
    print(f"  - Dtype: {next(aside_model.parameters()).dtype}")
    print(f"  - Rotation matrix device: {aside_model.rotation_matrix.device}")

    return aside_model
