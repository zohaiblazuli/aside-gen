Phase 2: Architectural Modification (The "ASIDE" Layer)This phase implements the input-side defense8.1. Input Layer OverhaulModify the model's forward() method to accept a secondary input tensor: token_type_ids (matching the shape of input_ids).Logic:Pythondef forward(input_ids, token_type_ids, ...):
    # 1. Get standard embeddings
    embeddings = self.embed_tokens(input_ids)

    # 2. Create rotation mask (1 for data, 0 for instruction)
    mask = token_type_ids.unsqueeze(-1).expand_as(embeddings)

    # 3. Apply Rotation R (pre-computed and frozen)
    # rotated_embeddings = embeddings @ R
    # final_embeddings = where(mask==1, rotated_embeddings, embeddings)

    return self.layers(final_embeddings, ...)
2. Fine-Tuning (ASIDE-L2)Train the model on dataset $D$.Goal: The Attention Heads must learn that vectors in $S_{data}$ (rotated) are "passive" and should not drive executable logic.Result: At the end of this phase, the model implements ASIDE-L2 (Hybrid Concept 1)9. It is secure against ingestion attacks but vulnerable to generation exploits.