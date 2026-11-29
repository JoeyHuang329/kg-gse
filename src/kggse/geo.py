"""盒子適用度模型（點落入盒子＋Gumbel 盒子包含）與訓練損失。"""
from __future__ import annotations
import math
import torch, torch.nn as nn, torch.nn.functional as F

EULER_GAMMA = 0.5772156649015329

def log1mexp(x: torch.Tensor) -> torch.Tensor:
    """穩定計算 log(1 - exp(x))，x <= 0。"""
    return torch.where(x > -math.log(2.0), torch.log(-torch.expm1(x)), torch.log1p(-torch.exp(x)))

def log_softplus(x: torch.Tensor) -> torch.Tensor:
    """穩定計算 log(softplus(x))：x 很負時 softplus(x)≈exp(x)，直接回傳 x 避免 log(0)。"""
    return torch.where(x < -15.0, x, torch.log(F.softplus(x)))

class BoxApplicability(nn.Module):
    """條文 → 盒子（中心 c、半寬 w）；案件 → 點 z。分數 = log P(z ∈ B_p)。"""
    def __init__(self, d_prov: int, d_case: int, d_box: int = 64, temp: float = 0.1, gumbel_beta: float = 0.1):
        super().__init__()
        self.c = nn.Sequential(nn.Linear(d_prov, 256), nn.GELU(), nn.Linear(256, d_box))
        self.w = nn.Sequential(nn.Linear(d_prov, 256), nn.GELU(), nn.Linear(256, d_box))
        self.z = nn.Sequential(nn.Linear(d_case, 256), nn.GELU(), nn.Linear(256, d_box))
        self.temp, self.beta = temp, gumbel_beta

    def boxes(self, h_prov: torch.Tensor):
        c, w = self.c(h_prov), F.softplus(self.w(h_prov)) + 1e-4
        return c - w, c + w                                         # lo, hi: [..., d]

    def log_contain(self, h_case: torch.Tensor, h_prov: torch.Tensor) -> torch.Tensor:
        """h_case: [B, d_case]；h_prov: [B, K, d_prov] → [B, K]（每維 log-sigmoid 相加）。"""
        z = self.z(h_case).unsqueeze(1)                               # [B,1,d]
        lo, hi = self.boxes(h_prov)                                   # [B,K,d]
        per_dim = F.logsigmoid((z - lo) / self.temp) + F.logsigmoid((hi - z) / self.temp)
        return per_dim.sum(-1)

    def per_dim_terms(self, h_case, h_prov):
        """可解釋性：回傳每一維的 log 貢獻，用來找「最不符合的維度」。"""
        z = self.z(h_case).unsqueeze(1); lo, hi = self.boxes(h_prov)
        return F.logsigmoid((z - lo) / self.temp) + F.logsigmoid((hi - z) / self.temp)

    # ---- Gumbel box：條文盒子之間的包含（階層損失用） ----
    def log_volume(self, lo, hi):
        return log_softplus((hi - lo) / self.beta - 2 * EULER_GAMMA).sum(-1) + lo.shape[-1] * math.log(self.beta)

    def log_cond_prob(self, h_general, h_specific):
        """log P(B_g | B_s) = log E Vol(B_s ∩ B_g) − log E Vol(B_s)。"""
        lo_g, hi_g = self.boxes(h_general); lo_s, hi_s = self.boxes(h_specific)
        lo = self.beta * torch.logaddexp(lo_g / self.beta, lo_s / self.beta)
        hi = -self.beta * torch.logaddexp(-hi_g / self.beta, -hi_s / self.beta)
        return self.log_volume(lo, hi) - self.log_volume(lo_s, hi_s)

def applicability_loss(logp: torch.Tensor, y: torch.Tensor, mask: torch.Tensor, kappa: float = 1.0) -> torch.Tensor:
    """logp, y, mask: [B,K]。正例用 −log p；負例用自對抗加權的 −log(1−p)。"""
    pos = -(logp * y * mask).sum() / (y * mask).sum().clamp_min(1)
    neg_mask = (1 - y) * mask
    w = torch.softmax((kappa * logp).masked_fill(neg_mask == 0, -1e9), dim=1).detach()
    neg = -(w * log1mexp(logp.clamp(max=-1e-6)) * neg_mask).sum(1).mean()
    return pos + neg

def hierarchy_loss(model: BoxApplicability, h_general, h_specific):
    return -model.log_cond_prob(h_general, h_specific).mean()

def volume_loss(model: BoxApplicability, h_prov, log_vmax: float):
    lo, hi = model.boxes(h_prov)
    return F.relu(model.log_volume(lo, hi) - log_vmax).mean()
