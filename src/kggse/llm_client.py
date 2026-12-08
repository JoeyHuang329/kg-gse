"""外部 LLM API 用戶端：免費優先（Groq）、付費備援（Claude API），附快取、帳本與預算上限。

設計重點
1. **免費優先**：依 configs/llm.yaml 的 providers 順序嘗試；`paid: true` 的供應商只有在該任務 allow_paid=True 時才會用。
2. **快取**：同一請求（供應商＋模型＋訊息＋參數）只會付費一次；重跑實驗不花錢。快取在 data/interim/llm_cache/（不進 git）。
3. **帳本**：每次呼叫（含快取命中）寫一行到 runs/_ledger/llm_ledger.jsonl：任務、供應商、token、美元成本。
4. **預算上限**：呼叫前先估算成本；累計（帳本）＋估算 > CLAUDE_BUDGET_USD 就丟 BudgetExceeded，不會送出請求。
5. **免費額度用完**：Groq 回 429 且訊息顯示是「每日」限制時，標記該供應商今天用完，換下一個。
6. **可測試**：transport 可注入（tests/test_llm_client.py 用假的 transport，不連網）。

注意：G1 主方法需要逐 token 的 log-prob，**只能用本地／Colab 的 HF 模型**；本用戶端只用於抽取、核對與 baseline。
"""
from __future__ import annotations
import hashlib, json, os, time, datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


class BudgetExceeded(RuntimeError):
    pass


class AllProvidersFailed(RuntimeError):
    pass


@dataclass
class Provider:
    name: str                    # groq_gptoss120b / claude_haiku …
    kind: str                    # openai_compat | anthropic
    base_url: str
    model: str
    api_key_env: str
    price_in: float = 0.0        # USD / 百萬 token
    price_out: float = 0.0
    paid: bool = False
    rpm: int | None = None
    tpd: int | None = None       # 每日 token 上限（自我節流，避免撞牆）
    rpd: int | None = None
    extra: dict = field(default_factory=dict)   # 例如 {"reasoning_effort": "low"}
    omit_temperature: bool = False   # Claude Sonnet 5.5 等：非預設 temperature 會回 400 → 不送 temperature（5-1）


def est_tokens(text: str) -> int:
    """保守估計：中文約 1 字 ≈ 1 token；英數約 4 字元 ≈ 1 token。估高不估低。"""
    cjk = sum(1 for ch in text if "㐀" <= ch <= "鿿")
    return int(cjk * 1.1 + (len(text) - cjk) / 3.5) + 8


def _default_transport(url: str, headers: dict, body: dict, timeout: int = 120):
    import requests
    r = requests.post(url, headers=headers, json=body, timeout=timeout)
    try:
        data = r.json()
    except ValueError:
        data = {"raw": r.text}
    return r.status_code, dict(r.headers), data


