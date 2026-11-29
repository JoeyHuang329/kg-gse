import torch, random
from kggse.geo import BoxApplicability, applicability_loss, hierarchy_loss, volume_loss, log1mexp
from kggse.conformal import crc_lambda, predict_set, fnr

def test_box_forward_backward_and_shapes():
    torch.manual_seed(0)
    m = BoxApplicability(d_prov=32, d_case=24, d_box=8)
    hc, hp = torch.randn(4, 24), torch.randn(4, 10, 32)
    logp = m.log_contain(hc, hp)
    assert logp.shape == (4, 10) and (logp <= 0).all()
    y = torch.zeros(4, 10); y[:, 0] = 1; mask = torch.ones(4, 10)
    loss = applicability_loss(logp, y, mask) + 0.1 * hierarchy_loss(m, torch.randn(5, 32), torch.randn(5, 32)) \
           + 0.01 * volume_loss(m, torch.randn(7, 32), log_vmax=0.0)
    loss.backward()
    assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in m.parameters())

def test_disjoint_boxes_still_have_gradient():
    """原海報公式在不相交時梯度為 0；Gumbel 版本應仍有梯度。"""
    m = BoxApplicability(d_prov=4, d_case=4, d_box=2)
    hg = torch.zeros(1, 4, requires_grad=True); hs = torch.full((1, 4), 5.0, requires_grad=True)
    lp = m.log_cond_prob(hg, hs).sum(); lp.backward()
    assert hs.grad.abs().sum() > 0

def test_can_learn_toy_task():
    torch.manual_seed(0)
    m = BoxApplicability(d_prov=6, d_case=6, d_box=4)
    P = torch.randn(20, 6); W = torch.randn(6, 6)
    def batch(n=64):
        hc = torch.randn(n, 6); s = hc @ W @ P.T                      # 隱含的真實適用度
        idx = torch.stack([torch.randperm(20)[:8] for _ in range(n)])
        y = (torch.gather(s, 1, idx) > 1.0).float()
        return hc, P[idx], y
    opt = torch.optim.Adam(m.parameters(), 1e-2)
    for _ in range(300):
        hc, hp, y = batch(); loss = applicability_loss(m.log_contain(hc, hp), y, torch.ones_like(y))
        opt.zero_grad(); loss.backward(); opt.step()
    hc, hp, y = batch(512); lp = m.log_contain(hc, hp)
    from sklearn.metrics import roc_auc_score
    assert roc_auc_score(y.flatten().numpy(), lp.detach().flatten().numpy()) > 0.8

def test_log1mexp():
    x = torch.tensor([-1e-5, -0.5, -5.0, -50.0])
    assert torch.allclose(log1mexp(x), torch.log(1 - torch.exp(x)), atol=1e-4, rtol=1e-3)

def test_crc_controls_fnr_on_synthetic():
    rng = random.Random(0)
    def case():
        gold = {f"p{i}" for i in range(rng.randint(1, 4))}
        q = {f"p{i}": min(1, max(0, (0.7 if f"p{i}" in gold else 0.3) + rng.gauss(0, 0.2))) for i in range(15)}
        return q, gold
    cal = [case() for _ in range(300)]; test = [case() for _ in range(2000)]
    lam, ok = crc_lambda([q for q, _ in cal], [g for _, g in cal], alpha=0.1)
    emp = sum(fnr(predict_set(q, lam), g) for q, g in test) / len(test)
    assert ok and emp <= 0.12, (lam, emp)
