"""盒子適用度模型（點落入盒子＋Gumbel 盒子包含）、點向量對照（A1）與訓練損失。

- BoxApplicability（本方法）：log P(z ∈ B_p)；階層損失 −log P(B_g | B_s)（具體條文 ⊆ 母法依據，V-01）。
- PointApplicability（A1）：同介面；log σ((z·e)/T + b)；階層用鄰近損失 ||e_s − e_g||²。
- 預設值（d、T、β、λ、log_vmax）在 configs/geo.yaml，用 geo_defaults() 讀取。
"""
from __future__ import annotations
import functools, math
from pathlib import Path
import torch, torch.nn as nn, torch.nn.functional as F

EULER_GAMMA = 0.5772156649015329
GEO_CONFIG = Path(__file__).resolve().parents[2] / "configs" / "geo.yaml"


@functools.lru_cache(maxsize=4)
def geo_defaults(path: str | None = None) -> dict:
    """configs/geo.yaml 的內容（box、point、loss）。"""
    import yaml
    return yaml.safe_load(Path(path or GEO_CONFIG).read_text(encoding="utf-8"))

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

def volume_loss(model: BoxApplicability, h_prov, log_vmax: float | None = None):
    """盒子 log 期望體積超過 log_vmax 的部分（relu）取平均；log_vmax 未給時讀 configs/geo.yaml 的 loss.log_vmax。"""
    if log_vmax is None:
        log_vmax = float(geo_defaults()["loss"]["log_vmax"])
    lo, hi = model.boxes(h_prov)
    return F.relu(model.log_volume(lo, hi) - log_vmax).mean()


class PointApplicability(nn.Module):
    """A1 點向量對照（V-01）：條文 → 點 e_p；案件 → 點 z。分數 = log σ((z·e_p)/T + b)，b 為可學的純量。
    介面與 BoxApplicability 相同：log_contain(h_case [B,d_case], h_prov [B,K,d_prov]) → [B,K]。"""
    def __init__(self, d_prov: int, d_case: int, d_emb: int = 64, temp: float = 0.1):
        super().__init__()
        self.e = nn.Sequential(nn.Linear(d_prov, 256), nn.GELU(), nn.Linear(256, d_emb))
        self.z = nn.Sequential(nn.Linear(d_case, 256), nn.GELU(), nn.Linear(256, d_emb))
        self.b = nn.Parameter(torch.zeros(()))
        self.temp = temp

    def embed(self, h_prov: torch.Tensor) -> torch.Tensor:
        return self.e(h_prov)

    def dot_score(self, h_case: torch.Tensor, h_prov: torch.Tensor) -> torch.Tensor:
        """(z·e_p)/T（不含 b、不過 sigmoid）；CC-26 的幾何項 g。"""
        z = self.z(h_case).unsqueeze(1)                               # [B,1,d]
        return (z * self.e(h_prov)).sum(-1) / self.temp

    def log_contain(self, h_case: torch.Tensor, h_prov: torch.Tensor) -> torch.Tensor:
        return F.logsigmoid(self.dot_score(h_case, h_prov) + self.b)


def hierarchy_loss_point(model: PointApplicability, h_general, h_specific):
    """A1 的階層損失（鄰近）：mean ||e_s − e_g||²。"""
    return (model.embed(h_specific) - model.embed(h_general)).pow(2).sum(-1).mean()


def hierarchy_neg_loss(model: BoxApplicability, h_general, h_specific):
    """CC-28 包含負例：−log(1 − P(B_g | B_s))（B_s 不應落在 B_g 中）。"""
    lp = model.log_cond_prob(h_general, h_specific).clamp(max=-1e-6)
    return -log1mexp(lp).mean()


def proximity_margin_loss(model: PointApplicability, h_general, h_specific, margin: float = 1.0):
    """CC-28 的 A1 版本：負例對的距離平方至少 margin（relu(m − ||e_s − e_g||²) 的平均）。"""
    d2 = (model.embed(h_specific) - model.embed(h_general)).pow(2).sum(-1)
    return F.relu(margin - d2).mean()
