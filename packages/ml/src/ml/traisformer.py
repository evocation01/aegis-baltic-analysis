"""4-layer causal Transformer with four discrete output heads.

Implements TrAISformer: embeds four-hot discrete kinematic tokens,
concatenates positional encodings, and uses a causal Transformer
encoder with four independent linear prediction heads trained via
summed cross-entropy loss.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import torch
from torch import nn

# MPS SDPA does not support dropout; disable to use legacy attention path
torch.backends.mps.sdp_enabled = False

__all__ = [
    "ModelCheckpoint",
    "PredictionHeads",
    "TrainingConfig",
    "TrainsTransformer",
    "device_for_training",
]


@dataclass(frozen=True, slots=True)
class TrainingConfig:
    """Configuration for the TrAISformer training loop."""

    epochs: int = 10
    batch_size: int = 64
    lr: float = 1e-3
    max_grad_norm: float = 1.0
    checkpoint_dir: Path | str | None = None


@dataclass(frozen=True, slots=True)
class ModelCheckpoint:
    """Serialized checkpoint data."""

    epoch: int
    model_state: dict[str, torch.Tensor]
    optimizer_state: dict[str, torch.Tensor]
    config: TrainingConfig


def device_for_training() -> torch.device:
    """Return the best available device: CUDA > MPS > CPU.

    MPS is avoided when SDPA-with-dropout is not supported (a known
    PyTorch limitation on Apple Silicon), so tests and training fall
    back to CPU on those systems.
    """
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        try:
            test_layer = nn.TransformerEncoderLayer(
                d_model=8,
                nhead=2,
                dropout=0.1,
                batch_first=True,
            ).to("mps")
            test_input = torch.randn(1, 4, 8, device="mps")
            with torch.no_grad():
                test_layer(test_input)
            return torch.device("mps")
        except NotImplementedError:
            return torch.device("cpu")
    return torch.device("cpu")


class PredictionHeads(nn.Module):
    """Four linear heads predicting next-step bin indices for each modality.

    Each head maps d_model embeddings to its modality's token-space logits.
    """

    def __init__(
        self,
        num_lat_tokens: int,
        num_lon_tokens: int,
        num_sog_tokens: int,
        num_cog_tokens: int,
        d_model: int,
    ) -> None:
        super().__init__()
        self.head_lat = nn.Linear(d_model, num_lat_tokens)
        self.head_lon = nn.Linear(d_model, num_lon_tokens)
        self.head_sog = nn.Linear(d_model, num_sog_tokens)
        self.head_cog = nn.Linear(d_model, num_cog_tokens)

    def forward(self, x: torch.Tensor) -> dict[str, torch.Tensor]:
        """Return logits for each modality head.

        x: (batch, seq, d_model)
        Returns: dict with keys "lat", "lon", "sog", "cog"
        """
        return {
            "lat": self.head_lat(x),
            "lon": self.head_lon(x),
            "sog": self.head_sog(x),
            "cog": self.head_cog(x),
        }


class TrainsTransformer(nn.Module):
    """TrAISformer causal Transformer with four prediction heads.

    Embeds four-hot discrete tokens (lat, lon, sog, cog), adds sinusoidal
    positional encodings, processes through a causal Transformer
    encoder, then routes to four independent linear prediction heads.
    """

    pos_encoding: torch.Tensor

    def __init__(
        self,
        num_lat_tokens: int = 250,
        num_lon_tokens: int = 300,
        num_sog_tokens: int = 30,
        num_cog_tokens: int = 72,
        d_model: int = 256,
        num_layers: int = 4,
        num_heads: int = 8,
        dropout: float = 0.1,
    ) -> None:
        super().__init__()
        self.num_lat_tokens = num_lat_tokens
        self.num_lon_tokens = num_lon_tokens
        self.num_sog_tokens = num_sog_tokens
        self.num_cog_tokens = num_cog_tokens
        self.d_model = d_model

        # Separate embedding tables per modality
        self.emb_lat = nn.Embedding(num_lat_tokens, d_model)
        self.emb_lon = nn.Embedding(num_lon_tokens, d_model)
        self.emb_sog = nn.Embedding(num_sog_tokens, d_model)
        self.emb_cog = nn.Embedding(num_cog_tokens, d_model)

        # Positional encoding buffer (sinusoidal)
        self.register_buffer("pos_encoding", self._sinusoidal_pos_encoding(512, d_model))

        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=num_heads,
            dim_feedforward=d_model * 4,
            dropout=dropout,
            batch_first=True,
            activation="gelu",
            norm_first=False,
        )
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)

        # Fusion MLP: concatenate the four modality embeddings
        # (4*d_model) and project back to d_model.
        self.fusion = nn.Sequential(
            nn.Linear(4 * d_model, 4 * d_model),
            nn.GELU(),
            nn.Linear(4 * d_model, d_model),
        )

        # Four prediction heads
        self.heads = PredictionHeads(
            num_lat_tokens=num_lat_tokens,
            num_lon_tokens=num_lon_tokens,
            num_sog_tokens=num_sog_tokens,
            num_cog_tokens=num_cog_tokens,
            d_model=d_model,
        )

        self._init_weights()

    @staticmethod
    def _sinusoidal_pos_encoding(max_len: int, d_model: int) -> torch.Tensor:
        """Create sinusoidal positional encoding matrix."""
        position = torch.arange(max_len).unsqueeze(1)
        div_term = torch.exp(torch.arange(0, d_model, 2) * (-math.log(10000.0) / d_model))
        pe = torch.zeros(max_len, d_model)
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term)
        return pe

    def _init_weights(self) -> None:
        """Initialize weights with Xavier uniform."""
        for p in self.parameters():
            if p.dim() > 1:
                nn.init.xavier_uniform_(p)

    def forward(
        self,
        tokens: torch.Tensor,
        causal_mask: torch.Tensor | None = None,
    ) -> dict[str, torch.Tensor]:
        """Forward pass through TrAISformer.

        tokens: (batch, seq, 4) int tensor with token ids [lat, lon, sog, cog]
        causal_mask: (seq, seq) boolean mask (True = masked)
        Returns: dict with keys "lat", "lon", "sog", "cog" logits
        """
        _batch, seq, _ = tokens.shape

        # Embed each modality separately
        emb_lat = self.emb_lat(tokens[:, :, 0])
        emb_lon = self.emb_lon(tokens[:, :, 1])
        emb_sog = self.emb_sog(tokens[:, :, 2])
        emb_cog = self.emb_cog(tokens[:, :, 3])

        # Concatenate embeddings -> (batch, seq, 4*d_model)
        x = torch.cat([emb_lat, emb_lon, emb_sog, emb_cog], dim=2)

        # Project concatenated embeddings back to d_model
        x = self.fusion(x)

        # Add positional encoding
        pos = self.pos_encoding[:seq].unsqueeze(0)
        x = x + pos

        # Causal attention mask (upper triangle = True)
        if causal_mask is None:
            causal_mask = torch.triu(torch.ones(seq, seq, dtype=torch.bool), diagonal=1)
        causal_mask = causal_mask.to(x.device)

        # Encode
        encoded = self.encoder(x, mask=causal_mask)

        # Predict via heads
        return self.heads(encoded)

    def count_parameters(self) -> int:
        """Count total trainable parameters."""
        return sum(p.numel() for p in self.parameters() if p.requires_grad)


class TrainingLoop:
    """Training loop for TrAISformer with cosine LR and checkpointing."""

    def __init__(
        self,
        model: TrainsTransformer,
        config: TrainingConfig,
        device: torch.device,
    ) -> None:
        self.model = model  # kept on CPU
        self.config = config
        self.device = device
        self.optimizer = torch.optim.Adam(
            self.model.parameters(),
            lr=config.lr,
        )
        self.scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            self.optimizer,
            T_max=max(1, config.epochs),
        )
        self.loss_fns = {
            "lat": nn.CrossEntropyLoss(),
            "lon": nn.CrossEntropyLoss(),
            "sog": nn.CrossEntropyLoss(),
            "cog": nn.CrossEntropyLoss(),
        }

    def training_step(
        self,
        tokens: torch.Tensor,
        targets: torch.Tensor,
        causal_mask: torch.Tensor | None = None,
    ) -> torch.Tensor:
        """Run one training step.

        tokens: (batch, seq, 4) int token ids
        targets: (batch, seq, 4) int target token ids (next-step per head)
        Returns: summed cross-entropy loss
        """
        self.model.train()
        self.optimizer.zero_grad()

        logits = self.model(tokens, causal_mask=causal_mask)

        # Compute summed cross-entropy over the 4 heads
        losses = []
        for i, head_name in enumerate(["lat", "lon", "sog", "cog"]):
            head_logits = logits[head_name]  # (batch, seq, vocab)
            head_targets = targets[:, :, i]  # (batch, seq)

            # Reshape for cross-entropy: (batch*seq, vocab) vs (batch*seq)
            b, s, v = head_logits.shape
            loss = self.loss_fns[head_name](
                head_logits.reshape(b * s, v),
                head_targets.reshape(b * s),
            )
            losses.append(loss)

        total_loss = sum(losses)

        # Finite-loss guard
        if not torch.isfinite(total_loss).all():
            msg = f"Loss is not finite: {total_loss.item()}"
            raise FloatingPointError(msg)

        return total_loss

    def fit(
        self,
        data_loader: torch.utils.data.DataLoader,
        epochs: int | None = None,
    ) -> float:
        """Run training loop over the data loader.

        data_loader yields (tokens, targets, causal_mask).
        Returns mean training loss across all steps.
        """
        epochs = epochs or self.config.epochs
        total_loss = 0.0
        num_batches = 0

        for _epoch in range(epochs):
            self.model.train()
            for batch in data_loader:
                tokens, targets, mask = batch

                loss = self.training_step(tokens, targets, mask)

                self.optimizer.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), self.config.max_grad_norm)
                self.optimizer.step()

                total_loss += loss.item()
                num_batches += 1

            self.scheduler.step()

        if num_batches > 0:
            return total_loss / num_batches
        return 0.0

    def save_checkpoint(self, path: Path | str) -> None:
        """Save model and optimizer state to a checkpoint file."""
        checkpoint: ModelCheckpoint = ModelCheckpoint(
            epoch=0,
            model_state=self.model.state_dict(),
            optimizer_state=self.optimizer.state_dict(),
            config=self.config,
        )
        torch.save(checkpoint, path)

    def load_checkpoint(self, path: Path | str) -> None:
        """Load model and optimizer state from a checkpoint file."""
        checkpoint = torch.load(path, weights_only=False)
        self.model.load_state_dict(checkpoint.model_state)
        self.optimizer.load_state_dict(checkpoint.optimizer_state)
