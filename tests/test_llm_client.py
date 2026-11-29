import pytest
from kggse.llm_client import LLMClient, Provider, Ledger, BudgetExceeded, AllProvidersFailed

def P(name, kind, paid=False, pin=0.0, pout=0.0, tpd=None):
    return Provider(name=name, kind=kind, base_url="https://x", model=name, api_key_env="K_" + name.upper(),
                    price_in=pin, price_out=pout, paid=paid, tpd=tpd)

class FakeTransport:
    def __init__(self, script): self.script, self.calls = list(script), []
    def __call__(self, url, headers, body, timeout=120):
        self.calls.append(url); return self.script.pop(0)

OK_OAI = (200, {}, {"choices": [{"message": {"content": "免費答案"}}], "usage": {"prompt_tokens": 100, "completion_tokens": 20}})
OK_ANT = (200, {}, {"content": [{"type": "text", "text": "付費答案"}], "usage": {"input_tokens": 1000, "output_tokens": 200}})
DAILY = (429, {}, {"error": {"message": "Rate limit reached on tokens per day (TPD)"}})

@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("K_GROQ", "x"); monkeypatch.setenv("K_CLAUDE", "y")
    return tmp_path

def mk(tmp, script, cap=1.0):
    t = FakeTransport(script)
    c = LLMClient([P("groq", "openai_compat"), P("claude", "anthropic", paid=True, pin=2.0, pout=10.0)],
                  Ledger(tmp / "l.jsonl"), tmp / "cache", cap_usd=cap, transport=t, sleep=lambda s: None)
    return c, t

MSG = [{"role": "user", "content": "請抽取事實"}]

def test_free_first_and_cache(env):
    c, t = mk(env, [OK_OAI])
    r = c.chat(MSG, task="facts")
    assert r["text"] == "免費答案" and r["provider"] == "groq"
    r2 = c.chat(MSG, task="facts")
    assert r2["cached"] and len(t.calls) == 1 and c.ledger.total_usd() == 0.0

def test_daily_limit_falls_back_only_if_paid_allowed(env):
    c, t = mk(env, [DAILY])
    with pytest.raises(AllProvidersFailed):
        c.chat(MSG, task="facts", allow_paid=False)
    c2, t2 = mk(env, [DAILY, OK_ANT])
    r = c2.chat([{"role": "user", "content": "另一題"}], task="facts", allow_paid=True)
    assert r["provider"] == "claude" and abs(r["usd"] - (1000 * 2 + 200 * 10) / 1e6) < 1e-12

def test_budget_guard_blocks_before_request(env):
    c, t = mk(env, [DAILY], cap=0.000001)
    with pytest.raises(BudgetExceeded):
        c.chat([{"role": "user", "content": "x" * 50}], task="b12", allow_paid=True, max_tokens=500)
    assert len(t.calls) == 1   # 只有 Groq 被呼叫；Claude 在送出前就被擋下