class Ledger:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, rec: dict) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def records(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def total_usd(self) -> float:
        return round(sum(r.get("usd", 0.0) for r in self.records() if not r.get("cached")), 6)

    def today_usage(self, provider: str) -> tuple[int, int]:
        today = dt.date.today().isoformat()
        rs = [r for r in self.records() if r.get("provider") == provider and r.get("ts", "").startswith(today)
              and not r.get("cached") and r.get("status") == "ok"]
        return len(rs), sum(r.get("in_tok", 0) + r.get("out_tok", 0) for r in rs)


class LLMClient:
    def __init__(self, providers: list[Provider], ledger: Ledger, cache_dir: str | Path,
                 cap_usd: float | None = None, transport: Callable | None = None, sleep: Callable = time.sleep):
        self.providers = providers
        self.ledger = ledger
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cap_usd = float(cap_usd if cap_usd is not None else os.environ.get("CLAUDE_BUDGET_USD", "0") or 0)
        self.transport = transport or _default_transport
        self.sleep = sleep
        self.exhausted: set[str] = set()

    # ---------- 公開介面 ----------
    def chat(self, messages: list[dict], *, task: str, system: str | None = None, max_tokens: int = 800,
             temperature: float = 0.0, json_mode: bool = False, allow_paid: bool = False,
             only: list[str] | None = None) -> dict:
        chain = [p for p in self.providers if (only is None or p.name in only)]
        # 1) 任一供應商有快取就直接用（重跑免費）
        for p in chain:
            key = self._key(p, messages, system, max_tokens, temperature, json_mode)
            hit = self._cache_get(key)
            if hit is not None:
                self._log(task, p, hit["in_tok"], hit["out_tok"], 0.0, key, "ok", cached=True)
                return {**hit, "cached": True}
        errors = []
        for p in chain:
            if p.paid and not allow_paid:
                continue
            if p.name in self.exhausted or self._over_quota(p, messages, system, max_tokens):
                errors.append(f"{p.name}: quota"); continue
            if not os.environ.get(p.api_key_env):
                errors.append(f"{p.name}: missing {p.api_key_env}"); continue
            est_in = est_tokens((system or "") + "".join(m["content"] for m in messages))
            est_cost = self._cost(p, est_in, max_tokens)
            if p.paid:
                spent = self.ledger.total_usd()
                if self.cap_usd <= 0 or spent + est_cost > self.cap_usd:
                    raise BudgetExceeded(f"spent={spent:.4f} + est={est_cost:.4f} > cap={self.cap_usd} (task={task})")
            key = self._key(p, messages, system, max_tokens, temperature, json_mode)
            try:
                out = self._call(p, messages, system, max_tokens, temperature, json_mode)
            except _DailyLimit as e:
                self.exhausted.add(p.name); errors.append(f"{p.name}: daily limit {e}"); continue
            except Exception as e:  # noqa: BLE001
                errors.append(f"{p.name}: {e}"); self._log(task, p, 0, 0, 0.0, key, f"error:{e}"); continue
            usd = self._cost(p, out["in_tok"], out["out_tok"])
            self._cache_put(key, out)
            self._log(task, p, out["in_tok"], out["out_tok"], usd, key, "ok")
            return {**out, "cached": False, "usd": usd}
        raise AllProvidersFailed("; ".join(errors) or "no provider allowed")

    def projected_cost(self, n_calls: int, avg_in: int, avg_out: int, provider: str) -> float:
        p = next(x for x in self.providers if x.name == provider)
        return n_calls * self._cost(p, avg_in, avg_out)

    # ---------- 內部 ----------
    def _cost(self, p: Provider, tin: int, tout: int) -> float:
        return (tin * p.price_in + tout * p.price_out) / 1e6

    def _over_quota(self, p: Provider, messages, system, max_tokens) -> bool:
        n, toks = self.ledger.today_usage(p.name)
        need = est_tokens((system or "") + "".join(m["content"] for m in messages)) + max_tokens
        return bool((p.rpd and n + 1 > p.rpd) or (p.tpd and toks + need > p.tpd))

    def _key(self, p, messages, system, max_tokens, temperature, json_mode) -> str:
        blob = json.dumps({"p": p.name, "m": p.model, "msgs": messages, "sys": system, "mt": max_tokens,
                           "t": temperature, "j": json_mode, "x": p.extra}, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def _cache_get(self, key: str):
        f = self.cache_dir / f"{key}.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None

    def _cache_put(self, key: str, out: dict) -> None:
        (self.cache_dir / f"{key}.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")

    def _log(self, task, p, tin, tout, usd, key, status, cached=False):
        self.ledger.append({"ts": dt.datetime.now().isoformat(timespec="seconds"), "task": task, "provider": p.name,
                            "model": p.model, "in_tok": tin, "out_tok": tout, "usd": round(usd, 6),
                            "cached": cached, "key": key[:16], "status": status})

    def _call(self, p: Provider, messages, system, max_tokens, temperature, json_mode) -> dict:
        key = os.environ[p.api_key_env]
        if p.kind == "anthropic":
            url = p.base_url.rstrip("/") + "/v1/messages"
            headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
            body = {"model": p.model, "max_tokens": max_tokens, "messages": messages}
            if not p.omit_temperature:
                body["temperature"] = temperature
            if system:
                body["system"] = system
            body.update(p.extra)
        else:
            url = p.base_url.rstrip("/") + "/chat/completions"
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            msgs = ([{"role": "system", "content": system}] if system else []) + messages
            body = {"model": p.model, "messages": msgs, "max_tokens": max_tokens, "temperature": temperature}
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            body.update(p.extra)
        for attempt in range(4):
            status, hdrs, data = self.transport(url, headers, body)
            if status == 200:
                break
            msg = json.dumps(data, ensure_ascii=False)[:300]
            if status == 429:
                low = msg.lower()
                if "per day" in low or "tokens per day" in low or "requests per day" in low or "(tpd)" in low or "(rpd)" in low:
                    raise _DailyLimit(msg)
                wait = float(hdrs.get("retry-after", hdrs.get("Retry-After", 2 ** attempt)) or 2 ** attempt)
                self.sleep(min(wait, 60)); continue
            if status in (500, 502, 503, 529):
                self.sleep(2 ** attempt); continue
            raise RuntimeError(f"HTTP {status}: {msg}")
        else:
            raise RuntimeError(f"retries exhausted (last HTTP {status})")
        if p.kind == "anthropic":
            text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            u = data.get("usage", {})
            tin, tout = u.get("input_tokens", 0), u.get("output_tokens", 0)
            return {"text": text, "provider": p.name, "model": p.model, "in_tok": tin, "out_tok": tout,
                    "stop_reason": data.get("stop_reason")}
        else:
            text = data["choices"][0]["message"].get("content") or ""
            u = data.get("usage", {})
            tin, tout = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
        return {"text": text, "provider": p.name, "model": p.model, "in_tok": tin, "out_tok": tout}


class _DailyLimit(Exception):
    pass


def load_providers(cfg: dict) -> list[Provider]:
    return [Provider(**p) for p in cfg["providers"]]


def from_config(path: str = "configs/llm.yaml", ledger_path: str = "runs/_ledger/llm_ledger.jsonl",
                cache_dir: str = "data/interim/llm_cache") -> LLMClient:
    import yaml
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return LLMClient(load_providers(cfg), Ledger(ledger_path), cache_dir)
